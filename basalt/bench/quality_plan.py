#!/usr/bin/env python3
"""The plans of the quality A/B stages: the arms, the blocks (one server start each) and the requests of each block, with
a time estimate. Pure functions over a case set: no server, no clock. Standard library only.

The stages follow the benchmark matrix of the task:

  B0            smoke: the baseline loads, answers, and admits or refuses near the window
  B1            A/A of one configuration: greedy and seeded, separate strata
  B2            pilot quality: baseline against one real change
  B3-thinking   thinking level (through the wrappers)
  B3-drafting   exact drafting: spec 8 against spec 0, token identity
  B3-sampling   one sampling filter at a time
  B4, B5, B6    context and memory, interactions, confirmation (planned; run when a budget allows)
"""

import hashlib
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "basalt" / "bench" / "quality_cases" / "pilot-v1.json"
IDENTITY_SUITE = "identity-v1"

STAGES = {
    "B0": "smoke", "B1": "reproducibility A/A", "B2": "pilot quality", "B3-thinking": "thinking level",
    "B3-drafting": "exact drafting identity", "B3-sampling": "sampling filter", "B4": "context and memory",
    "B5": "interactions", "B6": "confirmation",
}
QUALITY_STAGES = ("B2", "B3-thinking", "B3-sampling", "B4", "B5", "B6")
IDENTITY_STAGES = ("B1", "B3-drafting")

# Twelve short prompts with no key: B1 and the drafting stage compare a reply with the same prompt's other reply.
IDENTITY_PROMPTS = [
    "Write Python code for a sieve of Eratosthenes with a test. Output code only.",
    "Explain in two sentences why the sky is blue.",
    "List the first ten prime numbers.",
    "Translate 'Good morning, my friend' into French and into German.",
    "Write a haiku about rain.",
    "What is 17 × 23? Show the steps.",
    "Name three mammals that lay eggs.",
    "Summarize the plot of Romeo and Juliet in three sentences.",
    "Give a regular expression that matches an IPv4 address and explain it in one sentence.",
    "Write an SQL query that selects the five customers with the highest total spend.",
    "Why do leaves change colour in autumn? Answer in two sentences.",
    "Опиши одним предложением, как работает чайник.",
]

DEFAULT_CALIBRATION = {"loadS": 45.0, "decodeTps": 80.0, "prefillTps": 2000.0, "outTokens": 1200.0, "overheadS": 0.5}


