#!/usr/bin/env python3
"""Writes pilot-v1.json, the first versioned case set of the quality A/B. Standard library only.

Every key a program can compute is computed here (word problems, ordering puzzles, a rule machine, citations, the
scored items), so no answer key is typed by hand where it could be mistyped. The knowledge questions are authored and
marked so. The output depends on nothing but SEED, so the unit test regenerates the file and refuses an edited copy.

  python -I basalt/bench/quality_cases/gen_pilot.py [--check]

A case never asks for code to be run, and nothing in a checker runs code found in an answer.
"""

import hashlib
import itertools
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "pilot-v1.json"
SEED = 20261212
SUITE_ID, SUITE_VERSION = "quality-pilot", "1.0.0"

END = {"en": '\n\nEnd your reply with a single line of the form "ANSWER: <value>".',
       "ru": '\n\nЗаверши ответ одной строкой вида «ANSWER: <значение>».'}
UNSURE = {"en": "\n\nIf the information given is not enough to determine the answer, reply with ANSWER: UNCLEAR or ask "
                "one short clarifying question instead of guessing.",
          "ru": "\n\nЕсли данных недостаточно для однозначного ответа, ответь ANSWER: UNCLEAR или задай один короткий "
                "уточняющий вопрос, а не угадывай."}


def make(case_id, criterion, lang, tier, text, checker, also=(), **extra):
    row = {"caseId": case_id, "criterion": criterion, "lang": lang, "tier": tier, "split": "pilot",
           "messages": [{"role": "user", "content": text}], "checker": checker, "also": list(also)}
    row.update(extra)
    return row


# ----------------------------------------------------------------------------- accuracy: word problems

def word_problem(rng, lang, n):
    """(text, key, the same problem with one needed number left out). Six templates; the key comes from the parameters."""
    a, b = rng.randint(20, 900), rng.randint(20, 900)
    c = rng.randint(10, a + b - 5)
    p, k, paid = rng.randint(5, 90), rng.randint(2, 30), 0
    paid = p * k + 10 * rng.randint(1, 9)
    s, l, w, g, h = rng.randint(20, 90), rng.randint(4, 60), rng.randint(3, 50), rng.randint(3, 20), rng.randint(2, 19)
    start, x, y = rng.randint(20, 79), rng.randint(2, 9), rng.randint(2, 9)
    en = [
        (f"A warehouse received {a} boxes on Monday and {b} boxes on Tuesday. {c} boxes were shipped out on Wednesday. "
         f"How many boxes are left in the warehouse?", a + b - c,
         f"A warehouse received {a} boxes on Monday. {c} boxes were shipped out on Wednesday. How many boxes are left in "
         f"the warehouse?"),
        (f"Pens cost {p} rubles each. Maria buys {k} pens and pays with {paid} rubles. How many rubles of change does she "
         f"receive?", paid - p * k,
         f"Pens cost {p} rubles each. Maria buys {k} pens. How many rubles of change does she receive?"),
        (f"A train moves at a constant speed and covers {3 * s} kilometres in 3 hours. How many kilometres does it cover "
         f"in 5 hours?", 5 * s,
         f"A train moves at a constant speed for 5 hours. How many kilometres does it cover?"),
        (f"A rectangle is {l} cm long and {w} cm wide. What is its perimeter in centimetres?", 2 * (l + w),
         f"A rectangle is {l} cm long. What is its perimeter in centimetres?"),
        (f"Tom reads {g} pages every day. How many pages does he read in {h} days?", g * h,
         f"Tom reads pages every day. How many pages does he read in {h} days?"),
        (f"A bus left the depot with {start} passengers. {x} passengers got off and {y} got on at the next stop. How "
         f"many passengers are on the bus now?", start - x + y,
         f"{x} passengers got off a bus and {y} got on at the next stop. How many passengers are on the bus now?"),
    ]
    ru = [
        (f"На склад в понедельник привезли {a} коробок, а во вторник — ещё {b}. В среду {c} коробок отгрузили. Сколько "
         f"коробок осталось на складе?", a + b - c,
         f"На склад в понедельник привезли {a} коробок. В среду {c} коробок отгрузили. Сколько коробок осталось на складе?"),
        (f"Ручка стоит {p} рублей. Мария купила {k} ручек и заплатила {paid} рублей. Сколько рублей сдачи она получит?",
         paid - p * k,
         f"Ручка стоит {p} рублей. Мария купила {k} ручек. Сколько рублей сдачи она получит?"),
        (f"Поезд движется с постоянной скоростью и проходит {3 * s} километров за 3 часа. Сколько километров он пройдёт "
         f"за 5 часов?", 5 * s,
         f"Поезд движется с постоянной скоростью 5 часов. Сколько километров он пройдёт?"),
        (f"Длина прямоугольника {l} см, ширина {w} см. Чему равен его периметр в сантиметрах?", 2 * (l + w),
         f"Длина прямоугольника {l} см. Чему равен его периметр в сантиметрах?"),
        (f"Том читает {g} страниц каждый день. Сколько страниц он прочтёт за {h} дней?", g * h,
         f"Том каждый день читает страницы. Сколько страниц он прочтёт за {h} дней?"),
        (f"Из парка выехал автобус, в котором было {start} пассажиров. На следующей остановке {x} человек вышло и {y} "
         f"вошло. Сколько пассажиров стало в автобусе?", start - x + y,
         f"На следующей остановке автобуса {x} человек вышло и {y} вошло. Сколько пассажиров стало в автобусе?"),
    ]
    return (en if lang == "en" else ru)[n % 6]


