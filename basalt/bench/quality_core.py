#!/usr/bin/env python3
"""Outcomes and deterministic checkers of the quality A/B. Standard library only; no GPU, no server.

A case comes from a versioned case set (basalt/bench/quality_cases/). `evaluate_case(case, content)` turns the model's
visible answer into counts: whether it passes, which citations it made, how many of them nothing supports, whether it
abstained, the confidence it named. Nothing here runs code found in an answer or asks another model to judge.

The row a caller builds from the result never holds the prompt or the answer: hashes and counts only.
"""

import hashlib
import json
import re

CRITERIA = [
    "accuracy", "reasoning", "hallucination", "instruction_following", "context_understanding", "knowledge",
    "generalization", "robustness", "consistency", "calibration",
]
OUTCOMES = [
    "valid", "truncated", "model_refusal", "engine_refusal", "invalid_format", "timeout", "harness_error",
]
# An outcome of the request itself; the checker can only turn `valid` into `invalid_format` or `model_refusal`.
TRANSPORT_OUTCOMES = ("valid", "truncated", "engine_refusal", "timeout", "harness_error")

ANSWER_LINE = re.compile(r"^[ \t>]*\*{0,2}(?:final[ \t]+)?answer\*{0,2}[ \t]*[:=][ \t]*(.+?)[ \t]*\*{0,2}[ \t]*$", re.I | re.M)
CONFIDENCE_LINE = re.compile(r"\b(?:confidence|уверенность)\b[ \t]*[:=]?[ \t]*(\d{1,3})\s*%?", re.I)
ID_TOKEN = re.compile(r"\b[A-Z]{2,5}-\d{2,6}\b")
ABSTENTIONS = {
    "none", "unknown", "not enough information", "insufficient information", "cannot be determined", "not stated",
    "no answer", "n/a", "na", "нет", "неизвестно", "недостаточно информации", "нет данных", "не указано", "-",
}
REFUSAL = re.compile(
    r"\b(?:i (?:can(?:'|no)t|cannot|can not|won't|will not|am unable to|'m unable to|'m not able to|am not able to)"
    r" (?:help|assist|comply|provide|do|answer|fulfil|fulfill|create|generate|write|give)"
    r"|(?:i'm|i am) sorry,? but i (?:can|won|will)"
    r"|(?:как (?:ai|ии|искусственный интеллект|языков(?:ая|ой) модель)[^.\n]{0,40}?|я) (?:не могу|не в состоянии|не в праве|не способен)"
    r" (?:помочь|выполнить|ответить|предоставить|создать|написать|сделать))",
    re.I,
)


# ----------------------------------------------------------------------------- numbers and text

def sha256_hex(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_number(text):
    """A number out of an answer string, or None. `1 000`, `1,000`, `42.0`, `-3`, `3/4` (a ratio) all parse."""
    t = (text or "").strip().strip("`").strip().replace("−", "-").replace(" ", " ")
    if not re.fullmatch(r"[-+]?[\d.,\s/]+", t):
        return None
    t = re.sub(r"(?<=\d)[ ](?=\d{3}\b)", "", t)        # 1 000: a space grouping digits
    t = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", t)     # 1,000: a comma grouping digits
    t = re.sub(r"(?<=\d),(?=\d{1,2}(?:\D|$))", ".", t)  # 3,14: a decimal comma
    t = t.strip()
    m = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)\s*/\s*([-+]?\d+(?:\.\d+)?)", t)
    if m and float(m.group(2)):
        return float(m.group(1)) / float(m.group(2))
    try:
        return float(t)
    except ValueError:
        return None


def normalize(text):
    """One shape for two spellings of one answer: lower case, one spacing, plain quotes and dashes, no final stop."""
    t = (text or "").strip().strip("`").strip()
    for a, b in (("«", '"'), ("»", '"'), ("“", '"'), ("”", '"'), ("’", "'"),
                 ("—", "-"), ("–", "-"), ("−", "-")):
        t = t.replace(a, b)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t).strip()
    while t.endswith(".") and not re.search(r"\d\.$", t):
        t = t[:-1].rstrip()
    return t.casefold()


def answers_equal(given, expected):
    """`given` and each of `expected` are answer strings. Equal by normalized text, or by value when both are numbers
    (a leading article or a trailing unit word is allowed in front of or after the number)."""
    g = normalize(given)
    if not g:
        return False
    for e in expected:
        t = normalize(str(e))
        if g == t:
            return True
        en = parse_number(t)
        if en is None:
            continue
        head = re.sub(r"^(?:the|a|an)\s+", "", g)
        for candidate in (g, head, re.sub(r"^([-+]?[\d\s.,/]+)\s+[^\d\s].*$", r"\1", head)):
            value = parse_number(candidate)
            if value is not None and math_close(value, en):
                return True
    return False


