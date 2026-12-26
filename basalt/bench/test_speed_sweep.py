#!/usr/bin/env python3
"""Tests of the speed sweep without a GPU: the arm table, the rates of a round, what the round ranges support, and
the runner in a dry run, on a busy stand and against the local stub of test_quality_ab.py.

  python -I basalt/bench/test_speed_sweep.py

Standard library only. Nothing here starts Basalt or touches a card: the stub is an http.server that answers like the
engine's API for a few scripted requests.
"""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import quality_live as live  # noqa: E402
import speed_sweep as sw  # noqa: E402
import test_quality_ab as tq  # noqa: E402  (its stub)


def reply(tokens, decode_ms, windows, drafts, accepted, finish="stop", **extra):
    record = {"content": "SECRET-ANSWER", "reasoning": "SECRET-THOUGHT", "finish": finish, "ttftMs": 500.0, "wallMs": decode_ms + 700,
              "usage": {"completion_tokens": tokens, "prompt_tokens": 20},
              "timings": {"cache_n": 0, "predicted_ms": decode_ms, "decode_windows": windows, "decode_window_tokens": tokens,
                          "draft_n": drafts, "draft_n_accepted": accepted, "predicted_per_second": round(tokens * 1000 / decode_ms, 2)}}
    record.update(extra)
    return record


class Arms(unittest.TestCase):
    def setUp(self):
        live.bind(sw.DEFAULT_CONFIG)
        self.addCleanup(lambda: setattr(live, "NOT_APPLICABLE", ()))
        self.config = live.load_config(sw.DEFAULT_CONFIG)

    def arm(self, group, name):
        keys = dict(sw.GROUPS[group])[name]
        return sw.Arm(name, [live.parse_set(k, self.config) for k in keys], sw.DEFAULT_CONFIG, sw.DEFAULT_WRAPPER, group)

    def test_group_expands_and_each_override_lands_in_its_block(self):
        arms = sw.parse_arms(["engine", "sampling"], self.config, sw.DEFAULT_CONFIG, sw.DEFAULT_WRAPPER)
        self.assertEqual([a.id for a in arms], ["baseline", "kv-fp16", "share-1-1", "gpu-1-0", "pool-full", "baseline", "t0.8",
                                                "t0.6", "t0.6-p0.8", "p0.8", "k20", "think-t0.8", "think-t0.6"])
        expected = {"kv-fp16": [("models", "kv", "fp16")], "share-1-1": [("models", "gpu-share", "1,1")],
                    "gpu-1-0": [("models", "gpu", "1,0")], "pool-full": [("models", "kv-pool", "full")],
                    "t0.8": [("engine", "temperature", 0.8)], "t0.6": [("engine", "temperature", 0.6)],
                    "t0.6-p0.8": [("engine", "temperature", 0.6), ("engine", "top-p", 0.8)],
                    "p0.8": [("engine", "top-p", 0.8)], "k20": [("engine", "top-k", 20)],
                    "think-t0.8": [("server", "thinking-temperature", 0.8)],
                    "think-t0.6": [("server", "thinking-temperature", 0.6)]}

        def place(config, block):
            return config["models"][0] if block == "models" else config.setdefault(block, {})
        for arm in arms:
            described, base = arm.describe(), self.arm("engine", "baseline").describe()
            for block, key, value in expected.get(arm.id, []):
                self.assertEqual(place(described, block).get(key), value, arm.id)
                place(described, block).pop(key)
                place(base, block).pop(key, None)
            self.assertEqual({k: v for k, v in described.items() if v}, {k: v for k, v in base.items() if v},
                             f"{arm.id} changes nothing but its own key")

    def test_factors_name_what_differs(self):
        base = self.arm("engine", "baseline")
        self.assertEqual(self.arm("engine", "kv-fp16").factors(base), [{"key": "model.kv", "a": "int8", "b": "fp16"}])
        self.assertEqual(self.arm("sampling", "t0.6-p0.8").factors(base),
                         [{"key": "engine.temperature", "a": None, "b": 0.6}, {"key": "engine.top-p", "a": None, "b": 0.8}])
        self.assertEqual([{"key": f["key"], "b": f["b"]} for f in self.arm("sampling", "think-t0.6").factors(base)],
                         [{"key": "server.thinking-temperature", "b": 0.6}])
        self.assertEqual(base.factors(base), [])

    def test_an_arm_written_out_and_the_refusals(self):
        one = sw.parse_arms(["t0.7=temperature=0.7;top-p=0.8", "swap=gpu=1,0;temperature=0.8"], self.config,
                            sw.DEFAULT_CONFIG, sw.DEFAULT_WRAPPER)
        self.assertEqual([a.overrides for a in one],
                         [[("engine", "temperature", 0.7), ("engine", "top-p", 0.8)],
                          [("model", "gpu", "1,0"), ("engine", "temperature", 0.8)]])
        self.assertEqual(one[0].spelled(), ["engine.temperature=0.7", "engine.top-p=0.8"])
        with self.assertRaises(ValueError):
            sw.parse_arms(["nosuchgroup"], self.config, sw.DEFAULT_CONFIG, sw.DEFAULT_WRAPPER)
        with self.assertRaises(ValueError):
            sw.parse_arms(["Bad Name=temperature=0.7"], self.config, sw.DEFAULT_CONFIG, sw.DEFAULT_WRAPPER)