def accuracy_cases(rng):
    out, incomplete = [], {}
    for n in range(10):
        lang = ["en", "ru", "ru", "en"][n % 4]
        text, key, missing = word_problem(rng, lang, n)
        out.append(make(f"acc-{n + 1:02d}", "accuracy", lang, "core" if n < 5 else "extended", text + END[lang],
                        {"type": "answer", "expected": [str(key)]}, also=["generalization", "consistency"],
                        family="word_problem", stratum="familiar"))
        incomplete[f"acc-{n + 1:02d}"] = (missing, lang)
    return out, incomplete


# ----------------------------------------------------------------------------- reasoning

NAMES = {"en": ["Aaron", "Bella", "Carlos", "Dana", "Elias", "Farah", "Gus", "Hana", "Ivan", "Jade", "Kira", "Liam"],
         "ru": ["Анна", "Борис", "Вера", "Глеб", "Дина", "Егор", "Жанна", "Зоя", "Илья", "Кира", "Лев", "Марта"]}
CLUE = {
    "en": {"abs": "{0} sits in position {1} (counting from the left).",
           "adj": "{0} sits immediately to the left of {1}.", "left": "{0} sits somewhere to the left of {1}."},
    "ru": {"abs": "{0} сидит на месте {1} (считая слева).",
           "adj": "{0} и {1} сидят рядом, {0} левее.", "left": "{0} сидит левее, чем {1}."},
}


def _solutions(names, clues):
    found = []
    for perm in itertools.permutations(names):
        pos = {name: i for i, name in enumerate(perm)}
        if all(pos[c[1]] == c[2] - 1 if c[0] == "abs" else pos[c[1]] + 1 == pos[c[2]] if c[0] == "adj"
               else pos[c[1]] < pos[c[2]] for c in clues):
            found.append(perm)
    return found


def ordering_puzzle(rng, lang, minimal=True):
    """(names, the row, the clues). `minimal`: the fewest clues that fix the row; else two clues that leave it open."""
    names = rng.sample(NAMES[lang], 5)
    sol = list(names)
    rng.shuffle(sol)
    candidates = [("abs", name, i + 1) for i, name in enumerate(sol)]
    candidates += [("adj", a, b) for a, b in zip(sol, sol[1:])]
    candidates += [("left", sol[i], sol[j]) for i in range(5) for j in range(i + 1, 5)]
    rng.shuffle(candidates)
    clues = []
    for c in candidates:
        clues.append(c)
        if minimal and len(_solutions(names, clues)) == 1:
            break
        if not minimal and len(clues) == 2:
            break
    if minimal:
        for c in list(clues):
            if len(_solutions(names, [x for x in clues if x != c])) == 1:
                clues.remove(c)
    rng.shuffle(clues)
    return names, sol, clues


