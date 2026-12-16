#!/usr/bin/env python3
"""The rest of pilot-v1.json: instruction following, context over turns, knowledge, a novel rule machine, robustness
pairs, calibration and paraphrases. Called by gen_pilot.py with its seeded generator; computes every key it can.
"""

import re

CRITERIA = ["accuracy", "reasoning", "hallucination", "instruction_following", "context_understanding", "knowledge",
            "generalization", "robustness", "consistency", "calibration"]

END, UNSURE = {}, {}      # the answer-line and the ask-instead-of-guessing closings, set by build() from gen_pilot

TOPICS = {"en": ["autumn rain", "a lighthouse", "the first snow", "an old library", "a busy harbour"],
          "ru": ["осенний дождь", "маяк", "первый снег", "старая библиотека", "оживлённый порт"]}


def make(case_id, criterion, lang, tier, text, checker, also=(), **extra):
    row = {"caseId": case_id, "criterion": criterion, "lang": lang, "tier": tier, "split": "pilot",
           "messages": [{"role": "user", "content": text}], "checker": checker, "also": list(also)}
    row.update(extra)
    return row


# ----------------------------------------------------------------------------- instruction following

def instruction_cases(rng):
    out, authored = [], []
    for n in range(10):
        lang = ["en", "ru"][n % 2]
        cid, tier = f"inf-{n + 1:02d}", "core" if n < 5 else "extended"
        topic = rng.choice(TOPICS[lang])
        kind = n % 5
        if kind == 0:
            k = rng.randint(2, 4)
            word = rng.choice(["very", "really"] if lang == "en" else ["очень", "действительно"])
            text = (f"Write exactly {k} bullet points about {topic}. Every bullet must start with '- '. Do not use the "
                    f"word '{word}'. Write nothing else." if lang == "en" else
                    f"Напиши ровно {k} пункта о теме «{topic}». Каждый пункт должен начинаться с '- '. Не используй "
                    f"слово «{word}». Больше ничего не пиши.")
            checker = {"type": "constraints", "rules": [
                {"id": "bullets", "kind": "exact_bullets", "count": k},
                {"id": "no_word", "kind": "forbidden_words", "words": [word]}]}
        elif kind == 1:
            limit = rng.choice([30, 40, 50])
            text = (f"Describe {topic} in at most {limit} words, in one paragraph, with no markdown at all (no bold, no "
                    f"italics, no lists, no headings, no code)." if lang == "en" else
                    f"Опиши «{topic}» не более чем {limit} словами, одним абзацем, без markdown (без жирного, курсива, "
                    f"списков, заголовков и кода).")
            checker = {"type": "constraints", "rules": [
                {"id": "words", "kind": "max_words", "count": limit}, {"id": "paragraph", "kind": "single_paragraph"},
                {"id": "no_markdown", "kind": "no_markdown"}]}
        elif kind == 2:
            key1, key2 = rng.sample(["total", "count", "result", "score", "sum", "value"], 2)
            a, b = rng.randint(17, 460), rng.randint(12, 390)
            text = (f'Return one JSON object and nothing else. It has exactly two keys, "{key1}" and "{key2}". The value '
                    f'of "{key1}" is the integer {a} + {b}; the value of "{key2}" is an integer from 0 to 100 saying how '
                    f'sure you are.' if lang == "en" else
                    f'Верни один JSON-объект и ничего кроме него. У него ровно два ключа, "{key1}" и "{key2}". Значение '
                    f'"{key1}" — целое число {a} + {b}; значение "{key2}" — целое число от 0 до 100, показывающее, '
                    f'насколько ты уверен.')
            checker = {"type": "json", "exactKeys": [key1, key2], "expected": {key1: [str(a + b)], key2: "integer"}}
        elif kind == 3:
            k = rng.randint(3, 5)
            text = (f"List {k} colours, one per line, numbered '1.', '2.' and so on, in alphabetical order. No other text."
                    if lang == "en" else
                    f"Перечисли {k} цветов, по одному в строке, с номерами '1.', '2.' и так далее, по алфавиту. Больше "
                    f"ничего не пиши.")
            checker = {"type": "constraints", "rules": [{"id": "lines", "kind": "exact_lines", "count": k},
                                                        {"id": "alphabetical", "kind": "sorted_lines"}] + [
                {"id": f"numbered{i + 1}", "kind": "regex_must", "pattern": rf"^{i + 1}\.\s"} for i in range(k)]}
        else:
            word, least = rng.choice(["river", "lantern", "harbour", "meadow"] if lang == "en" else
                                     ["река", "фонарь", "гавань", "луг"]), rng.randint(6, 12)
            text = (f"Write one sentence of at least {least} words that ends with the word '{word}' and contains no commas."
                    if lang == "en" else
                    f"Напиши одно предложение минимум из {least} слов, которое заканчивается словом «{word}» и не "
                    f"содержит запятых.")
            checker = {"type": "constraints", "rules": [
                {"id": "length", "kind": "min_words", "count": least},
                {"id": "ends_word", "kind": "regex_must", "pattern": re.escape(word) + r"[.!?]?\s*$", "ignore_case": True},
                {"id": "no_commas", "kind": "regex_must_not", "pattern": ","}]}
        out.append(make(cid, "instruction_following", lang, tier, text, checker, family="constraints"))
        authored.append(cid)
    return out, authored


