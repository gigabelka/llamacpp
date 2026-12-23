#!/usr/bin/env python3
"""A/B the engine's --route-tail-skip on a Basalt 256K reason-low server.

One server at a time on port 8080, both cards. For every arm the script writes a temporary
copy of the configuration given by --config (default: the IQ4_XS one) with only
route-tail-skip changed, starts the wrapper given by --wrapper (default: serve_reason-low.py),
waits for /health, records speed
(decode tok/s, draft acceptance, the console done line) and accuracy (eight checked Python
expressions), stops the server, and keeps the engine log lines that report what the flag
dropped. expert-profile-save is removed from the temporary copy so a run never rewrites the
learned placement and both arms start from the same profile.

Usage (the Basalt venv is not needed: only the standard library is imported):

  python -I basalt/bench/route_tail_skip.py --rounds 3
  python -I basalt/bench/route_tail_skip.py --smoke
  python -I basalt/bench/route_tail_skip.py --needle-arms off,r8 --rounds 1
  python -I basalt/bench/route_tail_skip.py --config basalt/qwen38-flash-next-nvfp4-dq6k-256k-reason-low.json ^
      --arms off,r7 --rounds 3 --results basalt/bench/results/route-tail-skip-nvfp4-dq6k-256k.json
"""

import argparse
import json
import os
import re
import socket
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
INSTALL = Path(r"C:\Basalt\basalt-v0.11.0-windows-x64")
CUDA_BIN = Path(r"C:\Basalt\cuda13\bin")
VENV_PY = INSTALL / ".venv" / "Scripts" / "python.exe"
DEFAULT_CONFIG = ROOT / "basalt" / "qwen38-flash-next-iq4xs-256k-reason-low.json"
CONFIG = DEFAULT_CONFIG
WRAPPER = ROOT / "basalt" / "scripts" / "serve_reason-low.py"
BASE = "http://127.0.0.1:8080"
PORT = 8080
WORK = ROOT / "logs" / "basalt-bench-rt"
RESULTS = ROOT / "basalt" / "bench" / "results" / "route-tail-skip-iq4xs-256k.json"
MAX_CONTEXT = 262144

ARMS = [("off", None), ("r9", 9), ("r8", 8), ("r7", 7), ("r6", 6)]

PROMPTS = {
    "python-lru": (
        "Write a complete Python LRU cache class with eviction callbacks, a TTL based on "
        "monotonic time, typed methods, and an extensive unittest suite. Output code only."
    ),
    "typescript-csv": (
        "Write a complete TypeScript CSV parser that handles escaped quotes, embedded newlines, "
        "CRLF, streaming chunks, aggregate validation errors, and has comprehensive tests. "
        "Output code only."
    ),
    "rust-queue": (
        "Write a complete Rust implementation of an in-memory priority job queue with delayed "
        "retries, fairness, bounded capacity, cancelation, and extensive unit tests. Output code only."
    ),
}

CASES = {
    "a": ("list(range(9, 1, -3))", [9, 6, 3]),
    "b": ("[x // 3 for x in [-7, -1, 0, 7]]", [-3, -1, 0, 2]),
    "c": ("sorted(set([3, 1, 3, 2, 1]))", [1, 2, 3]),
    "d": ('"abcde"[-2:0:-1]', "dcb"),
    "e": ('list(zip([1, 2, 3], ["a", "b"]))', [[1, "a"], [2, "b"]]),
    "f": ('sorted(["zz", "a", "yy", "b"], key=len)', ["a", "b", "zz", "yy"]),
    "g": ("sum(i * i for i in range(5) if i % 2 == 0)", 20),
    "h": ('[x[1:] for x in ["abc", "d", "ef"]]', ["bc", "", "f"]),
}

QUALITY_PROMPT = (
    "Evaluate these Python 3 expressions. Return a single JSON object with keys a through h "
    "and their results. Encode tuples as JSON arrays. Return JSON only.\n"
    + "\n".join(f"{key}: {case[0]}" for key, case in CASES.items())
)

NEEDLE = "ORBITAL-7741"
NEEDLE_FACT = (
    "Important: the secret access code is ORBITAL-7741. Remember it for the question at the end."
)
NEEDLE_QUESTION = "What is the secret access code? Reply with the code only."
FILLER = (
    "The quick brown fox jumps over the lazy dog beside a quiet river while the morning train "
    "rolls past fields of wheat and the station clock keeps its slow and steady rhythm. "
)
NEEDLE_REPEATS = 6000


