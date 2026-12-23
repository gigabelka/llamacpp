#!/usr/bin/env python3
"""The long-context stratum of the context criterion: fixed needles in a fixed filler, generated from a seed.

  python -I basalt/bench/quality_cases/gen_long_context.py [--check]

Writes long-context-v1.json: one case per (length, position). A case stores no text, only the generator's parameters;
the runner materializes the prompt (`quality_long.render_case`) and sizes it with the server's own tokenizer, so the
prompt is exactly as long as the case asks after the chat template. What the model was shown is then a measured fact
(prompt tokens from the API, the needle's estimated position), not the presence of a string in a source prompt.
"""

import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "long-context-v1.json"
SEED = 20261213
LENGTHS = [8192, 32768, 120000]          # tokens after the template: the short-read, the cache-root and the prefill-chunk regimes
POSITIONS = ["start", "middle", "end"]   # where the asked-for fact sits in the prompt
PROJECTS = ["Halcyon", "Borealis", "Cascade", "Deltoid", "Ember", "Falcon", "Granite", "Harbor", "Ivory", "Juniper"]


def build():
    rng = random.Random(SEED)
    cases = []
    for n, target in enumerate(LENGTHS):
        for m, position in enumerate(POSITIONS):
            names = rng.sample(PROJECTS, 3)
            codes = [f"ORBIT-{rng.randint(1000, 9876)}" for _ in names]
            asked = POSITIONS.index(position)
            cases.append({
                "caseId": f"long-{n * 3 + m + 1:02d}", "criterion": "context_understanding", "also": [], "lang": "en",
                "tier": "long", "split": "pilot", "family": "needle", "stratum": position, "keySource": "computed",
                "longContext": {"targetTokens": target, "needle": position, "seed": SEED,
                                "needles": list(zip(names, codes))},
                "checker": {"type": "answer", "expected": [codes[asked]]},
            })
    suite = {"suiteId": "long-context-v1", "version": "1.0.0", "seed": SEED, "cases": cases, "holdout": [],
             "answerLine": {"en": '\n\nEnd your reply with a single line of the form "ANSWER: <value>".'},
             "note": "No text is stored: quality_long.render_case builds each prompt and sizes it with the server's tokenizer."}
    suite["sha256"] = hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()
    return suite


def serialize(suite):
    return json.dumps(suite, ensure_ascii=False, indent=1) + "\n"


def main():
    text = serialize(build())
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("FAIL: long-context-v1.json differs from what gen_long_context.py writes")
            return 1
        print("OK: long-context-v1.json is what gen_long_context.py writes")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.name}: {len(build()['cases'])} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