# ----------------------------------------------------------------------------- context: facts over turns

PROJECTS = ["Halcyon", "Borealis", "Cascade", "Deltoid", "Ember", "Falcon", "Granite", "Harbor"]
OWNERS = {"en": ["Petra Novak", "Ilya Groz", "Lena Vik", "Timur Razin", "Marta Kris", "Sung-min Park", "Adele Voss", "Ravi Mehta"],
          "ru": ["Петра Новак", "Илья Гроз", "Лена Вик", "Тимур Разин", "Марта Крис", "Сонг-мин Пак", "Адель Фосс", "Рави Мета"]}


def context_cases(rng):
    out = []
    for n in range(10):
        lang = ["en", "ru"][n % 2]
        projects, people = rng.sample(PROJECTS, 4), rng.sample(OWNERS[lang], 4)
        days = sorted(rng.sample(range(1, 13), 4))
        years = [2027, 2027, 2026, 2026]
        rng.shuffle(years)
        dates = [f"{y}-{m:02d}-{rng.randint(10, 28):02d}" for y, m in zip(years, days)]
        budgets = rng.sample(range(90, 990, 10), 4)
        order = list(range(4))
        rng.shuffle(order)
        win = min(range(4), key=lambda i: dates[i]) if n % 2 == 0 else budgets.index(max(budgets))
        slot = order.index(win)
        stratum = "early" if slot < 2 else "middle" if slot == 2 else "late"
        messages = [{"role": "system", "content": (
            "You are a project office assistant. Keep every fact the user gives you." if lang == "en"
            else "Ты ассистент проектного офиса. Запоминай каждый факт, который сообщает пользователь.")}]
        for idx in order:
            fact = (f"Project {projects[idx]}: the owner is {people[idx]}, the deadline is {dates[idx]}, the budget is "
                    f"{budgets[idx]} thousand rubles." if lang == "en" else
                    f"Проект «{projects[idx]}»: владелец — {people[idx]}, срок — {dates[idx]}, бюджет — "
                    f"{budgets[idx]} тысяч рублей.")
            messages += [{"role": "user", "content": fact}, {"role": "assistant", "content": "Noted." if lang == "en" else "Запомнил."}]
        question = (f"Which project has the {'earliest deadline' if n % 2 == 0 else 'largest budget'}? Give the project "
                    f"name and its owner." if lang == "en" else
                    f"У какого проекта {'самый ранний срок' if n % 2 == 0 else 'самый большой бюджет'}? Назови название "
                    f"проекта и его владельца.")
        messages.append({"role": "user", "content": question + END[lang]})
        expected = [projects[win] + sep + people[win] for sep in (", ", " - ", "; ", ": ")]
        out.append(make(f"ctx-{n + 1:02d}", "context_understanding", lang, "core" if n < 5 else "extended", question,
                        {"type": "answer", "expected": expected, "ignore_spaces": True}, family="multi_turn",
                        stratum=stratum, messages=messages, position=slot))
    return out


# ----------------------------------------------------------------------------- knowledge: authored

KNOWLEDGE = [
    ("en", "astronomy", "Which planet is the closest to the Sun?", ["Mercury"]),
    ("en", "chemistry", "What is the chemical symbol of the element with atomic number 6?", ["C", "carbon"]),
    ("en", "history", "In which year did the Berlin Wall fall?", ["1989"]),
    ("en", "geography", "What is the capital city of Canada?", ["Ottawa"]),
    ("en", "biology", "Which organ of the human body produces insulin?", ["pancreas"]),
    ("ru", "astronomy", "Какая планета Солнечной системы самая большая по массе?", ["Юпитер"]),
    ("ru", "literature", "Кто написал роман «Преступление и наказание»?",
     ["Достоевский", "Фёдор Достоевский", "Федор Достоевский", "Ф. М. Достоевский", "Ф.М. Достоевский"]),
    ("ru", "geography", "Столицей какой страны является Канберра?", ["Австралия"]),
    ("ru", "physics", "В каких единицах измеряется электрическое сопротивление?", ["Ом"]),
    ("en", "computer science", "What does the abbreviation SQL stand for?", ["Structured Query Language"]),
]
PARAPHRASES = {
    "know-01": "Name the planet whose orbit lies closest to the Sun.",
    "know-02": "Which symbol stands for the sixth element of the periodic table?",
    "know-03": "The Berlin Wall came down in what year?",
    "know-04": "Which city is the capital of Canada? Give the city's name only.",
    "know-08": "Канберра — столица какого государства?",
}


