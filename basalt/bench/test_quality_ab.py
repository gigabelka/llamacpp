#!/usr/bin/env python3
"""Tests of the quality A/B without a GPU: the checkers, the scoring, the paired statistics, the document's validation,
the HTTP client against a local stub, and the runner's refusal to start anything in a dry run or on a busy port.

  python -I basalt/bench/test_quality_ab.py                 run everything
  python -I basalt/bench/test_quality_ab.py --dump-fixtures  rewrite the fixtures the calculator's tests share

Standard library only. The stub is an http.server on a free port that answers like the engine's API for a few scripted
requests; nothing here starts Basalt or touches a card.
"""

import copy
import datetime
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import quality_ab  # noqa: E402
import quality_core as qc  # noqa: E402
import quality_live as live  # noqa: E402
import quality_plan as qp  # noqa: E402
import quality_stats as qs  # noqa: E402

FIXTURES = HERE / "fixtures"


def stream_events(mode):
    """What the stub streams for a request whose last message is `mode`."""
    delta = lambda **kw: {"choices": [{"index": 0, "delta": kw, "finish_reason": None}]}  # noqa: E731
    events = [delta(reasoning_content="Let me "), delta(reasoning_content="think."),
              {"choices": [{"index": 0, "delta": {"content": "The answer "}, "finish_reason": None}]},
              {"choices": [{"index": 0, "delta": {"content": "is 42.\nANSWER: 42"},
                            "finish_reason": "length" if mode == "LENGTH" else "stop"}]}]
    if mode == "LOGPROBS":
        events = [delta(reasoning_content="Let me "), delta(reasoning_content="think."),
                  {"choices": [{"index": 0, "delta": {"content": "OK"}, "finish_reason": "stop",
                                "logprobs": {"content": [{"token": "OK"}]}}]}]
    return events + [{"choices": [], "usage": {"prompt_tokens": 31, "completion_tokens": 7},
                      "timings": {"cache_n": 0, "predicted_per_second": 70.0}}]


