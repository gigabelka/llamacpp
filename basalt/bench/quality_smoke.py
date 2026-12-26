#!/usr/bin/env python3
"""Stage B0, the smoke run: the baseline as it is. Standard library only; called by quality_ab.py --stage B0.

It answers four questions and judges no quality: does the engine of this install load the pack under the temporary
configuration; what does the running server report of itself (the effective values, the template's effort levels);
does a short request stream back; and does admission behave at the window (a cap past the room is clamped by
`fit-max-tokens`, a prompt past the window is refused). The answers go under logs/quality-ab/<run>/b0.json.
"""

import datetime
import json
import time
from pathlib import Path

import quality_live as live
from quality_ab import REQUEST_TIMEOUT, SHUTDOWN_RESERVE, Ledger, WORK, now, sha256_file, snapshot

LINE = "Record {n}: {qty} crates arrived on day {d} and were signed for by the night supervisor.\n"
TAIL = "\n\nIgnore the records above. Reply with the single word OK."


def _render(client, model, text, effort="xhigh"):
    body = {"model": model, "messages": [{"role": "user", "content": text}], "reasoning_effort": effort}
    return client.call("POST", "/apply-template", body, 60).get("prompt", "")


def _tokens(client, text):
    answer = client.call("POST", "/tokenize", {"content": text, "parse_special": True}, 120)
    return len(answer.get("tokens", [])) if isinstance(answer, dict) else None


def _body(lines):
    return "".join(LINE.format(n=i, qty=100 + (i * 37) % 900, d=1 + i % 28) for i in range(lines)) + TAIL


def sized_prompt(client, model, target):
    """A user message whose rendered prompt (template included) has `target` tokens, by /apply-template and /tokenize:
    whole record lines to within one line, then one ` ok` a token."""
    def measure(text):
        return _tokens(client, _render(client, model, text))
    lines, count = max(1, target // 28), None
    for _ in range(8):
        count = measure(_body(lines))
        if count is None or abs(count - target) <= 60:
            break
        lines = max(1, round(lines * target / count))
    while count is not None and count > target and lines > 1:
        lines -= 1
        count = measure(_body(lines))
    text = _body(lines)
    for _ in range(4):
        if count is None or count >= target or target - count <= 2:
            break
        text = _body(lines).replace(TAIL, " ok" * (target - count) + TAIL)
        count = measure(text)
    return text, count


def _ask(client, model, messages, max_tokens, session_id, stream=False, timeout=REQUEST_TIMEOUT):
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "stream": stream, "seed": 1,
            "session_id": session_id}
    if stream:
        body["stream_options"] = {"include_usage": True}
    try:
        record = client.chat(body, timeout)
        usage, timings = record.get("usage") or {}, record.get("timings") or {}
        return {"status": 200, "finish": record.get("finish"), "promptTokens": usage.get("prompt_tokens") or timings.get("prompt_n"),
                "completionTokens": usage.get("completion_tokens") or timings.get("predicted_n"),
                "reusedTokens": timings.get("cache_n"), "contentChars": len(record.get("content") or ""),
                "reasoningChars": len(record.get("reasoning") or ""), "wallS": round(record.get("wallMs", 0) / 1000, 1),
                "ttftMs": record.get("ttftMs"), "ttfaMs": record.get("ttfaMs"),
                "timingsKeys": sorted(timings), "usage": usage, "timings": timings,
                "content": (record.get("content") or "")[:80], "hasTokens": bool(record.get("tokens")),
                "chunks": record.get("chunks")}
    except live.HttpError as e:
        return {"status": e.status, "error": str(e.body)[:300]}
    except live.Stalled:
        return {"status": None, "error": "deadline"}
    except live.Unreachable as e:
        return {"status": None, "error": f"unreachable: {e}"}