class Rates(unittest.TestCase):
    def test_a_row_holds_counts_and_hashes_but_no_text(self):
        row = sw.row_of("coding", "c", 1, reply(100, 2000, 25, 400, 136), 200, None)
        self.assertEqual((row["completionTokens"], row["decodeTps"], row["windows"], row["accepted"]), (100, 50.0, 25, 136))
        self.assertEqual(row["wallDecodeTps"], 45.0)
        self.assertEqual(len(row["textHash"]), 64)
        text = json.dumps(row)
        self.assertNotIn("SECRET", text)

    def test_totals_are_token_weighted_and_skip_what_did_not_answer(self):
        rows = [sw.row_of("coding", "a", 1, reply(100, 2000, 25, 400, 136), 200, None),
                sw.row_of("coding", "b", 1, reply(50, 1000, 10, 100, 30, finish="length"), 200, None),
                sw.row_of("coding", "c", 1, None, 400, "refused")]
        total = sw.totals(rows)
        self.assertEqual((total["requests"], total["answered"], total["tokens"]), (3, 2, 150))
        self.assertEqual(total["decodeTps"], 50.0)
        self.assertEqual(total["tokensPerWindow"], round(150 / 35, 3))
        self.assertEqual(total["msPerWindow"], round(3000 / 35, 2))
        self.assertEqual(total["acceptance"], round(166 / 500, 4))
        self.assertEqual(total["finish"], {"stop": 1, "length": 1})
        self.assertEqual(sw.totals([rows[2]]), {"requests": 1, "answered": 0})

    def test_verdict_needs_the_ranges_apart(self):
        self.assertEqual(sw.verdict([98.0, 97.5], [95.0, 96.0, 95.5]), "faster")
        self.assertEqual(sw.verdict([91.0, 92.0], [95.0, 96.0]), "slower")
        self.assertEqual(sw.verdict([97.0, 94.0], [95.0, 96.0]), "no_difference_detected")
        self.assertIsNone(sw.verdict([], [95.0]))

    def test_turn_prompt_hides_the_fact_once_in_its_middle(self):
        text = sw.turn_prompt()
        self.assertEqual(text.count("7741"), 1)
        self.assertEqual(text.count("\n"), sw.TURN_LINES + 3)
        self.assertLess(abs(text.index("7741") / len(text) - 0.5), 0.01)


def round_(all_tps, identity=None, group="engine"):
    return {"round": 1, "error": None, "group": group, "overrides": [],
            "all": {"decodeTps": all_tps, "tokensPerWindow": all_tps / 21.5, "msPerWindow": 46.0, "acceptance": 0.34},
            "coding": {"decodeTps": all_tps}, "chat": {"decodeTps": all_tps},
            "turn": {"cold-32k": {"promptTps": 3100.0, "promptTokens": 32800}, "second-turn": {"reusedTokens": 32900, "needleHit": True}},
            "identity": identity or {}, "identityText": identity or {}}


