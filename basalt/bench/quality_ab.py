#!/usr/bin/env python3
"""The quality A/B runner: plans a stage, runs its blocks on the stand's own server and writes a versioned run document.

Standard library only; run with the system Python. It starts one server at a time on port 8080 with both cards, from a
temporary copy of a launch configuration under logs/, and never touches a process it did not start.

  python -I basalt/bench/quality_ab.py --dry-run --stage B2 --set temperature=1.0
  python -I basalt/bench/quality_ab.py --stage B0
  python -I basalt/bench/quality_ab.py --stage B2 --set temperature=1.0 --publish
  python -I basalt/bench/quality_ab.py --stage B3-thinking --candidate-wrapper basalt/scripts/serve_reason-low.py
  python -I basalt/bench/quality_ab.py --stage B2 --set temperature=1.0 --resume

`--set [engine.|model.]key=value` changes the candidate arm only; without a prefix the key goes where the base file has
it. The budget (`--budget-min`, 240 by default) is cumulative over every invocation: a ledger under logs/ holds the
seconds the stand has already spent, and a block that does not fit is left as `not_run(budget)`.
"""

import argparse
import datetime
import hashlib
import json
import shutil
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality_core as qc  # noqa: E402
import quality_live as live  # noqa: E402
import quality_plan as qp  # noqa: E402
import quality_stats as qs  # noqa: E402

WORK = ROOT / "logs" / "quality-ab"
RESULTS = ROOT / "basalt" / "bench" / "results"
INDEX = RESULTS / "quality-ab-index.json"
REQUEST_TIMEOUT = 180
SHUTDOWN_RESERVE = 75
COLD_CONFIG = [("engine", "prompt-cache", 0), ("engine", "prompt-cache-root", 0)]


class BudgetEnded(Exception):
    """The active block has run out of time."""


class Busy(Exception):
    """The stand is not idle: the run ends without stopping anything."""


class Ledger:
    """The stand's seconds already spent on this task, kept across invocations."""

    def __init__(self, path):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {"spentSeconds": 0.0, "blocks": []}

    @property
    def spent(self):
        return float(self.data.get("spentSeconds", 0))

    def add(self, seconds, block):
        self.data["spentSeconds"] = round(self.spent + seconds, 1)
        self.data["blocks"].append({"block": block, "seconds": round(seconds, 1)})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1) + "\n", encoding="utf-8")
        tmp.replace(self.path)


def _rel(path):
    """A path as the document names it: relative to the repository when it is inside it."""
    path = Path(path)
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ----------------------------------------------------------------------------- one request

def build_body(spec, model, arm, run_id):
    body = {"model": model, "messages": spec["messages"], "max_tokens": spec["maxTokens"], "stream": True,
            "stream_options": {"include_usage": True}, "seed": spec["seed"],
            "session_id": f"qa-{run_id}-{arm.id}-{spec['caseId']}-{spec['seed']}-{spec['variant'] or 'b'}"}
    body.update(spec.get("extra") or {})
    body.update(arm.request)
    if spec.get("logprobs"):
        body.update({"logprobs": True, "top_logprobs": 1})
    return body


def row_of(arm, spec, record, outcome, result, status, detail, block):
    """The tracked form of one reply: counts and hashes, never the text."""
    usage = (record or {}).get("usage") or {}
    timings = (record or {}).get("timings") or {}
    tokens = (record or {}).get("tokens") or []
    completion = usage.get("completion_tokens") or timings.get("predicted_n")
    valid = outcome == "valid"
    decode = timings.get("predicted_per_second")
    if not decode and record and completion and record.get("ttftMs") is not None and record.get("wallMs", 0) > record["ttftMs"] + 500:
        decode = round((completion - 1) * 1000 / (record["wallMs"] - record["ttftMs"]), 2)
    return {
        "arm": arm.id, "caseId": spec["caseId"], "variant": spec.get("variant"), "seed": spec["seed"], "block": block,
        "outcome": outcome, "passed": bool(valid and result["passed"]),
        "cited": len(result["cited"]), "unsupported": result["unsupported"],
        "abstain": result["abstain"] if valid else None, "confidence": result["confidence"] if valid else None,
        "answerHash": result["answer_hash"],
        "tokensHash": hashlib.sha256("\x00".join(tokens).encode("utf-8")).hexdigest() if tokens else None,
        "promptTokens": usage.get("prompt_tokens") or timings.get("prompt_n"),
        "completionTokens": completion, "reusedTokens": timings.get("cache_n"),
        "reasoningChars": len((record or {}).get("reasoning") or ""), "answerChars": len((record or {}).get("content") or ""),
        "finish": (record or {}).get("finish"), "ttftMs": (record or {}).get("ttftMs"), "ttfaMs": (record or {}).get("ttfaMs"),
        "wallMs": (record or {}).get("wallMs"), "decodeTps": decode, "prefillTps": timings.get("prompt_per_second"),
        "httpStatus": status, "detail": detail,
    }


