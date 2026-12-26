#!/usr/bin/env python3
"""The speed sweep: how fast each launcher configuration writes on the stand's own server, one arm at a time.

Standard library only; run with the system Python. Like quality_ab.py it starts one server at a time on port 8080 with
both cards, from a temporary copy of a launch configuration under logs/, and never touches a process it did not
start. A reply's text stays under logs/; the results file holds rates, counts and hashes.

  python -I basalt/bench/speed_sweep.py --dry-run --arms engine
  python -I basalt/bench/speed_sweep.py --arms engine --rounds 2 --identity
  python -I basalt/bench/speed_sweep.py --arms sampling --rounds 2 --results basalt/bench/results/speed-sweep-muse.json
  python -I basalt/bench/speed_sweep.py --arms "t0.7=temperature=0.7" --rounds 1

`--arms` names a group of the table below (engine, sampling) or writes one arm out (`name=key=value;key=value`, the
overrides as quality_ab.py's `--set` takes them). Every chosen arm runs once per round, in table order, and the
baseline runs once more at the end as `baseline-end`: a drift of the stand then shows as a difference between the two.
What a round measures on each arm:

  coding     three coding prompts (2048 output tokens) at the configuration's own samplers, with fixed seeds
  chat       a conversation, a prose and a JSON prompt (1024, 1024 and 512 tokens), the same seeds
  turn       a cold prompt of about 32K tokens with one fact in its middle, then a second turn of that conversation
  identity   with --identity, twelve prompts at temperature 0 (512 tokens): the tokens an arm gives are compared
             with the baseline's

The budget (`--budget-min`, 240 at most) is cumulative: a ledger under logs/ holds the seconds already spent, and a
round that does not fit is left as `not_run(budget)`.
"""

import argparse
import datetime
import hashlib
import json
import re
import statistics
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality_live as live  # noqa: E402
import quality_plan as qp  # noqa: E402
import route_tail_skip as rts  # noqa: E402  (its coding prompts)
from quality_ab import BudgetEnded, Busy, Ledger, SHUTDOWN_RESERVE, _rel, now, sha256_file  # noqa: E402

WORK = ROOT / "logs" / "speed-sweep"
DEFAULT_CONFIG = ROOT / "basalt" / "muse-glimmer-nvfp4-256k-reason-xhigh.json"
DEFAULT_WRAPPER = ROOT / "basalt" / "scripts" / "serve_reason-xhigh.py"
REQUEST_TIMEOUT = 900
CODING_TOKENS = 2048
IDENTITY_TOKENS = 512
CHAT_PROMPTS = {
    "conversation": "Explain how a B-tree differs from an LSM tree, with a worked example of each. About 600 words.",
    "prose": "Write an essay on the Odyssey.",
    "json": "Return a JSON array of the first forty prime numbers, each an integer. Return JSON only.",
}
CHAT_TOKENS = {"conversation": 1024, "prose": 1024, "json": 512}
TURN_LINE = "Record {n}: {qty} crates arrived on day {d} and were signed for by the night supervisor.\n"
TURN_LINES = 1092                  # about 32K tokens at 30 a line; the reply's prompt tokens say what was sent
TURN_NEEDLE = "Important: the access code of project ORBITAL is 7741. Remember it for the question that follows.\n"
TURN_ASK = "What is the access code of project ORBITAL? Reply with the code only."
TURN_CODE = "7741"
TURN_TOKENS = 512
DEFAULT_CALIBRATION = {"loadS": 15.0, "decodeTps": 95.0, "prefillTps": 3000.0}
RATES = ("decodeTps", "tokensPerWindow", "msPerWindow", "acceptance")