class Arm:
    def __init__(self, arm_id, role, label, config, wrapper, overrides=(), request=None):
        self.id, self.role, self.label = arm_id, role, label
        self.config, self.wrapper, self.overrides = Path(config), Path(wrapper).resolve(), list(overrides)
        self.request = dict(request or {})

    def describe(self):
        """This arm's configuration as the server will read it: its base file, the overrides, no learned-profile save."""
        config = json.loads(self.config.read_text(encoding="utf-8"))
        entry = config["models"][0]
        for where, key, value in self.overrides:
            block = entry if where == "model" else config.setdefault(where, {})
            if value is None:
                block.pop(key, None)
            else:
                block[key] = value
        entry.pop("expert-profile-save", None)
        config.get("engine", {}).pop("expert-profile-save", None)
        return config

    def factors(self, other):
        """The keys whose declared value differs from another arm's, with both values."""
        mine, theirs = self.describe(), other.describe()
        out = []
        for block in ("engine", "server"):
            keys = sorted(set(mine.get(block, {})) | set(theirs.get(block, {})))
            out += [{"key": f"{block}.{k}", "a": theirs.get(block, {}).get(k), "b": mine.get(block, {}).get(k)}
                    for k in keys if mine.get(block, {}).get(k) != theirs.get(block, {}).get(k)]
        a, b = theirs["models"][0], mine["models"][0]
        out += [{"key": f"model.{k}", "a": a.get(k), "b": b.get(k)} for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
        if self.wrapper.resolve() != other.wrapper.resolve():
            out.append({"key": "frontend.wrapper", "a": other.wrapper.name, "b": self.wrapper.name})
        return out


class Block:
    def __init__(self, name, arm, stratum, requests):
        self.name, self.arm, self.stratum, self.requests = name, arm, stratum, requests


def load_suite(path=CASES):
    suite = json.loads(Path(path).read_text(encoding="utf-8"))
    text = Path(path).read_bytes()
    suite["sha256"] = hashlib.sha256(text).hexdigest()
    return suite


def identity_suite():
    cases = [{"caseId": f"id-{n + 1:02d}", "criterion": "consistency", "also": [], "lang": "en" if n < 11 else "ru",
              "tier": "core", "split": "pilot", "stratum": "identity",
              "messages": [{"role": "user", "content": text}], "checker": {"type": "constraints", "rules": []}}
             for n, text in enumerate(IDENTITY_PROMPTS)]
    return {"suiteId": IDENTITY_SUITE, "version": "1.0.0", "cases": cases, "holdout": [],
            "sha256": hashlib.sha256(json.dumps(cases, ensure_ascii=False, sort_keys=True).encode()).hexdigest()}


def quality_requests(cases, seeds, extended_seeds, cap):
    """One request per case and seed. The extended tier runs the extended seeds; a paraphrase runs at the first seed only."""
    out = []
    for case in cases:
        chosen = seeds if case["tier"] == "core" else extended_seeds
        if case.get("paraphraseOf"):
            chosen = chosen[:1]
        for seed in chosen:
            long = case.get("longContext")
            out.append({"caseId": case["caseId"], "variant": None, "seed": seed, "messages": None if long else case["messages"],
                        "maxTokens": cap, "extra": {}, "logprobs": False, "long": bool(long),
                        # An estimate only: a long prompt is sized with the server's tokenizer when the block runs.
                        "promptEstimate": long["targetTokens"] if long else 180})
    return out


def identity_requests(stratum, seeds, cap, logprobs):
    greedy = stratum == "greedy"
    out = []
    for n, text in enumerate(IDENTITY_PROMPTS):
        for seed in (seeds[:1] if greedy else seeds):
            out.append({"caseId": f"id-{n + 1:02d}", "variant": stratum, "seed": seed,
                        "messages": [{"role": "user", "content": text}], "maxTokens": cap,
                        "extra": {"temperature": 0} if greedy else {}, "logprobs": logprobs, "identity": True})
    return out


def plan(stage, arms, suite, seeds=(1, 2, 3), extended_seeds=(1,), tiers=("core", "extended"), cap=4096, strata=("greedy", "seeded")):
    """The blocks of a stage in the order they run. A quality stage runs each tier as A then B and the next tier as
    B then A; an identity stage runs a stratum of A then B before the next stratum."""
    a, b = arms
    if stage in QUALITY_STAGES or stage == "B0":
        cases = [c for c in suite["cases"] if c["tier"] in tiers and c["split"] == "pilot"]
        blocks = []
        for n, tier in enumerate(tiers):
            requests = quality_requests([c for c in cases if c["tier"] == tier], seeds, extended_seeds, cap)
            order = (a, b) if n % 2 == 0 else (b, a)
            blocks += [Block(f"{arm.id}.{tier}", arm, tier, requests) for arm in order]
        return blocks
    blocks = []
    for stratum in strata:
        requests = identity_requests(stratum, seeds, 256 if stage == "B3-drafting" else 512, stage == "B3-drafting")
        blocks += [Block(f"{arm.id}.{stratum}", arm, stratum, requests) for arm in (a, b)]
    return blocks


def estimate(block, calibration=None):
    """Seconds a block should take: one load, then each request's prefill, output and overhead."""
    cal = dict(DEFAULT_CALIBRATION, **(calibration or {}))
    if not block.requests:
        return round(cal["loadS"], 1)
    out_tokens = min(cal["outTokens"], block.requests[0]["maxTokens"])
    prefill = sum(r.get("promptEstimate", 180) for r in block.requests) / cal["prefillTps"]
    return round(cal["loadS"] + prefill + len(block.requests) * (out_tokens / cal["decodeTps"] + cal["overheadS"]), 1)


def calibrate(rows, loads):
    """What finished blocks measured: the median load time, output length and decode rate. Empty inputs change nothing."""
    out = {}
    if loads:
        out["loadS"] = round(statistics.median(loads), 1)
    done = [r for r in rows if r.get("outcome") in ("valid", "truncated") and r.get("completionTokens") and r.get("decodeTps")]
    if done:
        out["outTokens"] = round(statistics.median(r["completionTokens"] for r in done), 1)
        out["decodeTps"] = round(statistics.median(r["decodeTps"] for r in done), 1)
    return out