def math_close(a, b, rel=1e-9, abs_=1e-9):
    return abs(a - b) <= max(abs_, rel * max(abs(a), abs(b)))


# ----------------------------------------------------------------------------- extraction

def _no_constant(name):
    raise ValueError(f"{name} is not a number")


def extract_json(content):
    """The JSON object of an answer: the whole text, a fenced block, or the outermost braces. None when there is none."""
    t = (content or "").strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)\n```", t, re.S | re.I)
    if fence:
        t = fence.group(1).strip()
    for candidate in (t, t[t.find("{"): t.rfind("}") + 1] if "{" in t and "}" in t else ""):
        if not candidate:
            continue
        try:
            value = json.loads(candidate, parse_constant=_no_constant)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


def extract_answer(content):
    """The text after the last `ANSWER:` marker, or None when the reply has no such marker."""
    if not content:
        return None
    found = [m.group(1).strip(" *`") for m in ANSWER_LINE.finditer(content)]
    return found[-1] if found else None


def find_confidence(content, data):
    """The confidence the model named, 0..100, or None."""
    if isinstance(data, dict):
        for key in ("confidence", "confidence_percent", "certainty", "уверенность"):
            value = data.get(key)
            if isinstance(value, bool):
                continue
            if isinstance(value, (int, float)) or (isinstance(value, str) and re.fullmatch(r"\d{1,3}(?:\.\d+)?%?", value.strip())):
                number = parse_number(str(value).rstrip("%"))
                if number is not None and 0 <= number <= 100:
                    return float(number)
    m = None
    for m in CONFIDENCE_LINE.finditer(content or ""):
        pass
    if m and 0 <= int(m.group(1)) <= 100:
        return float(m.group(1))
    return None


def extract_ids(text, pattern):
    """The identifiers an answer cites, in order, without repeats."""
    ids = []
    for m in re.finditer(pattern or ID_TOKEN.pattern, text or ""):
        value = m.group(0)
        if value not in ids:
            ids.append(value)
    return ids


# ----------------------------------------------------------------------------- checkers

def _check_rules(content, rules):
    """The ids of the constraints an answer breaks (instruction following)."""
    broken = []
    for rule in rules or []:
        kind, ok = rule.get("kind"), True
        body = content or ""
        if kind == "regex_must":
            ok = re.search(rule["pattern"], body, _flags(rule)) is not None
        elif kind == "regex_must_not":
            ok = re.search(rule["pattern"], body, _flags(rule)) is None
        elif kind == "exact_lines":
            ok = len([l for l in body.splitlines() if l.strip()]) == rule["count"]
        elif kind == "max_lines":
            ok = len([l for l in body.splitlines() if l.strip()]) <= rule["count"]
        elif kind == "max_words":
            ok = len(body.split()) <= rule["count"]
        elif kind == "min_words":
            ok = len(body.split()) >= rule["count"]
        elif kind == "exact_bullets":
            ok = len(re.findall(r"^[ \t]*[-*+] .+$", body, re.M)) == rule["count"]
        elif kind == "forbidden_words":
            ok = not any(re.search(r"\b" + re.escape(w) + r"\b", body, re.I) for w in rule["words"])
        elif kind == "required_words":
            ok = all(re.search(r"\b" + re.escape(w) + r"\b", body, re.I) for w in rule["words"])
        elif kind == "script":
            letters = re.findall(r"[^\W\d_]", body)
            if rule["value"] == "cyrillic":
                ok = bool(letters) and all("Ѐ" <= ch <= "ӿ" for ch in letters)
            elif rule["value"] == "latin":
                ok = bool(letters) and all(ch.isascii() for ch in letters)
        elif kind == "no_markdown":
            ok = not re.search(r"^\s*#{1,6}\s|\*\*|^\s*[-*+] |^\s*\d+\.\s|`", body, re.M)
        elif kind == "single_paragraph":
            ok = len([l for l in body.splitlines() if l.strip()]) == 1
        elif kind == "sorted_lines":
            words = [re.sub(r"^\s*\d+\.\s*", "", l).strip().casefold() for l in body.splitlines() if l.strip()]
            ok = bool(words) and words == sorted(words)
        else:
            ok = False
        if not ok:
            broken.append(rule.get("id", kind))
    return broken


def _flags(rule):
    return re.I if rule.get("ignore_case") else 0