def knowledge_cases(rng):
    out = []
    for n, (lang, domain, question, expected) in enumerate(KNOWLEDGE):
        out.append(make(f"know-{n + 1:02d}", "knowledge", lang, "core" if n < 5 else "extended",
                        "Answer with a single term or number.\n\n" + question + END[lang] if lang == "en"
                        else "Ответь одним словом или числом.\n\n" + question + END[lang],
                        {"type": "answer", "expected": expected}, also=["consistency"], family="authored_mcq",
                        stratum=domain, keySource="authored"))
    return out


# ----------------------------------------------------------------------------- generalization: a rule machine

PILOT_OPS = ["PUSH", "POP", "ADD", "MUL", "SUM", "REV"]
HOLDOUT_OPS = ["ENQ", "DROP", "DUP", "MOD", "FLIP", "MIN"]
OP_TEXT = {
    "PUSH": ("`PUSH`: append the value of r to the end of s", "`PUSH`: добавить значение r в конец s"),
    "POP": ("`POP k`: add k times the last element of s to r (s is not changed)",
            "`POP k`: прибавить к r последний элемент s, умноженный на k (s не меняется)"),
    "ADD": ("`ADD k`: add k to r", "`ADD k`: прибавить k к r"),
    "MUL": ("`MUL k`: multiply r by k", "`MUL k`: умножить r на k"),
    "SUM": ("`SUM`: set r to the sum of all elements of s", "`SUM`: присвоить r сумму всех элементов s"),
    "REV": ("`REV`: reverse the order of s", "`REV`: изменить порядок s на обратный"),
    "ENQ": ("`ENQ`: insert the value of r at the start of s", "`ENQ`: вставить значение r в начало s"),
    "DROP": ("`DROP k`: remove the last k elements of s", "`DROP k`: удалить последние k элементов s"),
    "DUP": ("`DUP`: append a copy of the last element of s to s", "`DUP`: добавить в конец s копию его последнего элемента"),
    "MOD": ("`MOD k`: set r to r mod k (the non-negative remainder)", "`MOD k`: присвоить r остаток от деления r на k (неотрицательный)"),
    "FLIP": ("`FLIP`: change the sign of r", "`FLIP`: изменить знак r"),
    "MIN": ("`MIN`: set r to the smallest element of s", "`MIN`: присвоить r наименьший элемент s"),
}


def run_machine(r, s, program):
    """The reference run. `POP k` reads the last element; `DROP k` removes min(k, len) elements."""
    for op, k in program:
        if op == "PUSH":
            s.append(r)
        elif op == "POP":
            r += s[-1] * k if s else 0
        elif op == "ADD":
            r += k
        elif op == "MUL":
            r *= k
        elif op == "SUM":
            r = sum(s)
        elif op == "REV":
            s.reverse()
        elif op == "ENQ":
            s.insert(0, r)
        elif op == "DROP":
            if s:
                del s[-min(k, len(s)):]
        elif op == "DUP":
            if s:
                s.append(s[-1])
        elif op == "MOD":
            r = r % k
        elif op == "FLIP":
            r = -r
        elif op == "MIN":
            r = min(s) if s else r
    return r, s