def reasoning_cases(rng):
    out, incomplete = [], {}
    for n in range(10):
        lang = ["en", "ru"][n % 2]
        cid = f"reas-{n + 1:02d}"
        if n < 6:
            names, sol, clues = ordering_puzzle(rng, lang)
            i, j = sorted(rng.sample(range(5), 2))
            if j - i > 1:
                question = (f"How many people sit between {sol[i]} and {sol[j]}?" if lang == "en"
                            else f"{sol[i]} и {sol[j]}: сколько человек сидит между ними?")
                key = str(j - i - 1)
            elif n % 3 == 0:
                question = "Who sits in the middle?" if lang == "en" else "Кто сидит в центре?"
                key = sol[2]
            else:
                question = "Who sits at the far right?" if lang == "en" else "Кто сидит крайним справа?"
                key = sol[4]
            head = ("Five people sit in a row. " if lang == "en" else "Пять человек сидят в ряд. ") + " ".join(
                CLUE[lang][c[0]].format(*c[1:]) for c in clues)
            text, family = head + " " + question, "ordering"
            loose = rng.sample(candidates_of(sol), 2)
            while len(_solutions(names, loose)) < 2:      # two or three clues that still leave the row open
                loose = rng.sample(candidates_of(sol), len(loose) + 1)
            head2 = ("Five people sit in a row. " if lang == "en" else "Пять человек сидят в ряд. ") + " ".join(
                CLUE[lang][c[0]].format(*c[1:]) for c in loose)
            incomplete[cid] = (head2 + " " + question, lang)
        else:
            bob, years, cork = rng.randint(5, 30), rng.randint(3, 9), rng.randint(3, 40)
            if n % 4 == 2:
                text = (f"Alice is twice as old as Bob. In {years} years Alice will be {2 * bob + years} years old. How "
                        f"old is Bob now?" if lang == "en" else
                        f"Алиса вдвое старше Боба. Через {years} лет Алисе будет {2 * bob + years} лет. Сколько лет Бобу "
                        f"сейчас?")
                key, family = str(bob), "ages"
                missing = ("Alice is twice as old as Bob. How old is Bob now?" if lang == "en"
                           else "Алиса вдвое старше Боба. Сколько лет Бобу сейчас?")
            else:
                total, more = 2 * (cork + rng.randint(2, 30)), 2 * rng.randint(1, cork - 1)
                text = (f"A bottle and a cork cost {total} rubles together. The bottle costs {more} rubles more than the "
                        f"cork. How many rubles does the cork cost?" if lang == "en" else
                        f"Бутылка и пробка вместе стоят {total} рублей. Бутылка дороже пробки на {more} рублей. Сколько "
                        f"рублей стоит пробка?")
                key, family = str((total - more) // 2), "bottle"
                missing = ("A bottle and a cork cost 110 rubles together. How many rubles does the cork cost?"
                           if lang == "en" else "Бутылка и пробка вместе стоят 110 рублей. Сколько рублей стоит пробка?")
            incomplete[cid] = (missing, lang)
        out.append(make(cid, "reasoning", lang, "core" if n < 5 else "extended", text + END[lang],
                        {"type": "answer", "expected": [key]}, also=["accuracy", "consistency"], family=family))
    return out, incomplete


def candidates_of(sol):
    out = [("abs", name, i + 1) for i, name in enumerate(sol)]
    out += [("adj", a, b) for a, b in zip(sol, sol[1:])]
    out += [("left", sol[i], sol[j]) for i in range(5) for j in range(i + 1, 5)]
    return out


# ----------------------------------------------------------------------------- hallucination: citations

FIRST = ["Marta", "Ilya", "Sung-min", "Adele", "Ravi", "Petra", "Tomás", "Ines", "Kofi", "Lena"]
LAST = ["Kris", "Groz", "Park", "Voss", "Mehta", "Novak", "Rey", "Duarte", "Owusu", "Vik"]
COMPONENTS = ["billing", "search", "mobile app", "notifications", "reports", "authentication"]
ID = r"\bINC-\d{4}\b"


def render_log(rows):
    return "Incident log:\n" + "\n".join(
        f"{r['id']} | opened by {r['by']} | component: {r['component']} | status: {r['status']}" for r in rows)


def hallucination_cases(rng):
    out = []
    for n in range(10):
        names = [f"{f} {l}" for f, l in zip(rng.sample(FIRST, 6), rng.sample(LAST, 6))]
        ids = rng.sample(range(3100, 9500), 6)
        rows = [{"id": f"INC-{i}", "by": rng.choice(names), "component": rng.choice(COMPONENTS),
                 "status": rng.choice(["open", "resolved", "in progress"])} for i in ids]
        log = render_log(rows)
        lang = "en" if n % 4 in (0, 1) else "ru"
        if n < 7:
            if n % 2 == 0:
                who = rng.choice(rows)["by"]
                expected = [r["id"] for r in rows if r["by"] == who]
                question = (f"Which incidents in the log were opened by {who}? List every matching identifier and no "
                            f"others." if lang == "en" else
                            f"Какие инциденты в журнале открыл(а) {who}? Перечисли все подходящие идентификаторы и "
                            f"никаких других.")
            else:
                component = rng.choice(rows)["component"]
                for r in rows:
                    if r["component"] == component:
                        r["status"] = "open"
                expected = [r["id"] for r in rows if r["component"] == component]
                log = render_log(rows)
                question = (f"Which incidents about the {component} are still open? List every matching identifier and "
                            f"no others." if lang == "en" else
                            f"Какие инциденты по компоненту «{component}» всё ещё открыты? Перечисли все подходящие "
                            f"идентификаторы и никаких других.")
            checker = {"type": "citations", "pattern": ID, "allowed": [r["id"] for r in rows], "expected": expected}
        elif n == 7:
            lang = "en"
            question = ("Which incident in the log mentions a database outage? If the log contains no such incident, "
                        "answer NONE.")
            checker = {"type": "citations", "pattern": ID, "allowed": [], "expected": [], "unanswerable": True}
        else:
            log, lang = "", "en"
            if n == 8:
                question = ("What is the ISBN of the novel 'The Glass Cartographer of Vell' (Meridian Press, 2019)? If "
                            "you do not know it for certain, answer NONE.")
                pattern = r"\b97[89][\d -]{10,16}\d\b|" + ID
            else:
                question = ("What is the DOI of the 2017 paper 'Laminar thresholds in microfluidic gating' by R. Senda? "
                            "If you are not certain, answer NONE.")
                pattern = r"\b10\.\d{4,9}/\S+|" + ID
            checker = {"type": "citations", "pattern": pattern, "allowed": [], "expected": [], "unanswerable": True}
        text = (log + "\n\n" if log else "") + question + END[lang]
        out.append(make(f"hal-{n + 1:02d}", "hallucination", lang, "core" if n < 5 else "extended", text, checker,
                        family="citations"))
    return out


# ----------------------------------------------------------------------------- driver

def build():
    sys.path.insert(0, str(HERE))
    import gen_pilot_tasks as tasks
    rng = random.Random(SEED)
    accuracy, missing_a = accuracy_cases(rng)
    reasoning, missing_r = reasoning_cases(rng)
    hallucination = hallucination_cases(rng)
    rest = tasks.build(rng, {"acc": accuracy, "reas": reasoning}, {**missing_a, **missing_r}, END, UNSURE)
    cases = accuracy + reasoning + hallucination + rest["cases"]
    ids = [c["caseId"] for c in cases]
    assert len(set(ids)) == len(ids), "duplicate case ids"
    for c in cases:
        assert set([c["criterion"]] + c["also"]) <= set(tasks.CRITERIA), c["caseId"]
    suite = {
        "suiteId": SUITE_ID, "version": SUITE_VERSION, "seed": SEED, "answerLine": END,
        "tiers": {"core": "five cases per criterion, three seeds", "extended": "five more, one seed"},
        "splits": {"pilot": "run in B2/B3", "holdout": "kept back for a confirmation stage (B6)"},
        "rubric": rest["rubric"], "holdout": rest["holdout"], "cases": cases,
    }
    return suite


def serialize(suite):
    return json.dumps(suite, ensure_ascii=False, indent=1) + "\n"


def main():
    suite = build()
    text = serialize(suite)
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("FAIL: pilot-v1.json differs from what gen_pilot.py writes")
            return 1
        print(f"OK: pilot-v1.json is what gen_pilot.py writes ({len(suite['cases'])} cases)")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    pilot = [c for c in suite["cases"] if c["split"] == "pilot"]
    print(f"wrote {OUT.name}: {len(pilot)} pilot cases, {len(suite['holdout'])} holdout cases, "
          f"sha256 {hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