class Summary(unittest.TestCase):
    def test_an_arm_against_the_baseline_and_its_closing_round(self):
        same = {f"id-{n:02d}": f"h{n}" for n in range(1, 13)}
        baseline = [round_(95.0, same), round_(96.0, same), round_(95.5, same)]
        arm = sw.summarise([round_(99.0, same), round_(98.5, same)], baseline)
        self.assertEqual(arm["all"]["decodeTps"]["verdict"], "faster")
        self.assertEqual(arm["all"]["decodeTps"]["deltaPct"], 3.4)
        self.assertEqual((arm["identity"]["prompts"], arm["identity"]["sameTokens"]), (12, 12))
        self.assertTrue(arm["identity"]["baselineAgreesWithItself"])
        self.assertEqual(arm["turn"]["needleHits"], "2/2")
        other = {**same, "id-07": "changed"}
        arm = sw.summarise([round_(95.5, other)], baseline)
        self.assertEqual((arm["identity"]["sameTokens"], arm["identity"]["sameText"]), (11, 11))
        self.assertEqual(arm["all"]["decodeTps"]["verdict"], "no_difference_detected")

    def test_a_baseline_that_differs_between_its_rounds_is_named(self):
        base = [round_(95.0, {"id-01": "a"}), round_(95.0, {"id-01": "b"})]
        arm = sw.summarise([round_(95.0, {"id-01": "a"})], base)
        self.assertFalse(arm["identity"]["baselineAgreesWithItself"])

    def test_without_identity_prompts_there_is_no_identity_summary(self):
        self.assertIsNone(sw.summarise([round_(95.0)], [round_(95.0)])["identity"])

    def test_estimate_follows_the_workload(self):
        args = sw.parse_args(["--arms", "engine"])
        plain = sw.estimate(args, {})
        self.assertLess(plain, sw.estimate(sw.parse_args(["--arms", "engine", "--identity"]), {}))
        self.assertLess(sw.estimate(args, {"decodeTps": 190.0}), plain)