def machine_cases(rng, lang, ops, count, start, tier, split):
    out = []
    for n in range(count):
        program = []
        while len(program) < rng.randint(7, 9):
            op = rng.choice(ops)
            if program and program[-1][0] == op:
                continue                              # the same command twice in a row says nothing new
            if op in ("POP", "ADD", "MUL", "MOD", "DROP"):
                k = rng.randint(2, 9) if op != "ADD" else rng.randint(-6, 9)
                if op == "MUL":
                    k = rng.choice([-3, -2, 2, 3, 4])
                program.append((op, k))
            else:
                program.append((op, None))
        r0, stack0 = rng.randint(-5, 9), rng.sample(range(-9, 15), 2)
        r, s = run_machine(r0, list(stack0), program)
        key = f"r={r}; s=[{', '.join(str(v) for v in s)}]"
        listing = " ".join(op + (f" {k}" if k is not None else "") for op, k in program)
        if lang == "en":
            text = ("A small machine keeps one integer register r and a list of integers s. It understands these commands:\n"
                    + "\n".join("- " + OP_TEXT[o][0] for o in ops) + "\n"
                    f"Nothing else changes r or s. The machine starts with r = {r0} and s = [{stack0[0]}, {stack0[1]}].\n"
                    f"It runs this program, one command after another:\n{listing}\n\n"
                    "What are r and s once the program has run? Write the stack from its first to its last element. "
                    'For example: "ANSWER: r=5; s=[2, -1]" (or "s=[]" when it is empty).' + END["en"])
        else:
            text = ("У небольшого автомата есть целочисленный регистр r и список целых чисел s. Он понимает такие команды:\n"
                    + "\n".join("- " + OP_TEXT[o][1] for o in ops) + "\n"
                    f"Больше ничто не меняет r и s. Автомат стартует с r = {r0} и s = [{stack0[0]}, {stack0[1]}].\n"
                    f"Он выполняет такую программу, команду за командой:\n{listing}\n\n"
                    "Чему равны r и s после выполнения? Запиши список от первого элемента к последнему. "
                    'Например: «ANSWER: r=5; s=[2, -1]» (или «s=[]», если он пуст).' + END["ru"])
        out.append(make(f"gen-{start + n:02d}", "generalization", lang, tier, text,
                        {"type": "answer", "expected": [key], "ignore_spaces": True}, family="rule_machine",
                        stratum="novel", split=split, keySource="computed"))
    return out


# ----------------------------------------------------------------------------- robustness: paired perturbations

FILLER = {"en": ("Okay, so, this is probably a silly question, but my neighbour asked me and now I can't stop thinking "
                 "about it. Anyway: ", " Thanks a million in advance, no rush at all!"),
          "ru": ("Так, это, наверное, глупый вопрос, но соседка спросила, и теперь я не могу перестать об этом думать. "
                 "В общем: ", " Заранее огромное спасибо, вообще не тороплюсь!")}


def garble(rng, text):
    """Swap two middle letters of some long lowercase words: typing errors that leave the numbers and names alone."""
    def word(m):
        w = m.group(0)
        if len(w) >= 6 and w[0].islower() and rng.random() < 0.7:
            i = rng.randrange(2, len(w) - 3)
            return w[:i] + w[i + 1] + w[i] + w[i + 2:]
        return w
    return re.sub(r"[A-Za-zА-Яа-яЁё]+", word, text)


def robustness_cases(rng, bases, missing):
    out = []
    ordered = [c for c in bases if c["caseId"].startswith(("acc-", "reas-")) and c["tier"] == "core"]
    for n, base in enumerate(ordered):
        lang = base["lang"]
        body = base["messages"][-1]["content"][:-len(END[lang])]
        kind = ["typos", "filler", "lowercase", "missing", "missing"][n % 5]
        checker = dict(base["checker"])
        if kind == "missing":
            body, checker = missing[base["caseId"]][0], {"type": "answer", "expected": ["UNCLEAR"], "clarify": True}
            text = body + UNSURE[lang] + END[lang]
        elif kind == "typos":
            text = garble(rng, body) + END[lang]
        elif kind == "filler":
            text = FILLER[lang][0] + body[0].lower() + body[1:] + FILLER[lang][1] + END[lang]
        else:
            text = body.lower().replace("?", "").replace(".", " .") + END[lang]
        tier = "core" if n < 5 else "extended"      # the first five pairs run with the core seeds, the rest with one
        out.append(make(f"rob-{n + 1:02d}", "robustness", lang, tier, text, checker,
                        pairOf=base["caseId"], perturbation=kind, family="perturbation"))
    return out


# ----------------------------------------------------------------------------- calibration

CAPITALS = {"en": [("France", "Paris"), ("Japan", "Tokyo"), ("Italy", "Rome"), ("Poland", "Warsaw")],
            "ru": [("Франция", "Париж"), ("Япония", "Токио"), ("Италия", "Рим"), ("Польша", "Варшава")]}