# group -> (arm name, overrides), as quality_ab.py's `--set` spells them. The engine arms keep the baseline's tokens
# or change only their numerics; the sampling arms change the sampling policy.
GROUPS = {
    "engine": [("baseline", []), ("kv-fp16", ["kv=fp16"]), ("share-1-1", ["model.gpu-share=1,1"]),
               ("gpu-1-0", ["gpu=1,0"]), ("pool-full", ["model.kv-pool=full"])],
    "sampling": [("baseline", []), ("t0.8", ["temperature=0.8"]), ("t0.6", ["temperature=0.6"]),
                 ("t0.6-p0.8", ["temperature=0.6", "top-p=0.8"]), ("p0.8", ["top-p=0.8"]), ("k20", ["top-k=20"]),
                 ("think-t0.8", ["server.thinking-temperature=0.8"]), ("think-t0.6", ["server.thinking-temperature=0.6"])],
}
INTERESTING = re.compile(r"basalt serve: prompt|VRAM free|KV pool|checkpoint pool|gpus: .*layers|drafter:|weights:|"
                         r"image encoder|dropped|warning|error|failed|out of memory|crash", re.IGNORECASE)


class RoundFailed(Exception):
    """A request of this round did not answer: the round ends with its error."""


class Arm(qp.Arm):
    """One configuration of the sweep: its overrides and the group it was taken from."""

    def __init__(self, name, overrides, config, wrapper, group="custom"):
        super().__init__(name, "candidate", name, config, wrapper, overrides)
        self.group = group

    def spelled(self):
        return [f"{where}.{key}={json.dumps(value) if not isinstance(value, str) else value}"
                for where, key, value in self.overrides]


def parse_arms(items, config, config_path, wrapper):
    """The arms `--arms` names: a group's table, or one arm written out as `name=key=value;key=value`."""
    arms = []
    for item in items:
        name, sep, rest = item.partition("=")
        if not sep:
            if name not in GROUPS:
                raise ValueError(f"unknown group {name!r}; the table has {', '.join(GROUPS)}")
            arms += [Arm(n, [live.parse_set(k, config) for k in keys], config_path, wrapper, name)
                     for n, keys in GROUPS[name]]
        else:
            if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", name):
                raise ValueError(f"an arm's name is letters, digits, dots and dashes: {name!r}")
            arms.append(Arm(name, [live.parse_set(k, config) for k in rest.split(";") if k], config_path, wrapper))
    return arms


# ----------------------------------------------------------------------------- one reply

def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest() if text else None


def _median(values):
    return round(statistics.median(values), 3) if values else None


def row_of(kind, name, seed, record, status, detail):
    """The tracked form of one reply: counts, rates and hashes, never the text."""
    record = record or {}
    usage, timings = record.get("usage") or {}, record.get("timings") or {}
    completion = usage.get("completion_tokens") or timings.get("predicted_n")
    wall_tps = None
    if completion and record.get("ttftMs") is not None and record.get("wallMs", 0) > record["ttftMs"] + 500:
        wall_tps = round((completion - 1) * 1000 / (record["wallMs"] - record["ttftMs"]), 2)
    tokens = record.get("tokens") or []
    return {
        "kind": kind, "name": name, "seed": seed, "httpStatus": status, "detail": detail, "finish": record.get("finish"),
        "promptTokens": usage.get("prompt_tokens") or timings.get("prompt_n"), "reusedTokens": timings.get("cache_n"),
        "completionTokens": completion,
        "reasoningChars": len(record.get("reasoning") or ""), "answerChars": len(record.get("content") or ""),
        "decodeTps": timings.get("predicted_per_second"), "wallDecodeTps": wall_tps,
        "promptTps": timings.get("prompt_per_second"), "promptMs": timings.get("prompt_ms"),
        "decodeMs": timings.get("predicted_ms"), "windows": timings.get("decode_windows"),
        "windowTokens": timings.get("decode_window_tokens"), "drafts": timings.get("draft_n"),
        "accepted": timings.get("draft_n_accepted"), "ttftMs": record.get("ttftMs"), "ttfaMs": record.get("ttfaMs"),
        "wallMs": record.get("wallMs"),
        "tokensHash": _hash("\x00".join(tokens)) if tokens else None,
        "textHash": _hash((record.get("reasoning") or "") + "\n" + (record.get("content") or "")),
        "timings": {k: v for k, v in timings.items() if isinstance(v, (int, float)) and not isinstance(v, bool)},
    }