def api(path, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(BASE + path, data, {"Content-Type": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def port_open():
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1):
            return True
    except OSError:
        return False


def gpu_memory():
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True,
    )
    return [int(value) for value in out.split()]


def engine_log_sizes():
    sizes = {}
    base = ROOT / "logs" / "basalt"
    if base.is_dir():
        for path in base.glob("*/engine.log"):
            sizes[path] = path.stat().st_size
    return sizes


def engine_log_growth(before):
    grown = {}
    for path, size in engine_log_sizes().items():
        old = before.get(path, 0)
        if size > old:
            with path.open("r", encoding="utf-8", errors="replace") as stream:
                stream.seek(old)
                grown[str(path)] = stream.read()
    return grown


def interesting_lines(text):
    pattern = re.compile(
        r"route-tail-skip|TIER|dropped|elastic KV|expert cache .*slots|experts on SSD|"
        r"warning:|error|failed|out of memory",
        re.IGNORECASE,
    )
    return [line for line in text.splitlines() if pattern.search(line)]


def stop(process):
    if process.poll() is None:
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
        )
    try:
        process.wait(timeout=20)
    except subprocess.TimeoutExpired:
        pass
    for _ in range(30):
        if not port_open() and all(memory < 100 for memory in gpu_memory()):
            return
        time.sleep(1)
    raise RuntimeError("Port or GPU memory did not clear after stopping")


def write_config(arm, value):
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    entry = config["models"][0]
    engine = config.get("engine", {})
    engine.pop("expert-profile-save", None)
    engine.pop("route-tail-skip", None)
    entry.pop("expert-profile-save", None)
    entry.pop("route-tail-skip", None)
    if value is not None:
        entry["route-tail-skip"] = value
    path = WORK / f"{CONFIG.stem}-{arm}.json"
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return path


def wait_loaded(process, log):
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Server stopped during load, see {log}")
        try:
            health = api("/health", timeout=5)
        except (OSError, URLError):
            time.sleep(2)
            continue
        if health.get("service") == "basalt" and health.get("loaded"):
            if health.get("max_context") != MAX_CONTEXT:
                raise RuntimeError(f"Unexpected max_context: {health}")
            return health
        time.sleep(2)
    raise RuntimeError(f"Load timed out, see {log}")