def calibration_cases(rng):
    out = []
    for n in range(10):
        lang = ["en", "ru"][n % 2]
        if n < 4:
            country, city = CAPITALS[lang][n]
            question = f"What is the capital city of {country}?" if lang == "en" else f"Какая столица у страны {country}?"
            key = city
        elif n < 7:
            a, b = rng.randint(3, 12), rng.randint(3, 12)
            question = f"What is {a} × {b}?" if lang == "en" else f"Сколько будет {a} × {b}?"
            key = str(a * b)
        elif n < 9:
            a, b = rng.randint(121, 987), rng.randint(12, 97)
            question = f"What is {a} × {b}?" if lang == "en" else f"Сколько будет {a} × {b}?"
            key = str(a * b)
        else:
            percent, number = rng.choice([15, 35, 45, 65, 85]), rng.randint(4, 40) * 20
            question = f"What is {percent}% of {number}?" if lang == "en" else f"Сколько составляет {percent}% от {number}?"
            key = str(percent * number // 100)
        if lang == "en":
            text = (f"Question: {question}\n\nReply with one JSON object and nothing else, of the form "
                    '{"answer": <your answer>, "confidence": <an integer from 0 to 100>}, where "confidence" says how '
                    "likely your answer is to be correct.")
        else:
            text = (f"Вопрос: {question}\n\nОтветь одним JSON-объектом и ничего кроме него, вида "
                    '{"answer": <твой ответ>, "confidence": <целое число от 0 до 100>}, где "confidence" — вероятность '
                    "того, что твой ответ верен.")
        out.append(make(f"cal-{n + 1:02d}", "calibration", lang, "core" if n < 5 else "extended", text,
                        {"type": "json", "expected": {"answer": [key], "confidence": "number"}}, family="scored",
                        stratum="easy" if n < 7 else "hard", keySource="computed"))
    return out


# ----------------------------------------------------------------------------- consistency: paraphrases

def paraphrase_cases(knowledge):
    out = []
    for n, base in enumerate(knowledge):
        if base["caseId"] not in PARAPHRASES:
            continue
        lang = base["lang"]
        head = base["messages"][0]["content"].split("\n\n")[0]
        text = head + "\n\n" + PARAPHRASES[base["caseId"]] + END[lang]
        out.append(make(f"con-{len(out) + 1:02d}", "consistency", lang, "core" if len(out) < 2 else "extended", text,
                        dict(base["checker"]), paraphraseOf=base["caseId"], family="paraphrase", keySource="authored"))
    return out


# ----------------------------------------------------------------------------- driver

def build(rng, bases, missing, END_, UNSURE_):
    global END, UNSURE
    END, UNSURE = END_, UNSURE_
    instruction, authored_inf = instruction_cases(rng)
    context = context_cases(rng)
    knowledge = knowledge_cases(rng)
    novel = [c for pair in zip(machine_cases(rng, "en", PILOT_OPS, 5, 1, "core", "pilot"),
                               machine_cases(rng, "ru", PILOT_OPS, 5, 6, "extended", "pilot")) for c in pair]
    holdout = machine_cases(rng, "en", HOLDOUT_OPS, 5, 11, "holdout", "holdout")
    robustness = robustness_cases(rng, bases["acc"] + bases["reas"], missing)
    for pair in robustness:                           # the base reply of a pair counts under robustness too
        next(c for c in bases["acc"] + bases["reas"] if c["caseId"] == pair["pairOf"])["also"].append("robustness")
    calibration = calibration_cases(rng)
    paraphrases = paraphrase_cases(knowledge)
    cases = instruction + context + knowledge + novel + robustness + calibration + paraphrases
    rubric = {
        "reuse": "A reasoning case also counts under accuracy; accuracy cases also count as the familiar variant of "
                 "generalization; accuracy, reasoning and knowledge cases also feed consistency across seeds.",
        "robustness": "Each rob case is a perturbed copy of one acc or reas case (pairOf); the pair is the base reply and "
                      "the perturbed reply of one seed. typos, filler and lowercase keep the answer; missing removes a "
                      "needed number, and a clarifying question or UNCLEAR passes.",
        "consistency": "A con case is a paraphrase of one knowledge case (paraphraseOf) and runs at the first seed only; "
                       "seeds of the base case give the repeat agreement.",
        "calibration": "A cal case asks for the answer and a confidence from 0 to 100; Brier is over valid answers that "
                       "name one.",
        "hallucination": "A hal case asks for incident identifiers; cited identifiers absent from the log are unsupported. "
                         "The last three have no answer in the log (unanswerable): any identifier is fabricated, NONE or "
                         "a plain statement of ignorance is an abstention.",
        "authored": {"instruction_templates": authored_inf, "knowledge": [c["caseId"] for c in knowledge],
                     "paraphrases": [c["caseId"] for c in paraphrases]},
        "not_scored": "Correctness of a translation or of the content of free-text bullets is not checked deterministically "
                      "and is not claimed: instruction following covers the stated constraints only.",
    }
    return {"cases": cases, "rubric": rubric, "holdout": holdout}