def classify(spec, record, transport, case):
    """(outcome, the checker's result, http status, a short detail) for one reply."""
    if transport:
        kind, status, detail = transport
        return kind, qc.evaluate_case(case, ""), status, detail
    # An identity row hashes all the reply said, thought and written: B1 and the drafting stage compare whole streams.
    text = ((record.get("reasoning") or "") + "\n" + (record.get("content") or "")) if spec.get("identity") \
        else (record.get("content") or "")
    result = qc.evaluate_case(case, text)
    outcome = "truncated" if record.get("finish") == "length" else result["outcome"]
    return outcome, result, 200, ",".join(result["violated"]) or None


# ----------------------------------------------------------------------------- one block: one server start

def _template_info(props):
    """What `/props` said of the chat template: its text hashed (the text itself stays under logs/), its size and caps."""
    props = props if isinstance(props, dict) else {}
    template = props.get("chat_template")
    return {"sha256": hashlib.sha256(template.encode("utf-8")).hexdigest() if isinstance(template, str) else None,
            "chars": len(template) if isinstance(template, str) else None, "caps": props.get("chat_template_caps"),
            "buildInfo": props.get("build_info")}


def snapshot(session, client, arm, workdir, config, probes, name):
    """What the running server reports about itself. Kept whole under logs/ and reduced into the arm's effective
    values: `/props`, `/health` and `/v1/status`, the console's configuration line, the template's effort levels, and
    one request whose cap is the whole window (accepted when fit-max-tokens clamps it)."""
    data = {"health": _try(client.get, "/health"), "props": _try(client.get, "/props"),
            "status": _try(client.get, "/v1/status"), "models": _try(client.get, "/v1/models")}
    model = session.model or config["models"][0].get("alias")
    data["templates"] = {str(effort): live.template_probe(client, model, effort) for effort in probes}
    fit = None
    try:
        reply = client.chat({"model": model, "messages": [{"role": "user", "content": "Reply with the single word OK."}],
                             "max_tokens": live.MAX_CONTEXT, "stream": False, "seed": 1,
                             "session_id": "fit-probe"}, 180)
        fit = reply.get("finish") is not None
        data["fitProbe"] = {"status": 200, "finish": reply.get("finish"), "reused": (reply.get("timings") or {}).get("cache_n")}
    except live.HttpError as e:
        fit = False if e.status == 400 else None
        data["fitProbe"] = {"status": e.status, "error": str(e.body)[:200]}
    except (live.Unreachable, live.Stalled) as e:
        data["fitProbe"] = {"status": None, "error": str(e)}
    console = session.console().splitlines()
    data["console"] = [l for l in console if l.startswith("[server]") and " kv=" in l] + [l for l in console if "lossy=" in l]
    data["consoleConfig"] = data["console"][0] if data["console"] else ""
    data["template"] = _template_info(data["props"])
    data["gpusAfterLoad"] = live.gpus()
    (Path(workdir) / f"snapshot-{name}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    probe = data["templates"].get(str(live.WRAPPER_EFFORT.get(arm.wrapper.name)), "")
    arm.effective = live.effective(config, [data["health"], data["props"], data["status"]], arm.wrapper.name, probe,
                                   session.console(), fit)
    arm.snapshot = data
    return data


def _try(fn, path):
    try:
        return fn(path)
    except (live.HttpError, live.Unreachable, live.Stalled) as e:
        return {"error": str(e)}


def run_block(block, doc, args, ledger, calibration, loads, raw):
    arms = {a.id: a for a in doc["_arms"]}
    arm = arms[getattr(block.arm, "id", block.arm)]
    client = live.Client(f"http://127.0.0.1:{args.port}")
    workdir = doc["_dir"]
    idle = live.preflight(args.port)
    if idle:
        raise Busy(idle)
    pcie_before = live.pcie_replays()
    config_path = workdir / f"config-{block.name}.json"
    declared = arm.describe()
    declared.setdefault("server", {}).update(host="127.0.0.1", port=args.port)
    config = live.write_config(declared, [], config_path)
    print(f"[{block.name}] starting {arm.wrapper.name}; {len(block.requests)} requests, estimate "
          f"{qp.estimate(block, calibration)} s (spent {ledger.spent / 60:.1f} min)", flush=True)
    started = time.monotonic()
    name = block.name if not (workdir / f"{block.name}.console.log").exists() else f"{block.name}-restart-{time.time_ns()}"
    deadline = started + args.budget_min * 60 - ledger.spent - SHUTDOWN_RESERVE
    session = live.Session(client, config_path, arm.wrapper, workdir, f"{name}.console.log")
    client.deadline = deadline
    def remaining(limit):
        left = deadline - time.monotonic()
        if left <= 0:
            raise BudgetEnded
        return min(limit, left)
    spent = False
    try:
        session.launch()
        session.wait_loaded(remaining(300))
        loads.append(session.load_s)
        data = snapshot(session, client, arm, workdir, config, doc["_probes"], name)
        print(f"[{block.name}] loaded in {session.load_s} s; effort {arm.effective['template-effort']['value']}; "
              f"unverified: {[k for k, f in arm.effective.items() if not f['verified']]}", flush=True)
        observed = {k: data[k] for k in ("health", "models", "template", "gpusAfterLoad")}
        public_arm = next(a for a in doc["arms"] if a["id"] == arm.id)
        earlier = public_arm.get("snapshot") or {}
        if earlier and (public_arm["effective"] != arm.effective or
                        earlier.get("template", {}).get("sha256") != data["template"]["sha256"]):
            doc["diagnostics"]["snapshotMismatch"] = block.name
            raise live.ServerDied("effective settings or template changed between blocks of one arm")
        public_arm.update(effective=arm.effective, snapshot=observed)
        save(doc)
        model = session.model or config["models"][0].get("alias")
        for spec in block.requests:
            key = (arm.id, spec["caseId"], spec["variant"], spec["seed"])
            if key in doc["_done"]:
                continue
            if spec.get("long"):                      # built and sized now, with this server's tokenizer
                import quality_long
                spec["messages"], spec["longFacts"] = quality_long.render_case(
                    client, model, doc["_cases"][spec["caseId"]], live.WRAPPER_EFFORT.get(arm.wrapper.name))
            body = build_body(spec, model, arm, doc["runId"])
            record, transport = None, None
            try:
                record = client.chat(body, remaining(REQUEST_TIMEOUT))
            except live.HttpError as e:
                transport = ("engine_refusal", e.status, str(e.body)[:200])
            except live.Stalled:
                transport = ("timeout", None, "deadline")
            except live.Unreachable as e:
                if session.alive():
                    transport = ("harness_error", None, str(e))
                else:
                    transport = ("engine_refusal", None, f"server exited with code {session.process.poll()}")
            outcome, result, status, detail = classify(spec, record, transport, doc["_cases"][spec["caseId"]])
            new_row = row_of(arm, spec, record, outcome, result, status, detail, block.name)
            if spec.get("longFacts"):
                observed = new_row["promptTokens"]
                sized = spec["longFacts"]["sizedTokens"]
                new_row["longContext"] = dict(spec["longFacts"], promptTokens=observed,
                                              inputMatchesSizing=None if observed is None else observed == sized,
                                              outputTruncated=outcome == "truncated", refused=outcome == "engine_refusal")
            doc["rows"].append(new_row)
            raw.write(json.dumps({"arm": arm.id, **{k: spec[k] for k in ("caseId", "variant", "seed")},
                                  "extra": spec.get("extra"), "content": (record or {}).get("content"),
                                  "reasoning": (record or {}).get("reasoning"), "finish": (record or {}).get("finish"),
                                  "tokens": (record or {}).get("tokens")}, ensure_ascii=False) + "\n")
            raw.flush()
            if outcome != "harness_error":
                doc["_done"].add(key)
            last = doc["rows"][-1]
            print(f"  {spec['caseId']} {spec['variant'] or ''} s{spec['seed']}: {outcome} pass={last['passed']} "
                  f"out={last['completionTokens']} reused={last['reusedTokens']} {round((last['wallMs'] or 0) / 1000, 1)} s",
                  flush=True)
            save(doc)                     # every reply: an interrupted run then loses no measured row
            if outcome in ("timeout", "harness_error") or not session.alive():
                raise live.ServerDied(f"{block.name}: stopped after {spec['caseId']} seed {spec['seed']}: {outcome}")
    finally:
        spent = session.stop()
        ledger.add(time.monotonic() - started, block.name)
        notes = doc.setdefault("diagnostics", {})
        notes.setdefault("engineLog", {})[block.name] = live.interesting(session.engine_log())[:200]
        notes.setdefault("gpuAfter", {})[block.name] = live.gpus()
        notes.setdefault("pcie", {})[name] = {"before": pcie_before, "after": live.pcie_replays()}
        notes.setdefault("consoleLog", {})[block.name] = _rel(session.log_path)
        notes.setdefault("loadS", {})[block.name] = session.load_s
    print(f"[{block.name}] stopped, port and cards {'free' if spent else 'STILL BUSY'}", flush=True)
    return spent


def public(doc):
    """The document as it is written: the runner's private keys (those starting with `_`) left out."""
    return {k: v for k, v in doc.items() if not k.startswith("_")}


def save(doc):
    qs.dump_run(public(doc), doc["_path"])


# ----------------------------------------------------------------------------- the document

def fixed_config_digest(config):
    """Fingerprint everything not represented by the checked effective settings."""
    fixed = json.loads(json.dumps(config))
    for key, (place, _) in live.OBSERVED.items():
        if key == "reproducible":  # invisible to the calculator; not interchangeable
            continue
        (fixed["engine"] if place == "engine" else fixed["models"][0]).pop(key, None)
    fixed["models"][0].pop("reasoning-effort", None)  # pinned and verified by the wrapper
    return hashlib.sha256(json.dumps(fixed, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def protocol_digest(stage, args, suite, arms, blocks):
    plan = [stage, suite["sha256"], args.port, args.cold,
            [(a.describe(), sha256_file(a.wrapper), a.request) for a in arms],
            [(b.name, b.requests) for b in blocks]]
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def new_doc(stage, args, suite, arms, blocks):
    run_id = f"{stage.lower().replace(' ', '-')}-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    workdir = WORK / run_id
    workdir.mkdir(parents=True, exist_ok=True)
    config = arms[0].describe()
    identity = stage in qp.IDENTITY_STAGES
    doc = {
        "schemaVersion": qs.SCHEMA_VERSION, "kind": "measurement", "stage": stage, "stageName": qp.STAGES[stage],
        "runId": run_id, "createdAt": now(), "engine": {}, "pack": {}, "template": {}, "stand": live.stand(),
        "suite": {"id": suite["suiteId"], "version": suite.get("version", "1.0.0"), "sha256": suite["sha256"],
                  "file": Path(args.suite).name if not identity else "built into quality_plan.py"},
        "scenario": {"shape": "single-turn-text" if identity else "single-and-multi-turn-text", "parallel": 1,
                     "cache": "unknown", "cachePolicy": "disabled" if args.cold else "profile", "maxTokens": blocks[0].requests[0]["maxTokens"] if blocks[0].requests else None,
                     "seeds": list(args.seeds), "extendedSeeds": list(args.extended_seeds), "sampled": not identity, "repeats": args.repeats},
        "seedPolicy": "The request's `seed` field; each request has its own session_id and runs alone; the core "
                      "tier takes every seed, the extended tier its own seeds, a paraphrase the first seed only.",
        "protocolSha256": protocol_digest(stage, args, suite, arms, blocks),
        "order": [b.name for b in blocks], "factors": arms[1].factors(arms[0]),
        "arms": [{"id": a.id, "role": a.role, "label": a.label, "config": _rel(a.config),
                  "wrapper": a.wrapper.name, "wrapperSha256": sha256_file(a.wrapper), "overrides": a.overrides,
                  "request": a.request, "effective": {}} for a in arms],
        "cases": qc.case_index(suite["cases"]), "rows": [],
        "essential": list(live.essential()), "verification": "unverified",
        "diagnostics": {"dir": _rel(workdir), "notApplicable": list(live.NOT_APPLICABLE)},
        "coverage": {"planned": sum(len(b.requests) for b in blocks), "done": 0, "notRun": []},
        "_dir": workdir, "_path": None, "_arms": arms, "_cases": {c["caseId"]: c for c in suite["cases"]},
        "_done": set(), "_probes": [None, "low", "medium", "xhigh"] if stage == "B0" else [live.WRAPPER_EFFORT.get(a.wrapper.name) for a in arms],
    }
    return doc


def describe_identity(doc):
    """B1 and the drafting stage: how often the same prompt gave the same reply in the two arms."""
    by = {(r["arm"], r["caseId"], r["variant"], r["seed"]): r for r in doc["rows"]}
    out = {}
    for stratum in sorted({r["variant"] for r in doc["rows"] if r["variant"]}):
        pairs = [(by[k], by[("B", k[1], k[2], k[3])]) for k in by if k[0] == "A" and k[2] == stratum and ("B", k[1], k[2], k[3]) in by]
        out[stratum] = {
            "pairs": len(pairs),
            "token_pairs": sum(1 for a, b in pairs if a.get("tokensHash") and b.get("tokensHash")),
            "identical_tokens": sum(1 for a, b in pairs if a.get("tokensHash") and a["tokensHash"] == b["tokensHash"]),
            "identical_text": sum(1 for a, b in pairs if a["answerHash"] == b["answerHash"]),
            "both_finished": sum(1 for a, b in pairs if a["outcome"] == "valid" and b["outcome"] == "valid"),
        }
    return out


def finish(doc, stage):
    """Fill what only the finished run knows, score it and validate it."""
    done, planned = len(doc["rows"]), doc["coverage"]["planned"]
    doc["coverage"]["done"] = done
    doc["completedAt"] = now()
    prompt = [r["promptTokens"] for r in doc["rows"] if r.get("promptTokens") and r["caseId"] not in ("adm-t2", "adm-t3", "adm-t4")]
    if prompt:
        doc["scenario"]["promptTokens"] = {"min": min(prompt), "max": max(prompt), "median": statistics.median(prompt)}
    rates = [r["decodeTps"] for r in doc["rows"] if r.get("decodeTps") and r["outcome"] == "valid"]
    if rates:
        doc["diagnostics"]["decodeTps"] = {"median": round(statistics.median(rates), 2), "n": len(rates)}
    reused = [r.get("reusedTokens") for r in doc["rows"] if r.get("httpStatus") == 200]
    doc["scenario"]["cache"] = ("mixed" if any(n is not None and n > 0 for n in reused) else
                                "cold" if reused and all(n == 0 for n in reused) else "unknown")
    unverified = sorted({k for arm in doc["arms"] for k in doc["essential"] if not (arm["effective"].get(k) or {}).get("verified")})
    known = bool(doc["engine"].get("version") and doc["pack"].get("sha256") and doc["template"].get("sha256") and
                 not doc["diagnostics"].get("snapshotMismatch"))
    doc["verification"] = "verified" if known and not unverified else "unverified"
    doc["diagnostics"]["unverified"] = unverified
    if stage in qp.IDENTITY_STAGES:
        doc["diagnostics"]["identity"] = describe_identity(doc)
    errors = qs.finalize(doc)
    doc["diagnostics"]["validation"] = errors
    return errors


# ----------------------------------------------------------------------------- main

def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--stage", default="B2", choices=sorted(qp.STAGES))
    p.add_argument("--suite", default=None, help="the case set (default: the pilot; long-context-v1.json for B4)")
    p.add_argument("--dry-run", action="store_true", help="print the plan and its time estimate; start nothing")
    p.add_argument("--baseline", default=str(live.BASE_CONFIG))
    p.add_argument("--candidate", default=None, help="the candidate's base configuration (default: the baseline's)")
    p.add_argument("--baseline-wrapper", default=str(live.BASE_WRAPPER))
    p.add_argument("--candidate-wrapper", default=None)
    p.add_argument("--set", action="append", default=[], metavar="[engine.|model.]KEY=VALUE")
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--extended-seeds", default="1")
    p.add_argument("--tiers", "--case-set", default=None)
    p.add_argument("--cold", action="store_true", help="disable prompt checkpoints in both arms; report reuse from telemetry")
    p.add_argument("--repeats", type=int, default=1, help="attempts per case and seed, distinguished by variant")
    p.add_argument("--max-tokens", type=int, default=4096)
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--budget-min", "--time-budget-min", type=float, default=240.0)
    p.add_argument("--ledger", default=str(WORK / "budget.json"))
    p.add_argument("--output", default=None)
    p.add_argument("--resume", action="store_true", help="continue the stage's document of today")
    p.add_argument("--publish", action="store_true", help="copy a complete verified quality run into basalt/bench/results")
    p.add_argument("--pack-sha256", default=None)
    args = p.parse_args(argv)
    args.seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    args.extended_seeds = [int(s) for s in args.extended_seeds.split(",") if s.strip()]
    args.tiers = tuple(t for t in (args.tiers or ("long" if args.stage == "B4" else "core,extended")).split(",") if t)
    args.suite = args.suite or str(qp.CASES.with_name("long-context-v1.json") if args.stage == "B4" else qp.CASES)
    if not 0 < args.budget_min <= 240 or not 1 <= args.port <= 65535 or not 1 <= args.max_tokens <= live.MAX_CONTEXT:
        p.error("budget must be within 0..240 min, port within 1..65535 and cap within the context window")
    if not 1 <= args.repeats <= 10:
        p.error("repeats must be within 1..10")
    if any(not values or len(set(values)) != len(values) or min(values) < 0 for values in (args.seeds, args.extended_seeds)):
        p.error("seeds must be nonempty lists of distinct nonnegative integers")
    return args


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    stage = args.stage
    if stage in ("B5", "B6"):
        print(json.dumps({"stage": stage, "status": "not_run", "reason": "budget",
                          "pending": qp.STAGES[stage]}))
        return 0 if args.dry_run else 4
    if stage == "B0":
        if args.dry_run:
            print(json.dumps({"stage": "B0", "starts": 1, "requests": 5,
                              "budgetMinutes": args.budget_min, "spentMinutes": round(Ledger(args.ledger).spent / 60, 1)}))
            return 0
        import quality_smoke
        return quality_smoke.main(args)
    config = live.load_config(args.candidate or args.baseline)
    live.bind(args.baseline)
    if stage == "B3-thinking" and not args.candidate_wrapper:
        args.candidate_wrapper = str(live.BASE_WRAPPER.with_name("serve_reason-low.py"))
    common = list(COLD_CONFIG if args.cold else [])
    defaults = {"B2": ["temperature=1.0"], "B3-sampling": ["top-p=0.95"],
                "B3-drafting": ["engine.spec=0"]}
    if stage == "B3-drafting":
        common.append(("engine", "reproducible", True))
    changes = args.set or defaults.get(stage, [])
    overrides = [live.parse_set(item, config) for item in changes]
    a = qp.Arm("A", "baseline", Path(args.baseline).stem, args.baseline, args.baseline_wrapper, common)
    b = qp.Arm("B", "candidate", ", ".join(changes) or Path(args.candidate or args.baseline).stem,
               args.candidate or args.baseline, args.candidate_wrapper or args.baseline_wrapper, overrides + common)
    suite = qp.identity_suite() if stage in qp.IDENTITY_STAGES else qp.load_suite(args.suite)
    strata = ("greedy", "seeded") if stage == "B1" else ("greedy",)
    blocks = qp.plan(stage, (a, b), suite, args.seeds, args.extended_seeds, args.tiers, args.max_tokens, strata)
    blocks = [block for block in blocks if block.requests]
    if not blocks:
        print("the chosen suite and tiers contain no planned requests")
        return 2
    if args.repeats > 1:
        for block in blocks:
            block.requests = [dict(r, variant=f"{r['variant'] or 'base'}/repeat-{n}")
                              for n in range(1, args.repeats + 1) for r in block.requests]
    ledger = Ledger(args.ledger)
    cal_path = WORK / "calibration.json"
    calibration = json.loads(cal_path.read_text(encoding="utf-8")) if cal_path.exists() else {}
    slug = stage.lower()
    path = Path(args.output) if args.output else WORK / f"quality-ab-{slug}-{datetime.datetime.now():%Y-%m-%d}.json"
    if args.dry_run:
        plan = {"stage": stage, "factors": b.factors(a), "arms": [{"id": x.id, "label": x.label, "wrapper": x.wrapper.name,
                                                                   "overrides": x.overrides} for x in (a, b)],
                "blocks": [{"name": bl.name, "requests": len(bl.requests), "estimateSeconds": qp.estimate(bl, calibration)}
                           for bl in blocks],
                "totalEstimateMinutes": round(sum(qp.estimate(bl, calibration) for bl in blocks) / 60, 1),
                "budgetMinutes": args.budget_min, "spentMinutes": round(ledger.spent / 60, 1),
                "seeds": args.seeds, "extendedSeeds": args.extended_seeds, "tiers": list(args.tiers),
                "maxTokens": blocks[0].requests[0]["maxTokens"], "repeats": args.repeats, "calibration": dict(qp.DEFAULT_CALIBRATION, **calibration)}
        print(json.dumps(plan, indent=1, ensure_ascii=False))
        return 0
    for arm in (a, b):
        declared = arm.describe()
        server = declared.get("server", {})
        if (len(declared["models"]) != 1 or Path(declared["models"][0]["model"]).resolve() != live.PACK.resolve()
                or server.get("host", "127.0.0.1") != "127.0.0.1"):
            print("requires the target pack and a single loopback server")
            return 2
    idle = live.preflight(args.port)
    if idle:
        print(f"stand is not idle, nothing started or stopped: {idle}")
        return 3
    if args.resume:
        saved = qs.load_run(path)
        if saved.get("protocolSha256") != protocol_digest(stage, args, suite, (a, b), blocks):
            print("refusing resume: the saved run does not have the same protocol; use a different output")
            return 2
        doc = _resume(saved, a, b, suite, blocks)
        run_dir = doc["_dir"]
    else:
        if path.exists():
            print(f"refusing to overwrite {path}; pass --resume or --output")
            return 2
        doc = new_doc(stage, args, suite, (a, b), blocks)
        run_dir = doc["_dir"]
        shutil.copy2(args.baseline, run_dir / "baseline-config.json")
    doc["_path"] = path
    raw = open(run_dir / "raw.jsonl", "a", encoding="utf-8")
    abort = None
    loads = list((doc.get("diagnostics", {}).get("loadS") or {}).values())
    try:
        for block in blocks:
            keys = {(block.arm.id, s["caseId"], s["variant"], s["seed"]) for s in block.requests}
            if keys <= doc["_done"]:
                print(f"[{block.name}] already complete, skipped", flush=True)
                continue
            need = qp.estimate(block, calibration)
            if ledger.spent + need + SHUTDOWN_RESERVE > args.budget_min * 60:
                doc["coverage"]["notRun"].append({"block": block.name, "reason": "budget",
                                                  "estimateSeconds": need, "spentSeconds": round(ledger.spent)})
                print(f"[{block.name}] not run: {need:.0f} s estimated, {args.budget_min * 60 - ledger.spent:.0f} s left of the budget", flush=True)
                continue
            try:
                run_block(block, doc, args, ledger, calibration, loads, raw)
            except BudgetEnded:
                doc["coverage"]["notRun"].append({"block": block.name, "reason": "budget"})
                continue
            calibration = calibrate_from(doc, calibration)
            cal_path.write_text(json.dumps(calibration), encoding="utf-8")
            save(doc)
    except Busy as e:
        print(f"stand is not idle, nothing started or stopped: {e}")
        return 3
    except live.ServerDied as e:
        abort = str(e)
        doc["coverage"]["notRun"].append({"block": block.name, "reason": "stand_error"})
        print(f"stand error: {e}; later blocks not started", flush=True)
    except KeyboardInterrupt:
        abort = "interrupted"
        print("\ninterrupted: the session's own server was stopped by the block's finally", flush=True)
    finally:
        raw.close()
        for arm in doc["_arms"]:
            public_arm = next(x for x in doc["arms"] if x["id"] == arm.id)
            declared = arm.describe()
            declared.setdefault("server", {}).update(host="127.0.0.1", port=args.port)
            public_arm["fixedConfigSha256"] = fixed_config_digest(declared)
            if hasattr(arm, "effective"):                 # a resumed arm that ran nothing new keeps what it had
                public_arm["effective"] = arm.effective
                seen = arm.snapshot or {}
                public_arm["snapshot"] = {k: seen.get(k) for k in ("health", "models", "template", "gpusAfterLoad")}
        doc["engine"] = _engine(doc)
        doc["pack"] = _pack(args)
        doc["template"] = _template(doc)
        errors = finish(doc, stage)
        save(doc)
    print(f"\ndocument: {path}")
    print(f"rows {len(doc['rows'])}/{doc['coverage']['planned']}; not run: {doc['coverage']['notRun'] or 'none'}; "
          f"verification {doc['verification']}; validation errors {len(errors)}")
    for line in errors[:12]:
        print("  invalid:", line)
    if stage in qp.IDENTITY_STAGES:
        print("identity:", json.dumps(doc["diagnostics"].get("identity")))
    else:
        for criterion in qc.CRITERIA:
            d = (doc.get("metrics") or {}).get("delta", {}).get(criterion)
            if d:
                print(f"  {criterion:<22} A {d['a']}  B {d['b']}  Δ {d['value']} {d['unit']}  n {d['cases']}  {d['verdict']}")
    if abort:
        return 4
    if args.publish:
        if (errors or stage not in qp.QUALITY_STAGES or doc["coverage"]["done"] != doc["coverage"]["planned"]
                or doc["scenario"]["cache"] != "cold" or any(r["outcome"] == "harness_error" for r in doc["rows"])):
            print("not exported: need a complete, verified cold quality run without harness errors")
            return 1
        return _publish(doc, path)
    return 0


def calibrate_from(doc, calibration):
    """The estimate's inputs from what the blocks of this run measured so far."""
    merged = dict(qp.DEFAULT_CALIBRATION)
    merged.update(calibration or {})
    merged.update(qp.calibrate(doc["rows"], list((doc.get("diagnostics", {}).get("loadS") or {}).values())))
    return merged


def _resume(saved, a, b, suite, blocks):
    saved["_dir"] = ROOT / saved["diagnostics"]["dir"]
    saved["_path"] = None
    saved["_arms"] = (a, b)
    saved["_cases"] = {c["caseId"]: c for c in suite["cases"]}
    saved["_done"] = {(r["arm"], r["caseId"], r["variant"], r["seed"]) for r in saved["rows"] if r["outcome"] != "harness_error"}
    saved["rows"] = [r for r in saved["rows"] if r["outcome"] != "harness_error"]
    saved["_probes"] = [live.WRAPPER_EFFORT.get(x.wrapper.name) for x in (a, b)]
    saved["coverage"]["notRun"] = []
    for arm in (a, b):                               # an arm with nothing left to run keeps the snapshot of its last start
        seen = sorted(saved["_dir"].glob(f"snapshot-{arm.id}.*.json"))
        if not seen:
            continue
        data = json.loads(seen[-1].read_text(encoding="utf-8"))
        if not isinstance(data.get("health"), dict):
            continue
        probe = data.get("fitProbe") or {}
        arm.effective = live.effective(arm.describe(), [data.get("health"), data.get("props"), data.get("status")], arm.wrapper.name,
                                       (data.get("templates") or {}).get(str(live.WRAPPER_EFFORT.get(arm.wrapper.name)), ""),
                                       "\n".join(data.get("console") or []), True if probe.get("status") == 200 else False if probe.get("status") == 400 else None)
        data["template"] = data.get("template") or _template_info(data.get("props"))
        arm.snapshot = data
    return saved


def _engine(doc):
    """The engine's version from its binary and what the running server reported of itself."""
    health = next((arm.get("snapshot", {}).get("health") or {} for arm in doc["arms"] if arm.get("snapshot")), {})
    return {"version": live.engine_version().lstrip("v"), "source": "bin/basalt.exe --version and /health",
            "binarySha256": sha256_file(live.ENGINE_BIN), "reported": health}


def _pack(args):
    out = {"file": live.PACK.name, "path": str(live.PACK), "bytes": live.PACK.stat().st_size}
    text = (WORK / "pack-sha256.txt").read_text(encoding="utf-8", errors="replace") if (WORK / "pack-sha256.txt").exists() else ""
    found = args.pack_sha256 or next((t for t in text.split() if len(t) == 64 and all(c in "0123456789abcdef" for c in t)), None)
    out["sha256"] = found
    return out


def _template(doc):
    """The chat template the server reported (/props), named by its digest, and the effort it rendered for each arm."""
    seen = [arm.get("snapshot", {}).get("template") or {} for arm in doc["arms"] if arm.get("snapshot")]
    digests = sorted({t["sha256"] for t in seen}) if seen and all(t.get("sha256") for t in seen) else []
    if len(digests) != 1:
        digests = []
    return {"name": "chat_template.jinja sha256:" + digests[0][:16] if digests else None,
            "source": "/props chat_template, hashed", "sha256": digests[0] if digests else None,
            "chars": seen[0].get("chars") if seen else None, "caps": seen[0].get("caps") if seen else None,
            "buildInfo": seen[0].get("buildInfo") if seen else None,
            "efforts": {arm["id"]: arm.get("effective", {}).get("template-effort", {}).get("value") for arm in doc["arms"]}}


def _publish(doc, path):
    RESULTS.mkdir(parents=True, exist_ok=True)
    target = RESULTS / Path(path).name
    shutil.copy2(path, target)
    index = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {"runs": []}
    index["runs"] = [r for r in index["runs"] if r["runId"] != doc["runId"]] + [
        {"runId": doc["runId"], "stage": doc["stage"], "file": target.name, "factors": doc["factors"],
         "coverage": doc["coverage"]}]
    INDEX.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"published {target.relative_to(ROOT)} and updated {INDEX.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