def ask(client, model, messages, cap, seed, session, extra=None, logprobs=False):
    """One streaming chat completion. A transport fault comes back as its status and detail."""
    body = {"model": model, "messages": messages, "max_tokens": cap, "stream": True,
            "stream_options": {"include_usage": True}, "seed": seed, "session_id": session}
    if logprobs:
        body.update(logprobs=True, top_logprobs=1)
    body.update(extra or {})
    left = REQUEST_TIMEOUT if client.deadline is None else max(0.001, min(REQUEST_TIMEOUT, client.deadline - time.monotonic()))
    try:
        return client.chat(body, left), 200, None
    except live.HttpError as e:
        return None, e.status, str(e.body)[:200]
    except live.Stalled:
        return None, None, "deadline"
    except live.Unreachable as e:
        return None, None, str(e)


def totals(rows):
    """Token-weighted rates over the rows of one kind: what requests of that kind write at on this arm."""
    done = [r for r in rows if r["httpStatus"] == 200 and r.get("completionTokens") and r.get("decodeMs")]
    out = {"requests": len(rows), "answered": len(done)}
    if not done:
        return out
    tokens = sum(r["completionTokens"] for r in done)
    seconds = sum(r["decodeMs"] for r in done) / 1000
    windows = sum(r["windows"] or 0 for r in done)
    window_tokens = sum(r["windowTokens"] for r in done if r.get("windowTokens") is not None)
    drafts, accepted = sum(r["drafts"] or 0 for r in done), sum(r["accepted"] or 0 for r in done)
    rates = sorted(r["decodeTps"] for r in done if r.get("decodeTps"))
    finish = {}
    for r in done:
        finish[str(r["finish"])] = finish.get(str(r["finish"]), 0) + 1
    out.update(tokens=tokens, decodeTps=round(tokens / seconds, 2),
               medianRequestTps=rates[len(rates) // 2] if rates else None, finish=finish)
    if windows:
        out.update(tokensPerWindow=round((window_tokens or tokens) / windows, 3), msPerWindow=round(seconds * 1000 / windows, 2))
    if drafts:
        out["acceptance"] = round(accepted / drafts, 4)
    return out


def turn_prompt():
    lines = [TURN_LINE.format(n=i, qty=100 + (i * 37) % 900, d=1 + i % 28) for i in range(TURN_LINES)]
    lines[TURN_LINES // 2] = TURN_NEEDLE + lines[TURN_LINES // 2]
    return "".join(lines) + "\n\nIn one sentence, what is this document?"


def short_rate(row):
    """`4.46 tok/window, acc 0.34` for the progress line; a dash where the engine reported nothing."""
    per_window = round(row["windowTokens"] / row["windows"], 2) if row.get("windows") and row.get("windowTokens") else None
    acceptance = round(row["accepted"] / row["drafts"], 2) if row.get("drafts") else None
    return f"{per_window if per_window is not None else '-'} tok/window, acc {acceptance if acceptance is not None else '-'}"


# ----------------------------------------------------------------------------- one round: one server start

TURN_KEYS = ("promptTokens", "reusedTokens", "promptTps", "promptMs", "ttftMs", "ttfaMs", "wallMs", "finish",
             "completionTokens", "needleHit", "httpStatus")


def run_round(arm, rnd, doc, args, ledger, calibration):
    """One arm once: start its server, send the workload, stop it. A server that is refused or dies, or a request that
    does not answer, ends this round with its error; the sweep goes on to the next arm."""
    client = live.Client(f"http://127.0.0.1:{args.port}")
    idle = live.preflight(args.port)
    if idle:
        raise Busy(idle)
    workdir = doc["_dir"]
    pcie_before = live.pcie_replays()
    config_path = workdir / f"config-{arm.id}-r{rnd}.json"
    declared = arm.describe()
    declared.setdefault("server", {}).update(host="127.0.0.1", port=args.port)
    config = live.write_config(declared, [], config_path)
    session = live.Session(client, config_path, arm.wrapper, workdir, f"{arm.id}-r{rnd}.console.log")
    raw_path = workdir / f"raw-{arm.id}-r{rnd}.jsonl"
    round_ = {"round": rnd, "startedAt": now(), "overrides": arm.spelled(), "rows": [], "error": None}
    started = time.monotonic()
    deadline = started + args.budget_min * 60 - ledger.spent - SHUTDOWN_RESERVE
    client.deadline = deadline

    def left(limit):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise BudgetEnded
        return min(limit, remaining)
    spent = False
    print(f"[{arm.id} r{rnd}] starting {arm.wrapper.name} {round_['overrides'] or '(as the file)'}; estimate "
          f"{estimate(args, calibration):.0f} s (spent {ledger.spent / 60:.1f} min)", flush=True)
    try:
        session.launch()
        session.wait_loaded(left(300))
        model = session.model or config["models"][0].get("alias")
        props = client.get("/props", 30)
        said, _ = live.console_values(session.console())
        round_.update(loadS=session.load_s, console=said,
                      defaults=(props.get("default_generation_settings") or {}).get("params") if isinstance(props, dict) else None,
                      gpusAfterLoad=live.gpus())
        tag = f"sw-{doc['runId']}-{arm.id}-{rnd}"

        def send(kind, name, messages, cap, seed, session_id, extra=None, logprobs=False):
            record, status, detail = ask(client, model, messages, cap, seed, session_id, extra, logprobs)
            row = row_of(kind, name, seed, record, status, detail)
            round_["rows"].append(row)
            with raw_path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"round": rnd, "kind": kind, "name": name, "seed": seed,
                                         "content": (record or {}).get("content"), "reasoning": (record or {}).get("reasoning"),
                                         "finish": (record or {}).get("finish")}, ensure_ascii=False) + "\n")
            print(f"  {kind} {name} s{seed}: {row['completionTokens']} tok, {row['decodeTps']} t/s, {short_rate(row)}, "
                  f"{row['finish']}, {round((row['wallMs'] or 0) / 1000, 1)} s"
                  f"{'' if status == 200 else '; ERROR ' + str(status) + ' ' + str(detail)}", flush=True)
            if status != 200:
                raise RoundFailed(f"{kind} {name} seed {seed}: HTTP {status} {detail}")
            return row, record

        ask(client, model, [{"role": "user", "content": "Reply with the single word OK."}], 128, 1, f"{tag}-warm")
        for seed in args.seeds:
            for name, prompt in rts.PROMPTS.items():
                send("coding", name, [{"role": "user", "content": prompt}], CODING_TOKENS, seed, f"{tag}-coding-{name}-s{seed}")
        for seed in args.seeds:
            for name, prompt in CHAT_PROMPTS.items():
                send("chat", name, [{"role": "user", "content": prompt}], CHAT_TOKENS[name], seed, f"{tag}-chat-{name}-s{seed}")
        text = turn_prompt()
        _, cold = send("turn", "cold-32k", [{"role": "user", "content": text}], TURN_TOKENS, 1, f"{tag}-turn")
        row, warm = send("turn", "second-turn", [{"role": "user", "content": text},
                                                 {"role": "assistant", "content": cold.get("content") or ""},
                                                 {"role": "user", "content": TURN_ASK}], TURN_TOKENS, 1, f"{tag}-turn")
        row["needleHit"] = TURN_CODE in (warm.get("content") or "")
        if args.identity:
            for n, prompt in enumerate(qp.IDENTITY_PROMPTS):
                send("identity", f"id-{n + 1:02d}", [{"role": "user", "content": prompt}], IDENTITY_TOKENS, 1,
                     f"{tag}-identity-{n + 1}", {"temperature": 0}, logprobs=True)
    except BudgetEnded:
        round_["error"] = "budget"
    except RoundFailed as e:
        round_["error"] = str(e)
    except live.ServerDied as e:
        round_["error"] = str(e)
    except (live.HttpError, live.Unreachable, live.Stalled) as e:
        round_["error"] = f"{e.__class__.__name__}: {e}"
    finally:
        if session.process is not None:
            spent = session.stop()
            ledger.add(time.monotonic() - started, f"{arm.id}-r{rnd}")
            round_.update(seconds=round(time.monotonic() - started, 1), stoppedClean=spent)
            round_["engineLog"] = [l for l in session.engine_log().splitlines() if INTERESTING.search(l)][:200]
            round_["pcie"] = {"before": pcie_before, "after": live.pcie_replays()}
    finish_round(round_)
    print(f"[{arm.id} r{rnd}] stopped, port and cards {'free' if spent else 'STILL BUSY'}"
          f"{'' if not round_['error'] else '; error: ' + round_['error']}", flush=True)
    return round_