class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stub = tq.Stub()
        live.bind(sw.DEFAULT_CONFIG)
        cls.saved = (live.PACK, live.MAX_CONTEXT, live.NOT_APPLICABLE)

    @classmethod
    def tearDownClass(cls):
        cls.stub.close()
        live.PACK, live.MAX_CONTEXT, live.NOT_APPLICABLE = cls.saved

    def run_main(self, argv, tmp):
        out = io.StringIO()
        with mock.patch.object(sw, "WORK", Path(tmp)):
            with contextlib.redirect_stdout(out):
                code = sw.main(argv + ["--port", str(self.stub.server_port), "--ledger", str(Path(tmp) / "ledger.json")])
        return code, out.getvalue()

    def test_dry_run_plans_and_starts_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(live.Session, "launch", side_effect=AssertionError("launched")):
            code, out = self.run_main(["--dry-run", "--arms", "engine", "--rounds", "2", "--identity", "--results", tmp + "/r.json"], tmp)
            plan = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual((plan["starts"], plan["rounds"], plan["identity"]), (11, 2, True))
        self.assertFalse((Path(tmp) / "r.json").exists(), "a dry run writes no document")

    def test_a_busy_stand_starts_and_stops_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(live.Session, "launch", side_effect=AssertionError("launched")):
            code, out = self.run_main(["--arms", "engine", "--results", tmp + "/r.json"], tmp)
        self.assertEqual(code, 3)
        self.assertIn("nothing started or stopped", out)
        self.assertEqual(self.stub.health["service"], "basalt")

    def test_an_existing_document_is_not_written_over(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(live, "preflight", return_value=None), \
                mock.patch.object(live.Session, "launch", side_effect=AssertionError("launched")):
            Path(tmp, "r.json").write_text("{}", encoding="utf-8")
            code, out = self.run_main(["--arms", "engine", "--results", tmp + "/r.json"], tmp)
        self.assertEqual(code, 2)
        self.assertIn("refusing to overwrite", out)

    def sweep(self, tmp, argv, wait=None):
        """A whole sweep without an engine: a fake launch, the stub's scripted replies, the ledger and the document."""
        calls = []

        def fake_launch(self):
            calls.append(self.config_path.name)
            self.process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.job = live.Job()
            self.job.attach(self.process)
            return self

        def fake_stop(session):
            session.job.close()
            session.process.wait(timeout=10)
            return True
        patches = [mock.patch.object(live.Session, "launch", fake_launch), mock.patch.object(live.Session, "stop", fake_stop),
                   mock.patch.object(live, "preflight", return_value=None), mock.patch.object(live, "gpus", return_value=[]),
                   mock.patch.object(live, "pcie_replays", return_value=[])]
        if wait:
            patches.append(mock.patch.object(live.Session, "wait_loaded", side_effect=wait))
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            code, out = self.run_main(argv + ["--results", tmp + "/r.json"], tmp)
        return code, out, calls, json.loads(Path(tmp, "r.json").read_text(encoding="utf-8"))

    def test_a_sweep_against_the_stub(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, calls, doc = self.sweep(tmp, ["--arms", "t0.7=temperature=0.7"])
            self.assertEqual(code, 0, out)
            ledger = json.loads(Path(tmp, "ledger.json").read_text(encoding="utf-8"))
            self.assertEqual([b["block"] for b in ledger["blocks"]], ["t0.7-r1", "baseline-end-r1"])
        self.assertEqual(calls, ["config-t0.7-r1.json", "config-baseline-end-r1.json"], "the arm, then the closing baseline")
        self.assertEqual([a["id"] for a in doc["arms"]], ["t0.7", "baseline-end"])
        self.assertEqual(doc["arms"][0]["overrides"], ["engine.temperature=0.7"])
        rows = doc["arms"][0]["rounds"][0]["rows"]
        self.assertEqual([r["kind"] for r in rows], ["coding"] * 3 + ["chat"] * 3 + ["turn"] * 2)
        self.assertEqual([r["name"] for r in rows if r["kind"] == "turn"], ["cold-32k", "second-turn"])
        self.assertEqual(doc["arms"][0]["rounds"][0]["turn"]["second-turn"]["needleHit"], False)
        self.assertIsNone(doc["arms"][0]["summary"]["identity"])
        self.assertEqual(doc["coverage"], {"planned": 2, "done": 2, "notRun": []})
        self.assertNotIn("The answer is 42", json.dumps(doc), "the document holds no reply text")
        self.assertIn("baseline-end", out.splitlines()[-1])
        self.assertIn("t0.7", out)

    def test_a_refused_arm_ends_its_rounds_and_the_sweep_goes_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, calls, doc = self.sweep(tmp, ["--arms", "x=temperature=0.7", "--rounds", "3"],
                                               wait=live.ServerDied("server stopped during load with code 78, see log"))
            self.assertEqual(code, 0, out)
        self.assertEqual(calls, ["config-x-r1.json", "config-baseline-end-r3.json"], "a start refused once is not tried again")
        self.assertIn("during load", doc["arms"][0]["rounds"][0]["error"])
        self.assertEqual(doc["coverage"]["done"], 0)
        self.assertEqual([n["round"] for n in doc["coverage"]["notRun"] if n.get("round")], [2, 3])

    def test_the_budget_leaves_a_round_unrun(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "ledger.json").write_text('{"spentSeconds": 3540, "blocks": []}', encoding="utf-8")
            code, out, calls, doc = self.sweep(tmp, ["--arms", "x=temperature=0.7", "--budget-min", "60"])
            self.assertEqual(code, 0, out)
        self.assertEqual(calls, [])
        self.assertEqual(doc["coverage"]["notRun"][0]["reason"], "budget")
        self.assertIn("not run:", out)


if __name__ == "__main__":
    unittest.main()