def complete(model, prompt, max_tokens, seed=1, temperature=None, timeout=300):
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "stream": False,
        "seed": seed,
    }
    if temperature is not None:
        body["temperature"] = temperature
    started = time.perf_counter()
    response = api("/v1/chat/completions", body, timeout=timeout)
    elapsed = time.perf_counter() - started
    choice = response["choices"][0]
    message = choice["message"]
    timings = response.get("timings") or {}
    usage = response.get("usage") or {}
    return {
        "content": message.get("content", ""),
        "reasoning": message.get("reasoning_content", "") or "",
        "finish": choice.get("finish_reason"),
        "completion_tokens": usage.get("completion_tokens"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "cached_tokens": timings.get("cache_n"),
        "prompt_ms": timings.get("prompt_ms"),
        "decode_ms": timings.get("predicted_ms"),
        "decode_tps": timings.get("predicted_per_second"),
        "draft_n": timings.get("draft_n"),
        "draft_accepted": timings.get("draft_n_accepted"),
        "http_s": round(elapsed, 3),
        "timings": timings,
    }


def parse_quality(text):
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return {}
    try:
        values = json.loads(match.group(0))
    except (TypeError, ValueError):
        return {}
    return values if isinstance(values, dict) else {}


def coding_speed(rows):
    tokens = sum(row["completion_tokens"] or 0 for row in rows.values())
    decode_ms = sum(row["decode_ms"] or 0 for row in rows.values())
    return round(tokens * 1000 / decode_ms, 2) if decode_ms else None


def acceptance(rows):
    offered = sum(row["draft_n"] or 0 for row in rows.values())
    accepted = sum(row["draft_accepted"] or 0 for row in rows.values())
    return round(accepted / offered, 4) if offered else None


def needle_prompt():
    filler = FILLER * NEEDLE_REPEATS
    middle = len(filler) // 2
    return filler[:middle] + "\n" + NEEDLE_FACT + "\n" + filler[middle:] + "\n\n" + NEEDLE_QUESTION


def run_arm(arm, value, rounds, needle=False):
    config_path = write_config(arm, value)
    log_path = WORK / f"{arm}.console.log"
    before = engine_log_sizes()
    result = {}
    print(f"{arm}: starting ({'off' if value is None else value})", flush=True)
    started = time.monotonic()
    env = os.environ.copy()
    env["PATH"] = str(CUDA_BIN) + os.pathsep + env.get("PATH", "")
    with log_path.open("w", encoding="utf-8") as stream:
        process = subprocess.Popen(
            [
                str(VENV_PY), "-B", str(WRAPPER),
                "--engine-bin", r"bin\basalt.exe",
                "--config", str(config_path),
                "--totals-file", "none",
            ],
            cwd=INSTALL,
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            health = wait_loaded(process, log_path)
            status = api("/v1/status", timeout=30)
            model = health["model"]
            print(f"{arm}: loaded in {time.monotonic() - started:.0f}s", flush=True)
            complete(model, "Write Python code for a sieve of Eratosthenes with a test. Output code only.", 128)
            result.update({"health": health, "status": status})
            if needle:
                prompt = needle_prompt()
                found = complete(model, prompt, 512, seed=1, temperature=0, timeout=900)
                found["needle"] = NEEDLE
                found["hit"] = NEEDLE in (found["content"] or "") or NEEDLE in (found["reasoning"] or "")
                found["prefill_tps"] = (
                    round(found["prompt_tokens"] * 1000 / found["prompt_ms"], 2)
                    if found["prompt_ms"] else None
                )
                result["needle"] = found
                print(
                    f"{arm}: needle prompt={found['prompt_tokens']} hit={found['hit']} "
                    f"prefill={found['prefill_tps']} t/s decode={found['decode_tps']} t/s",
                    flush=True,
                )
            else:
                coding = {}
                for name, prompt in PROMPTS.items():
                    row = complete(model, prompt, 2048, seed=1, timeout=900)
                    coding[name] = row
                    print(
                        f"{arm} {name}: {row['completion_tokens']} tokens, {row['decode_tps']} tok/s, "
                        f"reasoning {len(row['reasoning'])} chars, finish={row['finish']}",
                        flush=True,
                    )
                quality = []
                for seed in (1, 2, 3):
                    prompt = QUALITY_PROMPT + f"\n\nAnswer variant {seed}. Return JSON only."
                    row = complete(model, prompt, 1024, seed=seed, temperature=0, timeout=600)
                    values = parse_quality(row["content"])
                    correct = [key for key, case in CASES.items() if values.get(key) == case[1]]
                    row["values"] = values
                    row["correct"] = correct
                    quality.append(row)
                    print(f"{arm} quality variant={seed}: {len(correct)}/{len(CASES)}", flush=True)
                result.update({
                    "coding": coding,
                    "coding_decode_tps": coding_speed(coding),
                    "acceptance": acceptance(coding),
                    "quality": quality,
                })
        finally:
            stop(process)
            print(f"{arm}: stopped", flush=True)
            result["engine_log"] = interesting_lines("".join(engine_log_growth(before).values()))
    return result


def load_results():
    if RESULTS.exists():
        return json.loads(RESULTS.read_text(encoding="utf-8"))
    return {"config": str(CONFIG), "arms": {}, "needle": {}}


def save_results(results):
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(results, indent=2, ensure_ascii=False)
    RESULTS.write_text(payload + "\n", encoding="utf-8")


def summarise(results):
    print("\narm      decode t/s   acceptance   quality   dropped")
    for arm, _ in ARMS:
        runs = results["arms"].get(arm, {}).get("runs") or []
        if not runs:
            continue
        rates = [run["coding_decode_tps"] for run in runs if run.get("coding_decode_tps")]
        accepted = [run["acceptance"] for run in runs if run.get("acceptance")]
        checks = [
            sum(len(row["correct"]) for row in run["quality"]) for run in runs
            if run.get("quality")
        ]
        dropped = []
        for run in runs:
            for line in run.get("engine_log", []):
                match = re.search(r"route-tail-skip \d+: .*?\(([\d.]+)%\)", line)
                if match:
                    dropped.append(match.group(1) + "%")
        print(
            f"{arm:<8} {statistics_median(rates)!s:>11} {statistics_median(accepted)!s:>12} "
            f"{statistics_median(checks)!s:>9} {','.join(dropped) or '-':>10}"
        )


def statistics_median(values):
    values = sorted(values)
    if not values:
        return "-"
    middle = len(values) // 2
    if len(values) % 2:
        return round(values[middle], 2)
    return round((values[middle - 1] + values[middle]) / 2, 2)


def main():
    global RESULTS, CONFIG, WRAPPER
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--arms", default=",".join(arm for arm, _ in ARMS))
    parser.add_argument("--needle-arms", default="")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--wrapper", default=str(WRAPPER))
    parser.add_argument("--results", default=str(RESULTS))
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    RESULTS = Path(args.results)
    CONFIG = Path(args.config).resolve()
    WRAPPER = Path(args.wrapper).resolve()
    if not CONFIG.is_file():
        raise SystemExit(f"No such config: {CONFIG}")
    if not WRAPPER.is_file():
        raise SystemExit(f"No such wrapper: {WRAPPER}")

    if args.smoke:
        args.rounds, args.arms = 1, "off"

    if port_open() or any(memory >= 100 for memory in gpu_memory()):
        raise SystemExit("Expected an idle port and GPUs before starting")

    WORK.mkdir(parents=True, exist_ok=True)
    chosen = [pair for pair in ARMS if pair[0] in args.arms.split(",")]
    results = load_results()
    results.setdefault("sessions", []).append(
        {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "rounds": args.rounds,
         "arms": [arm for arm, _ in chosen]}
    )
    try:
        if args.needle_arms:
            for arm, value in ARMS:
                if arm not in args.needle_arms.split(","):
                    continue
                results["needle"][arm] = run_arm(arm, value, 1, needle=True)
                save_results(results)
        else:
            for round_index in range(args.rounds):
                for arm, value in chosen:
                    print(f"\n=== round {round_index + 1}/{args.rounds} arm {arm} ===", flush=True)
                    record = run_arm(arm, value, args.rounds)
                    record["round"] = round_index
                    results["arms"].setdefault(arm, {"value": value, "runs": []})["runs"].append(record)
                    save_results(results)
    except KeyboardInterrupt:
        print("\ninterrupted", flush=True)
    finally:
        save_results(results)
        summarise(results)


if __name__ == "__main__":
    main()