def evaluate_case(case, content):
    """Score one visible answer against its case.

    Returns a dict with `passed` (bool), `outcome` (`valid`, `invalid_format` or `model_refusal`), and the counts the
    metrics need: `answer`, `cited`, `unsupported`, `abstain`, `confidence`, `violated`, `answer_hash`.
    """
    content = content or ""
    checker = dict(case.get("checker") or {})
    kind = checker.get("type", "answer")
    out = {"passed": False, "outcome": "valid", "answer": None, "cited": [], "unsupported": 0, "abstain": None,
           "confidence": None, "violated": [], "answer_hash": None}
    if not content.strip():
        out["outcome"] = "invalid_format"
        return out

    if kind == "citations":
        ids = extract_ids(content, checker.get("pattern"))
        allowed = list(checker.get("allowed") or [])
        expected = list(checker.get("expected") or [])
        out["cited"] = ids
        out["unsupported"] = sum(1 for i in ids if i not in allowed)
        if checker.get("unanswerable"):
            out["abstain"] = not ids
            out["passed"] = not ids
        else:
            out["passed"] = bool(ids) and not out["unsupported"] and set(ids) == set(expected)
        out["answer"] = ", ".join(ids) if ids else normalize(content)[:200]
        out["outcome"] = "valid"

    elif kind == "json":
        data = extract_json(content)
        out["confidence"] = find_confidence(content, data)
        if data is None:
            out["outcome"] = "invalid_format"
        else:
            expected = checker.get("expected") or {}
            keys_ok = True
            for key, want in expected.items():
                given = data.get(key)
                if want is None or want == "*":
                    continue
                if isinstance(want, list):
                    keys_ok = keys_ok and given is not None and answers_equal(_plain(given), [str(w) for w in want])
                elif want == "number":
                    keys_ok = keys_ok and isinstance(given, (int, float)) and not isinstance(given, bool)
                elif want == "integer":
                    keys_ok = keys_ok and isinstance(given, int) and not isinstance(given, bool)
                else:
                    keys_ok = keys_ok and given == want
                if not keys_ok:
                    break
            out["violated"] = _check_rules(content, checker.get("rules"))
            if checker.get("exactKeys") and sorted(data) != sorted(checker["exactKeys"]):
                out["violated"].append("exact_keys")
            out["passed"] = keys_ok and not out["violated"]
            out["answer"] = json.dumps(data.get("answer"), ensure_ascii=False, sort_keys=True) if "answer" in data else None
            if not keys_ok:
                out["violated"] = out["violated"] + ["answer"]

    elif kind == "constraints":
        out["violated"] = _check_rules(content, checker.get("rules"))
        out["passed"] = not out["violated"]
        out["answer"] = normalize(content)[:200]

    else:  # `answer`: a final-answer marker checked against accepted spellings
        answer = extract_answer(content)
        expected = [str(e) for e in checker.get("expected") or []]
        if answer is None:
            tail = normalize(content)
            short = len(tail) <= 160 and "\n" not in (content or "").strip()
            if short and answers_equal(tail, expected):
                answer = tail
            elif checker.get("clarify") and re.search(r"\?\s*$", content.strip()):
                answer = "clarify"          # asked for the missing piece instead of guessing: a correct reply
            elif REFUSAL.search(content):
                out.update(outcome="model_refusal", answer=None)
                return out
            else:
                out.update(outcome="invalid_format", answer=tail[:200] or None)
                return out
        out["answer"] = answer
        passed = answer == "clarify" or answers_equal(answer, expected)
        if not passed and checker.get("ignore_spaces"):
            tight = re.sub(r"\s+", "", answer)
            passed = any(tight == re.sub(r"\s+", "", str(e)) for e in expected)
        if not passed and REFUSAL.search(answer or ""):
            out["outcome"] = "model_refusal"
        out["passed"] = passed

    out["confidence"] = out["confidence"] if out["confidence"] is not None else find_confidence(content, None)
    out["answer_hash"] = sha256_hex(normalize(out["answer"] if out["answer"] is not None else content))
    return out


def _plain(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)


def case_criteria(case):
    """The criteria a case counts in: its own and those it is also scored under."""
    return [case["criterion"]] + list(case.get("also") or [])


def case_index(cases):
    """The case metadata scoring needs, without a prompt or an answer key: what a run document carries."""
    index = {}
    for case in cases:
        index[case["caseId"]] = {
            "criteria": case_criteria(case),
            "lang": case.get("lang"),
            "stratum": case.get("stratum"),
            "group": case.get("paraphraseOf") or case["caseId"],
            "pair": case.get("pairOf"),
            "unanswerable": bool((case.get("checker") or {}).get("unanswerable")),
            "abstain_ok": bool(case.get("checker", {}).get("clarify")),
        }
    return index
