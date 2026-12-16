#!/usr/bin/env python3
"""Materializes a long-context case: three needles in a fixed filler, sized with the server's own tokenizer.

A string in a source prompt does not show that the engine saw it. So the prompt is built here, measured through
`/apply-template` and `/tokenize`, and the reply's row records what was really sent: the API's `prompt_tokens`, the
needle's token index when the boundary can be verified, and whether the request was refused. Standard library only.
"""

LINE = "Record {n}: {qty} crates arrived on day {d} and were signed for by the night supervisor.\n"
NEEDLE = "Important: the access code of project {name} is {code}. Remember it for the question at the end.\n"
TAIL = "\n\nWhat is the access code of project {name}? Reply with the code only."
FRACTION = {"start": 0.03, "middle": 0.5, "end": 0.97}
TOKENS_PER_LINE = 30            # a first guess; the sizing loop corrects it with the server's count


def _lines(count):
    return [LINE.format(n=i, qty=100 + (i * 37) % 900, d=1 + i % 28) for i in range(count)]


def assemble(count, spec):
    """The user message: `count` record lines with the three needles at the start, the middle and the end."""
    rows = _lines(count)
    slots = {"start": max(1, int(count * FRACTION["start"])), "middle": count // 2, "end": max(2, int(count * FRACTION["end"]))}
    for (name, code), where in zip(spec["needles"], ("start", "middle", "end")):
        rows[slots[where]] = NEEDLE.format(name=name, code=code) + rows[slots[where]]
    name = spec["needles"][["start", "middle", "end"].index(spec["needle"])][0]
    return "".join(rows) + TAIL.format(name=name)


def _render(client, model, text, effort):
    body = {"model": model, "messages": [{"role": "user", "content": text}], "reasoning_effort": effort}
    answer = client.call("POST", "/apply-template", body, 120)
    return answer.get("prompt", "") if isinstance(answer, dict) else ""


def _tokens(client, text):
    answer = client.call("POST", "/tokenize", {"content": text, "parse_special": True}, 240)
    tokens = answer.get("tokens") if isinstance(answer, dict) else None
    if not tokens:
        raise ValueError("tokenizer returned no token ids")
    return tokens


def _position(client, rendered, tokens, marker):
    """Zero-based index of the token covering the fact's first character, or None if not proved."""
    offset = rendered.find(marker)
    if offset < 1:
        return None
    prefix = _tokens(client, rendered[:offset])
    shared = next((i for i, (a, b) in enumerate(zip(prefix, tokens)) if a != b), min(len(prefix), len(tokens)))

    def decoded(n):
        answer = client.call("POST", "/detokenize", {"tokens": tokens[:n]}, 120)
        return answer.get("content") if isinstance(answer, dict) else None

    for pos in range(max(0, shared - 2), min(len(tokens), shared + 3)):
        before, through = decoded(pos), decoded(pos + 1)
        if (isinstance(before, str) and isinstance(through, str) and rendered.startswith(before)
                and rendered.startswith(through) and len(before) <= offset < len(through)):
            return pos
    return None


def render_case(client, model, case, effort="xhigh"):
    """(messages, facts): the sized prompt and what was measured while sizing it."""
    spec = case["longContext"]
    target = spec["targetTokens"]
    count = max(4, target // TOKENS_PER_LINE)
    tolerance = max(60, target // 200)
    for _ in range(12):
        text = assemble(count, spec)
        rendered = _render(client, model, text, effort)
        if not rendered:
            raise ValueError("the server returned an empty rendered prompt")
        tokens = _tokens(client, rendered)
        measured = len(tokens)
        if abs(measured - target) <= tolerance:
            break
        next_count = max(4, round(count * target / measured))
        if next_count == count:
            break
        count = next_count
    if abs(measured - target) > tolerance:
        raise ValueError(f"cannot size {case['caseId']}: {measured} tokens, expected {target} ±{tolerance}")
    name, code = spec["needles"][("start", "middle", "end").index(spec["needle"])]
    marker = NEEDLE.format(name=name, code=code)
    needle_position = _position(client, rendered, tokens, marker)
    facts = {"targetTokens": target, "sizedTokens": measured, "needleFraction": FRACTION[spec["needle"]],
             "needleTokenIndex": needle_position,
             "needleTokensEstimate": round(measured * FRACTION[spec["needle"]]), "lines": count}
    return [{"role": "user", "content": text}], facts