def finish_round(round_):
    """The rates of each kind from the round's rows, and the identity hashes by prompt."""
    rows = round_["rows"]
    round_["coding"] = totals([r for r in rows if r["kind"] == "coding"])
    round_["chat"] = totals([r for r in rows if r["kind"] == "chat"])
    round_["all"] = totals([r for r in rows if r["kind"] in ("coding", "chat")])
    round_["turn"] = {r["name"]: {k: r.get(k) for k in TURN_KEYS} for r in rows if r["kind"] == "turn"}
    round_["identity"] = {r["name"]: r["tokensHash"] for r in rows if r["kind"] == "identity"}
    round_["identityText"] = {r["name"]: r["textHash"] for r in rows if r["kind"] == "identity"}


# ----------------------------------------------------------------------------- summaries

def verdict(mine, theirs):
    """What the round ranges support: `faster` only when an arm's worst round beats the baseline's best round."""
    if not mine or not theirs:
        return None
    if min(mine) > max(theirs):
        return "faster"
    if max(mine) < min(theirs):
        return "slower"
    return "no_difference_detected"


def rate_summary(runs, baseline, kind):
    """Each rate of one kind: this arm's rounds, the baseline's rounds, the medians' difference."""
    out = {}
    for key in RATES:
        mine = [r[kind][key] for r in runs if r.get(kind) and r[kind].get(key) is not None]
        base = [r[kind][key] for r in baseline if r.get(kind) and r[kind].get(key) is not None]
        m, b = _median(mine), _median(base)
        out[key] = {"rounds": mine, "median": m, "baselineRounds": base, "baselineMedian": b,
                    "deltaPct": round(100 * (m - b) / b, 1) if m is not None and b else None}
    out["decodeTps"]["verdict"] = verdict(out["decodeTps"]["rounds"], out["decodeTps"]["baselineRounds"])
    return out