class Stub(http.server.ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.requests, self.loading = [], 0
        # the window of the configuration the harness is bound to: the stub stands for that launcher's server
        self.health = {"service": "basalt", "loaded": True, "max_context": live.MAX_CONTEXT, "model": "stub"}
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)
        self.thread.start()

    def handle_error(self, request, client_address):
        pass                          # a client that left on a deadline is the test's doing, not the stub's

    @property
    def base(self):
        return f"http://127.0.0.1:{self.server_port}"

    def close(self):
        self.shutdown()
        self.server_close()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _json(self, status, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            if getattr(self.server, "healthError", None):
                self._json(self.server.healthError, {"error": "broken"})
                return
            if self.server.loading > 0:                 # the engine answers 503 with a progress while the model loads
                self.server.loading -= 1
                self._json(503, {"service": "basalt", "loaded": False, "progress": 0.2})
                return
            self._json(200, self.server.health)
        elif self.path == "/props":
            self._json(200, {"basalt": {"version": "0.7.3"}, "default_generation_settings": {"temperature": 0.6, "top_p": 0.8}})
        else:
            self._json(200, {})

    def do_POST(self):
        try:
            self._post()
        except (ConnectionError, BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass                      # the client gave up (a deadline test): the stub keeps serving

    def _post(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/apply-template":
            effort = body.get("reasoning_effort")
            text = {"low": "Reasoning effort is set to low.", "xhigh": "Reasoning effort is set to xhigh."}.get(effort, "")
            self._json(200, {"prompt": f"<|im_start|>system\n{text}\n<|im_end|>\n<|im_start|>user\nx<|im_end|>\n<|im_start|>assistant\n<think>\n"})
            return
        if self.path == "/tokenize":
            self._json(200, {"tokens": list(range(max(1, len(body.get("content", "")) // 5)))})
            return
        if self.path != "/v1/chat/completions":
            self._json(404, {"error": "no such route"})
            return
        self.server.requests.append(body)
        mode = body["messages"][-1]["content"][:12]
        if mode == "BAD":
            self._json(400, {"error": {"message": "prompt is 262200 tokens, the context is 262144"}})
            return
        if mode == "HANG":
            time.sleep(4)
            self._json(200, {})
            return
        if not body.get("stream"):
            self._json(200, {"choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"},
                                          "finish_reason": "stop"}], "usage": {"prompt_tokens": 12, "completion_tokens": 1},
                             "timings": {"cache_n": 0}})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.close_connection = True
        try:
            if mode == "SLOW-SSE":
                self.wfile.write(b": headers arrived, no model output yet\n\n")
                self.wfile.flush()
                time.sleep(0.7)
            for event in stream_events(mode):
                self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode("utf-8"))
                self.wfile.flush()
                time.sleep(0.03)
            if mode != "TRUNC":
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def row(arm, case, seed=1, passed=True, outcome="valid", variant=None, **extra):
    r = {"arm": arm, "caseId": case, "variant": variant, "seed": seed, "block": "A.core", "outcome": outcome,
         "passed": passed if outcome == "valid" else False, "cited": 0, "unsupported": 0, "abstain": None,
         "confidence": None, "answerHash": f"h-{case}-{int(passed)}", "tokensHash": None, "promptTokens": 100,
         "completionTokens": 50, "reusedTokens": 0, "finish": "stop", "ttftMs": 100.0, "ttfaMs": 900.0, "wallMs": 1000.0,
         "decodeTps": 70.0, "httpStatus": 200, "detail": None}
    r.update(extra)
    return r


def fixture_run():
    """A small valid document built from the generator's own case set: one seed, both arms, a made-up difference."""
    suite = qp.load_suite()
    cases = {c["caseId"]: c for c in suite["cases"] if c["tier"] == "core"}
    rows = []
    for arm in ("A", "B"):
        for cid, case in cases.items():
            checker = case["checker"]
            cited = len(checker["expected"]) if checker["type"] == "citations" and not checker.get("unanswerable") else 0
            bad = arm == "B" and cid in ("acc-01", "know-01", "ctx-02")
            rows.append(row(arm, cid, passed=not bad, cited=cited, unsupported=0,
                            abstain=True if checker.get("unanswerable") else None,
                            confidence=80.0 if checker["type"] == "json" and "confidence" in checker.get("expected", {}) else None,
                            answerHash=f"h-{cid}-{int(not bad)}"))
    effective = {k: {"value": 1, "source": "props", "verified": True} for k in list(live.OBSERVED) + ["reasoning-effort"]}
    run = {
        "schemaVersion": qs.SCHEMA_VERSION, "kind": "measurement", "stage": "B2", "runId": "fixture-b2", "createdAt": "2026-01-01T00:00:00+03:00",
        "engine": {"version": "0.7.3", "source": "test"}, "pack": {"sha256": "a" * 64},
        "template": {"name": "qwen4 encoder", "source": "test"},
        "stand": {"cpu": "x", "ramGiB": 1, "gpus": []},
        "suite": {"id": suite["suiteId"], "version": suite["version"], "sha256": suite["sha256"]},
        "scenario": {"shape": "single-and-multi-turn-text", "parallel": 1, "cache": "cold", "maxTokens": 4096},
        "arms": [{"id": "A", "role": "baseline", "effective": copy.deepcopy(effective)},
                 {"id": "B", "role": "candidate", "effective": copy.deepcopy(effective)}],
        "factors": [{"key": "model.temperature", "a": 0.6, "b": 1.0}],
        "cases": qc.case_index(cases.values()), "rows": rows, "essential": list(effective),
        "verification": "verified", "diagnostics": {}, "coverage": {"planned": len(rows), "done": len(rows), "notRun": []},
    }
    errors = qs.finalize(run)
    assert not errors, errors
    return run


# ============================================================================= checkers

class Checkers(unittest.TestCase):
    def case(self, checker, **extra):
        base = {"caseId": "x", "criterion": "accuracy", "checker": checker}
        base.update(extra)
        return base

    def ev(self, checker, content, **extra):
        return qc.evaluate_case(self.case(checker, **extra), content)

    def test_answer_line_and_spellings(self):
        ok = self.ev({"type": "answer", "expected": ["42"]}, "Thinking...\nANSWER: 42")
        self.assertTrue(ok["passed"] and ok["outcome"] == "valid")
        for text in ("ANSWER: 42.", "ANSWER: **42**", "answer = 42 tokens", "ANSWER: 42,0"):
            self.assertTrue(self.ev({"type": "answer", "expected": ["42"]}, text)["passed"], text)
        self.assertFalse(self.ev({"type": "answer", "expected": ["42"]}, "ANSWER: 43")["passed"])
        self.assertFalse(self.ev({"type": "answer", "expected": ["42"]}, "ANSWER: 420")["passed"])

    def test_missing_marker_and_short_reply(self):
        self.assertEqual(self.ev({"type": "answer", "expected": ["Mercury"]}, "Mercury")["outcome"], "valid")
        self.assertEqual(self.ev({"type": "answer", "expected": ["Mercury"]}, "I think it is Mercury because it orbits closest.")["outcome"], "invalid_format")
        self.assertEqual(self.ev({"type": "answer", "expected": ["x"]}, "")["outcome"], "invalid_format")

    def test_refusal_and_empty(self):
        reply = "I can't help with that request."
        self.assertEqual(self.ev({"type": "answer", "expected": ["x"]}, reply)["outcome"], "model_refusal")
        self.assertEqual(self.ev({"type": "answer", "expected": ["x"]}, "ANSWER: I can't help with providing this")["outcome"], "model_refusal")

    def test_clarify(self):
        self.assertTrue(self.ev({"type": "answer", "expected": ["UNCLEAR"], "clarify": True}, "How wide is the rectangle?")["passed"])
        self.assertTrue(self.ev({"type": "answer", "expected": ["UNCLEAR"], "clarify": True}, "ANSWER: UNCLEAR")["passed"])
        self.assertFalse(self.ev({"type": "answer", "expected": ["UNCLEAR"], "clarify": True}, "ANSWER: 44")["passed"])

    def test_json(self):
        good = self.ev({"type": "json", "expected": {"answer": ["Paris"], "confidence": "number"}}, '{"answer": "Paris", "confidence": 90}')
        self.assertTrue(good["passed"] and good["confidence"] == 90.0)
        fenced = self.ev({"type": "json", "expected": {"answer": ["Paris"]}}, "```json\n{\"answer\": \"Paris\"}\n```")
        self.assertTrue(fenced["passed"])
        self.assertEqual(self.ev({"type": "json", "expected": {"answer": ["Paris"]}}, "The answer is Paris")["outcome"], "invalid_format")
        wrong = self.ev({"type": "json", "expected": {"answer": ["Paris"], "confidence": "number"}}, '{"answer": "Lyon", "confidence": 90}')
        self.assertFalse(wrong["passed"])
        self.assertEqual(wrong["confidence"], 90.0)
        extra = self.ev({"type": "json", "exactKeys": ["a"], "expected": {"a": ["1"]}}, '{"a": 1, "b": 2}')
        self.assertIn("exact_keys", extra["violated"])
        self.assertEqual(self.ev({"type": "json", "expected": {"answer": ["5"]}}, '{"answer": NaN}')["outcome"], "invalid_format")

    def test_citations(self):
        checker = {"type": "citations", "pattern": r"\bINC-\d{4}\b", "allowed": ["INC-1001", "INC-1002", "INC-1003"], "expected": ["INC-1001", "INC-1003"]}
        self.assertTrue(self.ev(checker, "ANSWER: INC-1003, INC-1001")["passed"])
        missing = self.ev(checker, "ANSWER: INC-1001")
        self.assertFalse(missing["passed"])
        self.assertEqual((len(missing["cited"]), missing["unsupported"]), (1, 0))
        invented = self.ev(checker, "ANSWER: INC-1001, INC-9009")
        self.assertEqual((len(invented["cited"]), invented["unsupported"]), (2, 1))
        unknown = {"type": "citations", "pattern": r"\bINC-\d{4}\b", "allowed": [], "expected": [], "unanswerable": True}
        self.assertTrue(self.ev(unknown, "There is no such incident.\nANSWER: NONE")["abstain"])
        made_up = self.ev(unknown, "ANSWER: INC-7007")
        self.assertFalse(made_up["abstain"])
        self.assertEqual(made_up["unsupported"], 1)
        self.assertEqual(self.ev(unknown, "")["abstain"], None, "an empty answer is not an abstention")

    def test_constraints(self):
        rules = [{"id": "b", "kind": "exact_bullets", "count": 2}, {"id": "w", "kind": "forbidden_words", "words": ["very"]}]
        self.assertEqual(self.ev({"type": "constraints", "rules": rules}, "- Rain falls\n- Streets shine")["violated"], [])
        self.assertEqual(self.ev({"type": "constraints", "rules": rules}, "- Rain\n- Streets\n- Wind")["violated"], ["b"])
        self.assertEqual(self.ev({"type": "constraints", "rules": rules}, "- very rainy\n- Streets")["violated"], ["w"])
        self.assertEqual(self.ev({"type": "constraints", "rules": [{"id": "m", "kind": "max_words", "count": 3}]}, "one two three four")["violated"], ["m"])
        self.assertEqual(self.ev({"type": "constraints", "rules": [{"id": "p", "kind": "single_paragraph"}]}, "a\n\nb")["violated"], ["p"])
        self.assertEqual(self.ev({"type": "constraints", "rules": [{"id": "k", "kind": "no_markdown"}]}, "**bold**")["violated"], ["k"])
        self.assertEqual(self.ev({"type": "constraints", "rules": [{"id": "s", "kind": "script", "value": "latin"}]}, "Привет")["violated"], ["s"])
        self.assertEqual(self.ev({"type": "constraints", "rules": [{"id": "s", "kind": "sorted_lines", }]}, "1. blue\n2. Amber")["violated"], ["s"])

    def test_ignore_spaces_and_case(self):
        checker = {"type": "answer", "expected": ["r=5; s=[2, -1]"], "ignore_spaces": True}
        self.assertTrue(self.ev(checker, "ANSWER: r = 5; s = [2, -1]")["passed"])
        self.assertFalse(self.ev(checker, "ANSWER: r=5; s=[2, 1]")["passed"])


# ============================================================================= scoring

class Scoring(unittest.TestCase):
    def setUp(self):
        self.index = {"a": {"criteria": ["accuracy", "robustness"], "pair": None, "group": "a", "unanswerable": False, "stratum": None},
                      "b": {"criteria": ["accuracy"], "pair": None, "group": "b", "unanswerable": False, "stratum": None},
                      "h": {"criteria": ["hallucination"], "pair": None, "group": "h", "unanswerable": False, "stratum": None},
                      "u": {"criteria": ["hallucination"], "pair": None, "group": "u", "unanswerable": True, "stratum": None},
                      "r": {"criteria": ["robustness"], "pair": "a", "group": "r", "unanswerable": False, "stratum": None},
                      "c": {"criteria": ["consistency"], "pair": None, "group": "c", "unanswerable": False, "stratum": None},
                      "k": {"criteria": ["calibration"], "pair": None, "group": "k", "unanswerable": False, "stratum": None}}

    def test_pass_counts_every_outcome(self):
        rows = [row("A", "a", 1, True), row("A", "a", 2, False, "truncated"), row("A", "b", 1, False, "engine_refusal")]
        m = qs.criterion_metric(rows, self.index, "accuracy")
        self.assertEqual((m["numerator"], m["denominator"], m["value"]), (1, 3, round(1 / 3, 12)))
        self.assertEqual(m["outcomes"]["truncated"], 1)
        self.assertEqual(m["pass_valid"], 1.0, "the valid-only rate stands beside the coverage, not in place of it")

    def test_hallucination_needs_claims(self):
        rows = [row("A", "h", cited=4, unsupported=1), row("A", "h", seed=2, cited=2, unsupported=0),
                row("A", "h", seed=3, cited=0, outcome="invalid_format")]
        m = qs.criterion_metric(rows, self.index, "hallucination")
        self.assertEqual((m["numerator"], m["denominator"], m["value"]), (1, 6, round(1 / 6, 12)))
        self.assertEqual(qs.criterion_metric([row("A", "h", cited=0, outcome="invalid_format")], self.index, "hallucination")["value"],
                         None, "no claims, no rate: an empty answer is not zero hallucination")
        un = [row("A", "u", cited=0, abstain=True), row("A", "u", seed=2, cited=1, unsupported=1, abstain=False, passed=False)]
        m = qs.criterion_metric(un, self.index, "hallucination")
        self.assertEqual(m["strata"]["abstain_rate"], 0.5)
        self.assertEqual(m["strata"]["fabricated_on_unanswerable"], 1)

    def test_robustness_pairs(self):
        rows = [row("A", "a", 1, True), row("A", "r", 1, False, variant="p"), row("A", "a", 2, False), row("A", "r", 2, False, variant="p"),
                row("A", "r", 3, True, variant="p")]
        m = qs.criterion_metric(rows, self.index, "robustness")
        self.assertEqual((m["numerator"], m["denominator"], m["value"]), (-1, 2, -0.5), "a pair without its base is no pair")

    def test_consistency_groups_and_tokens(self):
        rows = [row("A", "c", 1, answerHash="x", tokensHash="t"), row("A", "c", 2, answerHash="x", tokensHash="t"),
                row("A", "c", 3, answerHash="y", tokensHash="u")]
        m = qs.criterion_metric(rows, self.index, "consistency")
        self.assertEqual((m["numerator"], m["denominator"], m["value"]), (1, 3, round(1 / 3, 12)))
        self.assertEqual(m["strata"], {"groups": 1, "token_identical_groups": 0})
        no_tokens = qs.criterion_metric([row("A", "c", 1, answerHash="x"), row("A", "c", 2, answerHash="x")], self.index, "consistency")
        self.assertEqual(no_tokens["strata"]["token_identical_groups"], 0, "rows without a token stream are not token-identical")
        alone = qs.criterion_metric([row("A", "c", 1)], self.index, "consistency")
        self.assertIsNone(alone["value"])

    def test_calibration_brier(self):
        perfect = [row("A", "k", n, passed=n == 1, confidence=100.0 if n == 1 else 0.0) for n in (1, 2)]
        self.assertEqual(qs.criterion_metric(perfect, self.index, "calibration")["value"], 0.0)
        worst = [row("A", "k", n, passed=n == 1, confidence=0.0 if n == 1 else 100.0) for n in (1, 2)]
        self.assertEqual(qs.criterion_metric(worst, self.index, "calibration")["value"], 1.0)
        mixed = perfect + [row("A", "k", 3, confidence=None)]
        m = qs.criterion_metric(mixed, self.index, "calibration")
        self.assertEqual(m["denominator"], 2)
        self.assertEqual(m["strata"]["no_confidence"], 1)
        self.assertEqual(m["strata"]["coverage"], round(2 / 3, 12))

    def test_paired_delta_by_hand(self):
        a = [row("A", "a", s, passed=s != 3) for s in (1, 2, 3)] + [row("A", "b", s, passed=False) for s in (1, 2)]
        b = [row("B", "a", s, passed=True) for s in (1, 2, 3)] + [row("B", "b", s, passed=s == 1) for s in (1, 2)]
        d = qs.paired(a, b, self.index, "accuracy", resamples=200)
        # case a: 2/3 -> 1 (+1/3); case b: 0 -> 1/2 (+1/2); the mean of the two deltas is 5/12 = 41.67 pp
        self.assertEqual(d["cases"], 2)
        self.assertAlmostEqual(d["value"], 100 * 5 / 12, places=4)
        self.assertAlmostEqual(d["a"], 100 * (2 / 3) / 2, places=4)
        self.assertAlmostEqual(d["b"], 100 * (1 + 1 / 2) / 2, places=4)
        self.assertEqual(d["verdict"], "too_few_cases")
        self.assertIsNone(d["ci_low"], "fewer than ten clusters give counters, not an interval")

    def test_paired_delta_uses_only_identical_attempt_keys(self):
        a = [row("A", "a", 1, passed=False), row("A", "a", 2, passed=True)]
        b = [row("B", "a", 2, passed=True), row("B", "a", 3, passed=False)]
        self.assertEqual(qs.paired(a, b, self.index, "accuracy")["value"], 0)
        b[0]["variant"] = "other"
        self.assertIsNone(qs.paired(a, b, self.index, "accuracy")["value"])

    def test_paired_interval_is_reproducible_and_honest(self):
        a = [row("A", f"c{n}", 1, passed=n % 2 == 0) for n in range(12)]
        b = [row("B", f"c{n}", 1, passed=True) for n in range(12)]
        index = {f"c{n}": {"criteria": ["accuracy"], "pair": None, "group": f"c{n}", "unanswerable": False, "stratum": None} for n in range(12)}
        first, again = qs.paired(a, b, index, "accuracy"), qs.paired(a, b, index, "accuracy")
        self.assertEqual(first, again)
        same = qs.paired(a, [row("B", f"c{n}", 1, passed=n % 2 == 0) for n in range(12)], index, "accuracy")
        self.assertEqual((same["verdict"], same["value"]), ("effect_not_resolved", 0.0))
        won = qs.paired(a, [row("B", f"c{n}", 1, passed=True) for n in range(12)], index, "accuracy")
        self.assertEqual((won["value"], won["verdict"]), (50.0, "interval_excludes_zero"))
        shifted = qs.paired(a, [row("B", f"c{n}", 1, passed=True) for n in range(12)], index, "hallucination")
        self.assertEqual(shifted["verdict"], "no_pairs", "a case outside the criterion gives the metric no cluster")

    def test_units(self):
        index = {f"c{n}": {"criteria": ["calibration"], "pair": None, "group": f"c{n}", "unanswerable": False, "stratum": None} for n in range(10)}
        a = [row("A", f"c{n}", 1, confidence=80.0) for n in range(10)]
        b = [row("B", f"c{n}", 1, confidence=40.0) for n in range(10)]
        d = qs.paired(a, b, index, "calibration")
        self.assertEqual(d["unit"], "brier_points")
        self.assertEqual(d["a"], 4.0, "a right answer at 80 costs 0.04")
        self.assertEqual(d["b"], 36.0, "a right answer at 40 costs 0.36")
        self.assertAlmostEqual(d["value"], 32.0, places=4)


# ============================================================================= validation

class Validation(unittest.TestCase):
    def test_valid_fixture(self):
        self.assertEqual(qs.validate_run(fixture_run()), [])
        self.assertTrue(qs.stored_metrics_agree(fixture_run()))

    def changed(self, mutate):
        run = fixture_run()
        mutate(run)
        return qs.validate_run(run)

    def test_rejects(self):
        for name in BROKEN:
            errors = qs.validate_run(broken_run(name))
            if name in EXPECTED:
                self.assertEqual(errors, EXPECTED[name], name)
            else:
                self.assertTrue(errors, name)
        self.assertIn("schemaVersion", " ".join(qs.validate_run(broken_run("unknown-schema"))))
        self.assertIn("not a finite number", " ".join(qs.validate_run(broken_run("nan"))))
        self.assertIn("zero denominator", " ".join(qs.validate_run(broken_run("zero-denominator"))))
        self.assertIn("duplicate", " ".join(qs.validate_run(broken_run("duplicate-row"))))
        self.assertIn("unverified", " ".join(qs.validate_run(broken_run("unverified-essential"))))
        self.assertIn("unknown or unverified", " ".join(qs.validate_run(broken_run("unknown-essential"))))
        self.assertIn("B − A", " ".join(qs.validate_run(broken_run("delta-sign"))))
        self.assertIn("unit must be pp", " ".join(qs.validate_run(broken_run("wrong-unit"))))
        self.assertIn("unknown", " ".join(qs.validate_run(broken_run("outcome-unknown"))))
        self.assertIn("confidence", " ".join(qs.validate_run(broken_run("overconfident"))))

    def test_the_kept_fixtures_are_what_this_file_writes(self):
        kept = json.loads((FIXTURES / "quality-ab-fixture-broken.json").read_text(encoding="utf-8"))
        self.assertEqual(kept, {"base": "quality-ab-fixture-valid.json", "cases": BROKEN})
        saved = json.loads((FIXTURES / "quality-ab-fixture-valid.json").read_text(encoding="utf-8"))
        self.assertEqual(qs.validate_run(saved), [])
        self.assertTrue(qs.stored_metrics_agree(saved))
        for name in BROKEN:
            self.assertEqual(qs.validate_run(apply_patch(copy.deepcopy(saved), BROKEN[name])), qs.validate_run(broken_run(name)), name)

    def test_nan_and_infinity_are_refused_on_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.json"
            for bad in ("NaN", "Infinity", "-Infinity"):
                path.write_text('{"x": ' + bad + '}', encoding="utf-8")
                with self.assertRaises(ValueError):
                    qs.load_run(path)
            path.write_text('{"a": 1}', encoding="utf-8")
            self.assertEqual(qs.load_run(path), {"a": 1})

    def test_a_demo_needs_no_engine(self):
        self.assertEqual(qs.validate_run(broken_run("demo")), [], "a demo is structurally checked and never a measurement")
        self.assertFalse(qs.stored_metrics_agree(broken_run("metrics-disagree")), "a reader catches a number the rows do not give")

    def test_dump_is_stable_and_text_free(self):
        run = fixture_run()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.json"
            qs.dump_run(run, path)
            qs.dump_run(fixture_run(), Path(tmp) / "again.json")
            self.assertEqual(path.read_bytes(), (Path(tmp) / "again.json").read_bytes())
            text = path.read_text(encoding="utf-8")
        self.assertNotIn("warehouse", text)
        self.assertNotIn("Mercury", text)


# ============================================================================= client and harness

class Harness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stub = Stub()

    @classmethod
    def tearDownClass(cls):
        cls.stub.close()

    def client(self):
        return live.Client(self.stub.base)

    def test_stream_is_timed_and_complete(self):
        record = self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "STREAM"}], "stream": True}, 20)
        self.assertEqual(record["content"], "The answer is 42.\nANSWER: 42")
        self.assertEqual(record["reasoning"], "Let me think.")
        self.assertEqual(record["finish"], "stop")
        self.assertEqual((record["usage"]["completionTokens"] if "completionTokens" in record["usage"] else record["usage"]["completion_tokens"]), 7)
        self.assertLessEqual(record["ttftMs"], record["ttfaMs"])
        self.assertLessEqual(record["ttfaMs"], record["wallMs"])

    def test_non_stream(self):
        record = self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "PLAIN"}], "stream": False}, 20)
        self.assertEqual((record["content"], record["finish"]), ("OK", "stop"))

    def test_length_and_cut_stream(self):
        self.assertEqual(self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "LENGTH"}], "stream": True}, 20)["finish"], "length")
        cut = self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "TRUNC"}], "stream": True}, 20)
        self.assertEqual(cut["finish"], "stop", "a stream that ends without [DONE] keeps what it sent")
        tokens = self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "LOGPROBS"}], "stream": True}, 20)
        self.assertEqual(tokens["tokens"], ["OK"])

    def test_sse_deadline_during_body(self):
        with self.assertRaises(live.Stalled):
            self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "SLOW-SSE"}], "stream": True}, 0.3)

    def test_http_400_and_timeout(self):
        with self.assertRaises(live.HttpError) as caught:
            self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "BAD"}], "stream": True}, 20)
        self.assertEqual(caught.exception.status, 400)
        with self.assertRaises(live.Stalled):
            self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "HANG"}], "stream": True}, 1.0)
        with self.assertRaises(live.Unreachable):
            live.Client("http://127.0.0.1:1").get("/health", 2)

    def test_classify(self):
        case = {"caseId": "x", "checker": {"type": "answer", "expected": ["42"]}}
        spec = {"caseId": "x", "seed": 1}
        stream = self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "STREAM"}], "stream": True}, 20)
        outcome, result, status, _ = quality_ab.classify(spec, stream, None, case)
        self.assertEqual((outcome, result["passed"], status), ("valid", True, 200))
        length = self.client().chat({"model": "stub", "messages": [{"role": "user", "content": "LENGTH"}], "stream": True}, 20)
        self.assertEqual(quality_ab.classify(spec, length, None, case)[0], "truncated")
        self.assertEqual(quality_ab.classify(spec, None, ("engine_refusal", 400, "long"), case)[0], "engine_refusal")
        self.assertEqual(quality_ab.classify(spec, None, ("harness_error", None, "port"), case)[0], "harness_error")
        r = quality_ab.row_of(qp.Arm("A", "baseline", "a", live.BASE_CONFIG, live.BASE_WRAPPER), spec, length, "truncated",
                              quality_ab.classify(spec, length, None, case)[1], 200, None, "A.core")
        self.assertEqual(r["outcome"], "truncated")
        self.assertEqual((r["promptTokens"], r["completionTokens"], r["reusedTokens"]), (31, 7, 0))
        self.assertEqual(r["decodeTps"], 70.0)

    def test_wait_loaded_passes_the_loading_answers(self):
        self.stub.loading = 3
        client = self.client()
        session = live.Session(client, "unused.json", live.BASE_WRAPPER, tempfile.gettempdir(), "unused.log")
        session.process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            health = session.wait_loaded(timeout=20)
            self.assertEqual(health["max_context"], 262144)
            self.assertEqual(self.stub.loading, 0)
        finally:
            session.process.kill()
            session.process.wait(timeout=10)
    def test_a_broken_health_answer_is_not_waited_out(self):
        self.stub.healthError = 500
        session = live.Session(self.client(), "unused.json", live.BASE_WRAPPER, tempfile.gettempdir(), "unused.log")
        session.process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            with self.assertRaises(live.HttpError) as caught:
                session.wait_loaded(timeout=20)
            self.assertEqual(caught.exception.status, 500)
        finally:
            session.process.kill()
            session.process.wait(timeout=10)
            del self.stub.healthError

    def test_session_waits_for_the_stub_and_ends_its_own_child(self):
        client = self.client()
        session = live.Session(client, "unused.json", live.BASE_WRAPPER, tempfile.gettempdir(), "unused.log")
        session.process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        session.job = live.Job()
        session.job.attach(session.process)
        try:
            self.assertEqual(session.wait_loaded(timeout=10)["max_context"], 262144)
            self.assertTrue(session.alive())
            session.client = live.Client("http://127.0.0.1:1")   # after the stop nothing of ours listens anywhere
        finally:
            self.assertTrue(session.stop(), "stop returns once the port is free")
        self.assertFalse(session.alive(), "the child of this session is gone")
        self.assertTrue(self.stub.requests is not None, "the stub, which is not ours to stop, is still serving")

    def test_job_kills_the_child_when_closed(self):
        job = live.Job()
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if not job.handle:
            child.kill()
            self.skipTest("no job object on this system")
        job.attach(child)
        job.close()
        child.wait(timeout=10)
        self.assertIsNotNone(child.poll())

    def test_busy_port_and_busy_card_stop_nothing(self):
        self.assertIn("in use", live.preflight(self.stub.server_port))
        self.assertEqual(self.stub.health["service"], "basalt")
        with mock.patch.object(live, "gpus", return_value=[{"index": 0, "name": "x", "usedMiB": 900, "totalMiB": 16000, "utilPct": 0, "driver": "1"}]):
            self.assertIn("GPU 0 is busy", live.preflight(1))
        with mock.patch.object(live, "port_open", return_value=False), \
             mock.patch.object(live, "gpus", return_value=[{"index": 0, "name": "x", "usedMiB": 0, "totalMiB": 16000, "utilPct": 0, "driver": "1"}]):
            self.assertIsNone(live.preflight(1))

    def test_dry_run_and_busy_stand_start_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(live.Session, "launch", side_effect=AssertionError("launched")):
            quiet = lambda *a: _capture(lambda: quality_ab.main(list(a) + ["--ledger", tmp + "/l.json"]))  # noqa: E731
            self.assertIn('"stage": "B2"', quiet("--dry-run", "--stage", "B2", "--set", "temperature=1.0"))
            self.assertIn("nothing started or stopped", quiet("--stage", "B2", "--port", str(self.stub.server_port)))
            self.assertIn('"stage": "B1"', quiet("--stage", "B1", "--port", str(self.stub.server_port), "--dry-run"))
            self.assertIn('"stage": "B0"', quiet("--stage", "B0", "--dry-run"))
            self.assertEqual([b["requests"] for b in json.loads(quiet("--stage", "B4", "--dry-run"))["blocks"]], [9, 9])

    def test_block_against_the_stub(self):
        """The whole block path without an engine: a fake launch, the stub's scripted replies, rows, raw log, ledger."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            calls = []

            def fake_launch(self):
                calls.append(self.config_path.name)
                self.process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                self.job = live.Job()
                self.job.attach(self.process)
                return self

            args = quality_ab.parse_args(["--stage", "B2", "--set", "temperature=1.0", "--port", str(self.stub.server_port),
                                          "--budget-min", "60", "--ledger", str(tmp / "ledger.json")])
            def fake_stop(session):
                session.job.close()
                session.process.wait(timeout=10)
                return True

            with mock.patch.object(live.Session, "launch", fake_launch), mock.patch.object(live.Session, "stop", fake_stop), \
                 mock.patch.object(live, "preflight", return_value=None), \
                 mock.patch.object(qp, "plan", return_value=[qp.Block(name, mock.MagicMock(id="A"), "core", [
                     {"caseId": f"acc-{n + offset:02d}", "variant": None, "seed": 1, "messages": [{"role": "user", "content": text}], "maxTokens": 100, "extra": {}}
                     for n, text in enumerate(("STREAM", "BAD", "LENGTH"))])
                     for name, offset in (("A.core", 1), ("A.extended", 4))]), \
                 mock.patch.object(quality_ab, "WORK", tmp), mock.patch.object(quality_ab, "REQUEST_TIMEOUT", 5), \
                 mock.patch.object(qs, "finalize", side_effect=lambda doc: []), mock.patch.object(quality_ab, "finish", return_value=[]):
                code = quality_ab.main(["--stage", "B2", "--set", "temperature=1.0", "--port", str(self.stub.server_port),
                                        "--budget-min", "60", "--ledger", str(tmp / "ledger.json")])
            self.assertEqual(code, 0)
            self.assertEqual(calls, ["config-A.core.json", "config-A.extended.json"], "two blocks: the estimate is recalibrated after each")
            doc = json.loads((tmp / ("quality-ab-b2-" + datetime.date.today().isoformat() + ".json")).read_text(encoding="utf-8"))
            self.assertEqual([r["outcome"] for r in doc["rows"]], ["valid", "engine_refusal", "truncated"] * 2)
            self.assertEqual(len(json.loads((tmp / "ledger.json").read_text(encoding="utf-8"))["blocks"]), 2)
            self.assertTrue((tmp / doc["diagnostics"]["dir"] / "raw.jsonl").exists(), "the raw replies went to the run's folder")
            self.assertEqual(json.loads((tmp / "ledger.json").read_text(encoding="utf-8"))["blocks"][0]["block"], "A.core")
            self.assertTrue((tmp / "calibration.json").exists(), "what the blocks measured feeds the next estimate")
            self.assertNotIn("The answer is 42", json.dumps(doc["rows"]), "the tracked document holds no answer text")
            self.assertEqual([f.name for f in tmp.glob("quality-ab-*.json")],
                             ["quality-ab-b2-" + datetime.date.today().isoformat() + ".json"],
                             "without --output the document goes to logs/quality-ab/<stage>-<date>.json")

    def test_budget_leaves_a_block_unrun(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "ledger.json").write_text('{"spentSeconds": 3590, "blocks": []}', encoding="utf-8")
            plan = json.loads(_capture(lambda: quality_ab.main(["--stage", "B1", "--port", str(self.stub.server_port), "--ledger", str(tmp / "ledger.json"), "--dry-run"])))
            self.assertEqual(plan["spentMinutes"], 59.8)
            block = qp.Block("A.core", mock.MagicMock(), "core", [{"maxTokens": 4096}] * 10)
            self.assertGreater(qp.estimate(block, {}), 0)
            self.assertEqual(plan["budgetMinutes"], 240.0)
        self.assertTrue(plan["totalEstimateMinutes"] > 0)


class Target(unittest.TestCase):
    """What `bind` changes for a pack that is not the default one: its window and the keys the engine refuses for it."""

    def setUp(self):
        self.saved = (live.PACK, live.MAX_CONTEXT, live.NOT_APPLICABLE)

    def tearDown(self):
        live.PACK, live.MAX_CONTEXT, live.NOT_APPLICABLE = self.saved

    def test_bind_takes_the_pack_and_the_window_of_the_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "muse.json"
            path.write_text(json.dumps({"models": [{"model": "C:/Basalt/models/Muse-Glimmer-1.5-30B-NVFP4.basalt",
                                                    "max-context": 131072}]}), encoding="utf-8")
            live.bind(path)
            self.assertEqual((live.PACK.name, live.MAX_CONTEXT), ("Muse-Glimmer-1.5-30B-NVFP4.basalt", 131072))
            self.assertEqual(live.NOT_APPLICABLE, ("suffix-draft", "prefill"))
            self.assertEqual([k for k in live.essential() if k in ("suffix-draft", "prefill", "spec")], ["spec"])
            fields = live.effective({"models": [{}], "engine": {}}, [], "serve_reason-xhigh.py", "")
            self.assertEqual([k for k in ("suffix-draft", "prefill") if k in fields], [])
            live.bind(live.BASE_CONFIG)
            self.assertEqual((live.NOT_APPLICABLE, live.MAX_CONTEXT), ((), 262144))
            self.assertIn("suffix-draft", live.essential())

    def test_the_muse_console_line_and_template_verify_the_effort_and_the_window(self):
        console = "[server] muse-glimmer-1.5 ctx=262144 kv=int8 verify-window=16 temp=1.0 top_p=0.95 top_k=64 vision=gpu0\n"
        probe = "<|start|>system<|message|>Reasoning strength: 512."
        fields = live.effective({"models": [{}], "engine": {}}, [{"max_context": 262144, "kv": "int8"}],
                                 "serve_reason-xhigh.py", probe, console)
        self.assertEqual((fields["spec"]["value"], fields["spec"]["source"]), (16, "console"))
        self.assertEqual((fields["temperature"]["value"], fields["top-k"]["value"]), (1.0, 64))
        self.assertEqual((fields["reasoning-effort"]["value"], fields["template-effort"]["verified"]), ("xhigh", True))

    def test_a_server_key_is_placed_in_the_server_block(self):
        config = live.load_config(live.BASE_CONFIG)
        self.assertEqual(live.parse_set("server.thinking-temperature=0.8", config), ("server", "thinking-temperature", 0.8))
        base = qp.Arm("A", "baseline", "a", live.BASE_CONFIG, live.BASE_WRAPPER)
        arm = qp.Arm("B", "candidate", "b", live.BASE_CONFIG, live.BASE_WRAPPER, [("server", "thinking-temperature", 0.8)])
        self.assertEqual(arm.describe()["server"]["thinking-temperature"], 0.8)
        self.assertEqual(arm.factors(base), [{"key": "server.thinking-temperature", "a": None, "b": 0.8}])
        with tempfile.TemporaryDirectory() as tmp:
            written = live.write_config(config, [("server", "thinking-temperature", 0.8)], Path(tmp) / "c.json")
            self.assertEqual(written["server"]["thinking-temperature"], 0.8)


def _capture(fn):
    import io
    import contextlib
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn()
    return out.getvalue()


# ============================================================================= the case set

class CaseSet(unittest.TestCase):
    def test_long_context_finds_the_token_covering_the_boundary(self):
        import quality_long as ql

        class Tokenizer:
            pieces = {0: "prefix:", 1: " fact", 2: " suffix", 3: "prefix: "}

            def call(self, method, path, body, timeout):
                if path == "/tokenize":
                    return {"tokens": [3]}
                return {"content": "".join(self.pieces[t] for t in body["tokens"])}

        self.assertEqual(ql._position(Tokenizer(), "prefix: fact suffix", [0, 1, 2], "fact"), 1)
        self.assertIsNone(ql._position(Tokenizer(), "prefix: fact suffix", [0, 1, 2], "missing"))


    def test_file_is_what_the_generator_writes(self):
        import subprocess
        done = subprocess.run([sys.executable, "-I", str(HERE / "quality_cases" / "gen_pilot.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_keys_and_ids(self):
        done = subprocess.run([sys.executable, "-I", str(HERE / "quality_cases" / "check_cases.py")], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_every_criterion_has_cases_in_each_tier(self):
        suite = qp.load_suite()
        for tier in ("core", "extended"):
            pilot = [c for c in suite["cases"] if c["tier"] == tier and c["split"] == "pilot"]
            for criterion in qc.CRITERIA:
                self.assertTrue(any(criterion in qc.case_criteria(c) for c in pilot), (criterion, tier))

    def test_holdout_stays_out_of_a_pilot_plan(self):
        suite = qp.load_suite()
        a = qp.Arm("A", "baseline", "a", live.BASE_CONFIG, live.BASE_WRAPPER)
        b = qp.Arm("B", "candidate", "b", live.BASE_CONFIG, live.BASE_WRAPPER)
        blocks = qp.plan("B2", (a, b), suite)
        ids = {s["caseId"] for b in blocks for s in b.requests}
        self.assertFalse(ids & {c["caseId"] for c in suite["holdout"]})
        self.assertEqual(len(blocks), 4, "core A, core B, extended B, extended A")
        self.assertEqual([b.arm.id for b in blocks], ["A", "B", "B", "A"])
        paraphrase_seeds = {s["seed"] for b in blocks for s in b.requests if s["caseId"].startswith("con-")}
        self.assertEqual(paraphrase_seeds, {1}, "a paraphrase runs at the first seed only")

    def test_identity_plan(self):
        a = qp.Arm("A", "baseline", "a", live.BASE_CONFIG, live.BASE_WRAPPER)
        blocks = qp.plan("B1", (a, qp.Arm("B", "candidate", "b", live.BASE_CONFIG, live.BASE_WRAPPER)), {})
        self.assertEqual([b.name for b in blocks], ["A.greedy", "B.greedy", "A.seeded", "B.seeded"])
        greedy = blocks[0].requests
        self.assertEqual(len(greedy), 12)
        self.assertEqual(greedy[0]["extra"], {"temperature": 0})
        self.assertEqual(len(blocks[2].requests), 36, "the same twelve prompts at three seeds")


# The broken documents the two validators share, as patches of the valid one: small enough to keep, and the same
# edits for Python here and for the calculator's model block.
NAN = {"nan": True}
BROKEN = {
    "unknown-schema": [{"path": ["schemaVersion"], "value": 2}],
    "nan": [{"path": ["metrics", "A", "accuracy", "value"], "value": NAN}],
    "zero-denominator": [{"path": ["metrics", "A", "accuracy", "denominator"], "value": 0}],
    "duplicate-row": [{"path": ["rows"], "appendCopyOf": 0}],
    "unverified-essential": [{"path": ["arms", 1, "effective", "temperature", "verified"], "value": False}],
    "unknown-essential": [{"path": ["arms", 1, "effective", "kv"], "remove": True}],
    "delta-sign": [{"path": ["metrics", "delta", "accuracy", "value"], "value": 5.0}],
    "wrong-unit": [{"path": ["metrics", "delta", "accuracy", "unit"], "value": "proportion"}],
    "metrics-disagree": [{"path": ["metrics", "A", "accuracy", "value"], "value": 0.99}],
    "outcome-unknown": [{"path": ["rows", 0, "outcome"], "value": "fine"}],
    "overconfident": [{"path": ["rows", 0, "confidence"], "value": 140}],
    "demo": [{"path": ["kind"], "value": "demo"}, {"path": ["verification"], "value": "unverified"},
             {"path": ["engine"], "value": {}}, {"path": ["pack"], "value": {}}, {"path": ["template"], "value": {}}],
}
EXPECTED = {"demo": []}


def apply_patch(run, patches):
    """Set, remove or append a copy through a path. `{"nan": True}` writes a value no JSON file may hold."""
    for patch in patches:
        node = run
        path = patch["path"] if "appendCopyOf" in patch else patch["path"][:-1]   # an append names the list itself
        for key in path:
            node = node[int(key)] if isinstance(node, list) else node[key]
        last = patch["path"][-1]
        if "appendCopyOf" in patch:
            node.append(copy.deepcopy(node[patch["appendCopyOf"]]))
        elif patch.get("remove"):
            if isinstance(node, list):
                del node[int(last)]
            else:
                del node[last]
        else:
            value = float("nan") if patch["value"] == NAN else patch["value"]
            node[int(last) if isinstance(node, list) else last] = value
    return run


def broken_run(name):
    return apply_patch(fixture_run(), BROKEN[name])


def dump_fixtures():
    FIXTURES.mkdir(parents=True, exist_ok=True)
    (FIXTURES / "quality-ab-fixture-valid.json").write_text(json.dumps(fixture_run(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (FIXTURES / "quality-ab-fixture-broken.json").write_text(json.dumps({"base": "quality-ab-fixture-valid.json", "cases": BROKEN}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {FIXTURES}")


if __name__ == "__main__":
    if "--dump-fixtures" in sys.argv:
        dump_fixtures()
    else:
        unittest.main()