def main(args):
    live.bind(args.baseline)
    window = live.MAX_CONTEXT
    ledger = Ledger(args.ledger)
    if ledger.spent + 480 + SHUTDOWN_RESERVE > args.budget_min * 60:
        print("B0 not_run(budget)")
        return 4
    idle = live.preflight(args.port)
    if idle:
        print(f"stand is not idle, nothing started or stopped: {idle}")
        return 3
    run_id = f"b0-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    workdir = WORK / run_id
    workdir.mkdir(parents=True, exist_ok=True)
    config = live.write_config(live.load_config(args.baseline), [], workdir / "config-A.json")
    client = live.Client(f"http://127.0.0.1:{args.port}")
    started = time.monotonic()
    client.deadline = started + args.budget_min * 60 - ledger.spent - SHUTDOWN_RESERVE
    session = live.Session(client, workdir / "config-A.json", args.baseline_wrapper, workdir, "A.console.log")
    data = {}
    out = {"stage": "B0", "runId": run_id, "createdAt": now(), "stand": live.stand(), "engine": {}, "pack": {},
           "wrapper": Path(args.baseline_wrapper).name}
    try:
        session.launch()
        health = session.wait_loaded(client._time_left(300))
        print(f"loaded in {session.load_s} s", flush=True)
        data = {"health": health, "props": client.get("/props"), "status": client.get("/v1/status"),
                "models": client.get("/v1/models"), "gpusAfterLoad": live.gpus()}
        model = session.model or config["models"][0].get("alias")
        data["templates"] = {str(e): live.template_probe(client, model, e) for e in (None, "low", "medium", "xhigh")}
        out["effective"] = live.effective(config, [health, data["props"], data["status"]], Path(args.baseline_wrapper).name,
                                          data["templates"]["xhigh"], session.console(), None)
        out["smoke"] = _ask(client, model, [{"role": "user", "content": "Reply with the single word OK."}], 512, f"{run_id}-smoke", True)
        print("smoke:", {k: v for k, v in out["smoke"].items() if k not in ("timings", "usage")}, flush=True)
        out["admission"] = {"t1": dict(_ask(client, model, [{"role": "user", "content": "Reply with the single word OK."}],
                                          window, f"{run_id}-t1", timeout=900), expect="200: the cap is clamped to the room")}
        print("t1 (short prompt, cap of the whole window):", {k: out["admission"]["t1"].get(k) for k in ("status", "finish", "completionTokens", "wallS", "error")}, flush=True)
        text, count = sized_prompt(client, model, window - 80)
        out["sized"] = {"target": window - 80, "tokens": count, "chars": len(text)}
        print(f"sized prompt: {count} tokens (target {window - 80})", flush=True)
        near = [{"role": "user", "content": text}]
        out["admission"]["t2"] = _ask(client, model, near, 40, f"{run_id}-t2", timeout=900)
        print("t2 (prompt 80 short of the window, cap 40):", {k: out["admission"]["t2"].get(k) for k in ("status", "finish", "promptTokens", "reusedTokens", "wallS", "error")}, flush=True)
        out["admission"]["t3"] = _ask(client, model, near + [{"role": "assistant", "content": "OK"},
                                                             {"role": "user", "content": "Again: reply with the single word OK."}],
                                       window, f"{run_id}-t2", timeout=900)
        print("t3 (same conversation, cap past the room):", {k: out["admission"]["t3"].get(k) for k in ("status", "finish", "promptTokens", "reusedTokens", "wallS", "error")}, flush=True)
        over, count4 = sized_prompt(client, model, window + 40)
        out["sizedOver"] = {"target": window + 40, "tokens": count4}
        out["admission"]["t4"] = _ask(client, model, [{"role": "user", "content": over}], 8, f"{run_id}-t4", timeout=900)
        print(f"t4 (prompt {count4} tokens, past the window):", {k: out["admission"]["t4"].get(k) for k in ("status", "finish", "wallS", "error")}, flush=True)
    except live.ServerDied as e:
        out["died"] = str(e)
        print("server died:", e)
    finally:
        cleared = session.stop()
        seconds = time.monotonic() - started
        ledger.add(seconds, "B0")
        out["engineLog"] = live.interesting(session.engine_log())[:120]
        out["seconds"] = round(seconds, 1)
        out["stoppedClean"] = cleared
        out["gpusAfter"] = live.gpus()
    out["engine"] = {"version": live.engine_version().lstrip("v"), "binarySha256": sha256_file(live.ENGINE_BIN)}
    text = (WORK / "pack-sha256.txt").read_text(encoding="utf-8", errors="replace") if (WORK / "pack-sha256.txt").exists() else ""
    out["pack"] = {"file": live.PACK.name, "bytes": live.PACK.stat().st_size,
                   "sha256": args.pack_sha256 or next((t for t in text.split() if len(t) == 64 and all(c in "0123456789abcdef" for c in t)), None)}
    (workdir / "snapshot.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    (workdir / "b0.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\nb0: {workdir.relative_to(live.ROOT) / 'b0.json'}; {out['seconds']} s; stopped clean {out['stoppedClean']}")
    print("unverified:", [k for k, f in out["effective"].items() if not f["verified"]])
    return 0 if cleared and "died" not in out else 1