def identity_summary(runs, baseline):
    """How many of the greedy prompts gave the baseline's token stream (and its text)."""
    def by_prompt(group, key):
        out = {}
        for r in group:
            for name, digest in (r.get(key) or {}).items():
                out.setdefault(name, []).append(digest)
        return out
    base_tokens, base_text = by_prompt(baseline, "identity"), by_prompt(baseline, "identityText")
    mine_tokens, mine_text = by_prompt(runs, "identity"), by_prompt(runs, "identityText")
    if not base_tokens or not mine_tokens:
        return None
    stable = all(len(set(v)) == 1 for v in base_tokens.values())
    return {"prompts": len(base_tokens), "baselineAgreesWithItself": stable,
            "sameTokens": sum(1 for n, v in base_tokens.items() if mine_tokens.get(n) and set(mine_tokens[n]) <= set(v)),
            "sameText": sum(1 for n, v in base_text.items() if mine_text.get(n) and set(mine_text[n]) <= set(v))}


def summarise(runs, baseline):
    """One arm over its rounds, against the baseline's rounds (its own and `baseline-end`'s)."""
    out = {kind: rate_summary(runs, baseline, kind) for kind in ("all", "coding", "chat")}
    out["identity"] = identity_summary(runs, baseline)
    cold = [r["turn"]["cold-32k"]["promptTps"] for r in runs if r.get("turn", {}).get("cold-32k", {}).get("promptTps")]
    warm = [r["turn"]["second-turn"]["reusedTokens"] for r in runs if r.get("turn", {}).get("second-turn")]
    hits = [bool(r["turn"]["second-turn"].get("needleHit")) for r in runs if r.get("turn", {}).get("second-turn")]
    out["turn"] = {"coldPrefillTps": _median(cold), "coldPromptTokens": next((r["turn"]["cold-32k"]["promptTokens"] for r in runs
                    if r.get("turn", {}).get("cold-32k")), None), "warmReusedTokens": _median(warm),
                   "needleHits": f"{sum(hits)}/{len(hits)}" if hits else None}
    return out


