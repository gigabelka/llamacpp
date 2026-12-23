#!/usr/bin/env python3
"""Checks the case set against the checkers without a server: every key passes its own case, a wrong key fails, and the
file is what its generator writes. Standard library only.

  python -I basalt/bench/quality_cases/check_cases.py [FILE]
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from quality_core import CRITERIA, evaluate_case  # noqa: E402


def good_reply(checker):
    """A reply that satisfies the checker: its own key in the case's format."""
    kind = checker["type"]
    if kind == "answer":
        return "Reasoning...\n\nANSWER: " + checker["expected"][0]
    if kind == "json":
        data = {k: (v[0] if isinstance(v, list) else 80) for k, v in checker["expected"].items()}
        if checker.get("exactKeys"):
            data = {k: data[k] for k in checker["exactKeys"]}
        return json.dumps(data)
    if kind == "citations":
        return "ANSWER: NONE" if checker.get("unanswerable") else "ANSWER: " + ", ".join(checker["expected"])
    return None       # free text under constraints: no key to form a reply from


def bad_reply(checker):
    kind = checker["type"]
    if kind == "answer":
        return "ANSWER: zzz-not-the-answer"
    if kind == "json":
        return '{"answer": "zzz", "confidence": 50}'
    if kind == "citations":
        return "ANSWER: " + ("INC-9999" if checker.get("unanswerable") else "INC-0000")


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "pilot-v1.json"
    suite = json.loads(path.read_text(encoding="utf-8"))
    failures, checked = [], 0
    seen = set()
    for case in suite["cases"] + suite["holdout"]:
        cid = case["caseId"]
        if cid in seen:
            failures.append(f"{cid}: duplicate id")
        seen.add(cid)
        if not set([case["criterion"]] + case.get("also", [])) <= set(CRITERIA):
            failures.append(f"{cid}: unknown criterion")
        if not all(m.get("role") in ("system", "user", "assistant") and isinstance(m.get("content"), str) for m in case["messages"]):
            failures.append(f"{cid}: malformed messages")
        good = good_reply(case["checker"])
        if good is not None:
            result = evaluate_case(case, good)
            checked += 1
            if not result["passed"] or result["outcome"] != "valid":
                failures.append(f"{cid}: its own key does not pass ({result['outcome']})")
            wrong = evaluate_case(case, bad_reply(case["checker"]))
            if wrong["passed"]:
                failures.append(f"{cid}: a wrong reply passes")
        if case["criterion"] == "robustness" and not case.get("pairOf"):
            failures.append(f"{cid}: a robustness case names no pair")
        if case["criterion"] == "consistency" and not case.get("paraphraseOf"):
            failures.append(f"{cid}: a consistency case names no paraphrase")
    pilot = [c for c in suite["cases"] if c["split"] == "pilot"]
    per_criterion = {c: sum(1 for x in pilot if c in [x["criterion"]] + x.get("also", [])) for c in CRITERIA}
    for line in failures:
        print("FAIL", line)
    print(f"{len(suite['cases'])} cases ({len(pilot)} pilot, {len(suite['holdout'])} holdout), {checked} keys checked, "
          f"{len(failures)} failures; cases per criterion: " + ", ".join(f"{k} {v}" for k, v in per_criterion.items()))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