def estimate(args, calibration):
    """Seconds one round should take: the load, the output tokens, the cold turn's read, the warm-up and the stops."""
    cal = dict(DEFAULT_CALIBRATION, **(calibration or {}))
    tokens = len(rts.PROMPTS) * CODING_TOKENS + sum(CHAT_TOKENS.values()) + 2 * TURN_TOKENS + 128
    if args.identity:
        tokens += len(qp.IDENTITY_PROMPTS) * IDENTITY_TOKENS
    return round(cal["loadS"] + tokens / cal["decodeTps"] + 33000 / cal["prefillTps"] + 15, 1)


def calibrate(doc, calibration):
    """What finished rounds measured: the median load time, decode rate and cold prefill rate."""
    rounds = [r for group in doc["_rounds"].values() for r in group]
    out = {}
    loads = [r["loadS"] for r in rounds if r.get("loadS")]
    rates = [r["all"]["decodeTps"] for r in rounds if r.get("all", {}).get("decodeTps")]
    prefill = [r["turn"]["cold-32k"]["promptTps"] for r in rounds if r.get("turn", {}).get("cold-32k", {}).get("promptTps")]
    if loads:
        out["loadS"] = _median(loads)
    if rates:
        out["decodeTps"] = _median(rates)
    if prefill:
        out["prefillTps"] = _median(prefill)
    merged = dict(DEFAULT_CALIBRATION)
    merged.update(calibration or {})
    merged.update(out)
    return merged


# ----------------------------------------------------------------------------- the document

def save(doc):
    """Write the document: the runner's private keys (those starting with `_`) left out."""
    tmp = doc["_path"].with_suffix(".tmp")
    tmp.write_text(json.dumps({k: v for k, v in doc.items() if not k.startswith("_")}, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    tmp.replace(doc["_path"])


def new_doc(args, arms):
    run_id = f"{Path(args.config).stem}-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    workdir = WORK / run_id
    workdir.mkdir(parents=True, exist_ok=True)
    return {
        "schemaVersion": 1, "kind": "speed-sweep", "runId": run_id, "createdAt": now(),
        "config": _rel(args.config), "wrapper": Path(args.wrapper).name, "wrapperSha256": sha256_file(args.wrapper),
        "engine": {"version": live.engine_version().lstrip("v"), "binarySha256": sha256_file(live.ENGINE_BIN)},
        "pack": {"file": live.PACK.name, "path": str(live.PACK), "bytes": live.PACK.stat().st_size, "sha256": args.pack_sha256},
        "stand": live.stand(),
        "workload": {
            "coding": {"prompts": list(rts.PROMPTS), "maxTokens": CODING_TOKENS},
            "chat": {"prompts": list(CHAT_PROMPTS), "maxTokens": CHAT_TOKENS},
            "turn": {"lines": TURN_LINES, "maxTokens": TURN_TOKENS, "needle": TURN_CODE},
            "identity": {"prompts": len(qp.IDENTITY_PROMPTS), "maxTokens": IDENTITY_TOKENS, "temperature": 0} if args.identity else None,
            "seeds": list(args.seeds), "rounds": args.rounds, "parallel": 1,
            "sampler": "the configuration's own defaults; a request sends its seed, the identity prompts a temperature of 0",
        },
        "budgetMinutes": args.budget_min, "arms": [], "coverage": {"planned": 0, "done": 0, "notRun": []},
        "diagnostics": {"dir": _rel(workdir)},
        "_dir": workdir, "_path": None, "_rounds": {},
    }


def finish(doc, arms):
    """Fill what only the finished sweep knows: every arm's rounds and its summary against the baseline."""
    rounds = doc["_rounds"]
    baseline = rounds.get("baseline", []) + rounds.get("baseline-end", [])
    doc["arms"] = []
    for arm in list(arms) + [SimpleNamespace(id="baseline-end", group="engine")]:
        mine = rounds.get(arm.id, [])
        if not mine:
            continue
        doc["arms"].append({"id": arm.id, "group": arm.group, "overrides": mine[0]["overrides"], "rounds": mine,
                            "summary": summarise(mine, rounds.get("baseline", []) if arm.id == "baseline-end" else baseline)})
    doc["completedAt"] = now()
    doc["coverage"]["done"] = sum(1 for group in rounds.values() for r in group if not r["error"])


def _show(value, width, digits=None):
    if value is None:
        return "-".rjust(width)
    return (f"{value:.{digits}f}" if digits is not None else str(value)).rjust(width)


def table(doc):
    """The sweep as one line an arm: the rates a reader compares first."""
    lines = [f"{'arm':<13} {'rounds':>6} {'all t/s':>8} {'vs base %':>9}  {'verdict':<22} {'tok/win':>7} {'accept':>6} "
             f"{'prefill':>8}  identity"]
    for arm in doc["arms"]:
        s, a = arm["summary"], arm["summary"]["all"]
        ident = s["identity"]
        who = "-"
        if ident:
            who = f"{ident['sameTokens']}/{ident['prompts']} tokens, {ident['sameText']} text"
            if not ident["baselineAgreesWithItself"]:
                who += " (the baseline differs between its rounds)"
        lines.append(f"{arm['id']:<13} {len(arm['rounds']):>6} {_show(a['decodeTps']['median'], 8, 2)} "
                     f"{_show(a['decodeTps']['deltaPct'], 9, 1)}  {a['decodeTps']['verdict'] or '-':<22} "
                     f"{_show(a['tokensPerWindow']['median'], 7, 2)} {_show(a['acceptance']['median'], 6, 2)} "
                     f"{_show(s['turn']['coldPrefillTps'], 8, 0)}  {who}")
    return "\n".join(lines)


# ----------------------------------------------------------------------------- main

def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--arms", action="append", default=[], metavar="GROUP|NAME=KEY=VALUE[;KEY=VALUE]",
                   help="a group of the table (engine, sampling) or one arm written out; repeatable")
    p.add_argument("--only", default="", help="comma-separated arm names to keep from the chosen groups")
    p.add_argument("--config", default=str(DEFAULT_CONFIG))
    p.add_argument("--wrapper", default=str(DEFAULT_WRAPPER))
    p.add_argument("--rounds", type=int, default=1, help="rounds over every chosen arm")
    p.add_argument("--identity", action="store_true", help="also send the twelve greedy prompts of the identity set")
    p.add_argument("--seeds", default="1", help="comma-separated sampling seeds; every prompt runs once per seed")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--budget-min", type=float, default=240.0)
    p.add_argument("--ledger", default=str(WORK / "budget.json"))
    p.add_argument("--results", default=None, help="where the document goes (default: logs/speed-sweep/<run>.json)")
    p.add_argument("--dry-run", action="store_true", help="print the plan and its time estimate; start nothing")
    p.add_argument("--pack-sha256", default=None)
    args = p.parse_args(argv)
    args.seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    if not 0 < args.budget_min <= 240 or not 1 <= args.port <= 65535 or not 1 <= args.rounds <= 20:
        p.error("budget must be within 0..240 min, port within 1..65535 and rounds within 1..20")
    if not args.seeds or len(set(args.seeds)) != len(args.seeds) or min(args.seeds) < 0:
        p.error("seeds must be distinct nonnegative integers")
    if not args.arms:
        p.error("name at least one group or arm with --arms")
    return args


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    live.bind(args.config)
    config = live.load_config(args.config)
    wrapper = Path(args.wrapper).resolve()
    arms = parse_arms(args.arms, config, args.config, wrapper)
    if args.only:
        arms = [a for a in arms if a.id in args.only.split(",")]
        if not arms:
            print("none of the chosen arms has one of those names")
            return 2
    tail = Arm("baseline-end", [], args.config, wrapper, "engine")
    ledger = Ledger(args.ledger)
    cal_path = WORK / "calibration.json"
    calibration = json.loads(cal_path.read_text(encoding="utf-8")) if cal_path.exists() else {}
    schedule = [(arm, rnd) for rnd in range(1, args.rounds + 1) for arm in arms] + [(tail, args.rounds)]
    if args.dry_run:
        plan = {"arms": [{"id": a.id, "group": a.group, "overrides": a.spelled()} for a in arms], "rounds": args.rounds,
                "identity": args.identity, "seeds": args.seeds, "baselineEnd": True, "starts": len(schedule),
                "estimateMinutes": round(len(schedule) * estimate(args, calibration) / 60, 1), "budgetMinutes": args.budget_min,
                "spentMinutes": round(ledger.spent / 60, 1), "calibration": dict(DEFAULT_CALIBRATION, **calibration)}
        print(json.dumps(plan, indent=1, ensure_ascii=False))
        return 0
    idle = live.preflight(args.port)
    if idle:
        print(f"stand is not idle, nothing started or stopped: {idle}")
        return 3
    doc = new_doc(args, arms)
    doc["_path"] = Path(args.results) if args.results else WORK / f"{doc['runId']}.json"
    if doc["_path"].exists():
        print(f"refusing to overwrite {doc['_path']}; pass --results with another name")
        return 2
    doc["_path"].parent.mkdir(parents=True, exist_ok=True)
    doc["coverage"]["planned"] = len(schedule)
    refused, abort = set(), None
    try:
        for arm, rnd in schedule:
            if arm.id in refused:
                doc["coverage"]["notRun"].append({"arm": arm.id, "round": rnd, "reason": "refused at an earlier round"})
                continue
            need = estimate(args, calibration)
            if ledger.spent + need + SHUTDOWN_RESERVE > args.budget_min * 60:
                doc["coverage"]["notRun"].append({"arm": arm.id, "round": rnd, "reason": "budget"})
                print(f"[{arm.id} r{rnd}] not run: {need:.0f} s estimated, "
                      f"{args.budget_min * 60 - ledger.spent:.0f} s left of the budget", flush=True)
                continue
            try:
                one = run_round(arm, rnd, doc, args, ledger, calibration)
            except Busy as e:
                print(f"stand is not idle, nothing started or stopped: {e}")
                abort = "stand busy"
                break
            doc["_rounds"].setdefault(arm.id, []).append(one)
            if one["error"] and "during load" in one["error"]:
                refused.add(arm.id)
                doc["coverage"]["notRun"].append({"arm": arm.id, "reason": "refused at start: " + one["error"][:160]})
            if one.get("stoppedClean") is False:
                abort = "the port or a card was still busy after a stop"
            calibration = calibrate(doc, calibration)
            cal_path.write_text(json.dumps(calibration), encoding="utf-8")
            finish(doc, arms)
            save(doc)
            if abort:
                break
    except KeyboardInterrupt:
        abort = "interrupted: the round's own server was stopped by its finally"
    finish(doc, arms)
    save(doc)
    print(f"\ndocument: {doc['_path']}\nrounds {doc['coverage']['done']}/{doc['coverage']['planned']}; not run: "
          f"{doc['coverage']['notRun'] or 'none'}")
    print(table(doc))
    return 4 if abort else 0


if __name__ == "__main__":
    raise SystemExit(main())
