"""Сборка курса math8: source.yaml (уроки, темы, объяснения, задачи из документа преподавателя) + генераторы задач
→ packages/trainer/maths/courses/math8.json.

Каждая задача генератора несёт calc — выражение, из которого программа пересчитывает ответ; курс проверяется
validate, задача с несходящимся ответом в курс не попадает. Зерно у каждой темы своё — сборка повторяема.

Запуск: python -m uv run python content/math8/build.py [путь.json]
"""
import json
import math
import random
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import sympy
import yaml

from trainer.maths.course import COURSES, Course, Problem, _problem_errors, validate

HERE = Path(__file__).parent
PER_TOPIC = 30
DEG_UNITS = ["градусов", "градуса", "градус", "град"]


# ── запись чисел и выражений, как в учебнике ──────────────────────────────────────────────────────────────────────
def n(x) -> str:
    """Число со знаком «−» и запятой."""
    if isinstance(x, Fraction):
        return ("−" if x < 0 else "") + (f"{abs(x.numerator)}/{x.denominator}" if x.denominator != 1 else str(abs(x.numerator)))
    if isinstance(x, Decimal):
        return ("−" if x < 0 else "") + str(abs(x)).replace(".", ",")
    return ("−" if x < 0 else "") + str(abs(x))


def p(x) -> str:
    """Отрицательное — в скобках."""
    return f"({n(x)})" if x < 0 else n(x)


def term(c: int, var: str, first: bool = False) -> str:
    """Одночлен в сумме: 3x, x, − 2x, + x."""
    body = var if abs(c) == 1 else f"{abs(c)}{var}"
    if first:
        return ("−" if c < 0 else "") + body
    return (" − " if c < 0 else " + ") + body


def ans_value(x) -> str:
    if isinstance(x, Decimal):
        return str(x).replace(".", ",")
    return str(x)


def num_answer(x, units=None) -> dict:
    a = {"kind": "number", "value": ans_value(x)}
    if units:
        a["units"] = units
    return a


def expr_answer(calc: str, var: str) -> dict:
    value = sympy.expand(sympy.sympify(calc, locals={var: sympy.Symbol(var)}))
    return {"kind": "expr", "value": str(value), "vars": [var], "form": "expanded"}


def nz(rng, lo, hi, exclude=(0,)):
    while True:
        v = rng.randint(lo, hi)
        if v not in exclude:
            return v


# ── урок 1 ───────────────────────────────────────────────────────────────────────────────────────────────────────
def gen_l1_compare(rng):
    a, b = nz(rng, -20, 20), nz(rng, -20, 20)
    if a == b or (a > 0 and b > 0):
        return None
    if rng.random() < 0.5:
        return f"Какое число больше: {n(a)} или {n(b)}?", num_answer(max(a, b)), f"Max({a}, {b})"
    return f"Какое число меньше: {n(a)} или {n(b)}?", num_answer(min(a, b)), f"Min({a}, {b})"


def gen_l1_add_same(rng):
    a, b = rng.randint(2, 30), rng.randint(2, 30)
    return f"Вычисли: −{a} + (−{b})", num_answer(-a - b), f"-{a}+(-{b})"


def gen_l1_add_diff(rng):
    a, b = rng.randint(2, 40), rng.randint(2, 40)
    if a == b:
        return None
    if rng.random() < 0.5:
        return f"Вычисли: −{a} + {b}", num_answer(-a + b), f"-{a}+{b}"
    return f"Вычисли: {a} + (−{b})", num_answer(a - b), f"{a}+(-{b})"


def gen_l1_sub(rng):
    a, b = rng.randint(2, 30), rng.randint(2, 30)
    form = rng.randrange(4)
    if form == 0:
        if a >= b:
            return None
        return f"Вычисли: {a} − {b}", num_answer(a - b), f"{a}-{b}"
    if form == 1:
        return f"Вычисли: {a} − (−{b})", num_answer(a + b), f"{a}-(-{b})"
    if form == 2:
        return f"Вычисли: −{a} − {b}", num_answer(-a - b), f"-{a}-{b}"
    return f"Вычисли: −{a} − (−{b})", num_answer(-a + b), f"-{a}-(-{b})"


def gen_l1_muldiv(rng):
    a, b = nz(rng, -12, 12, (0, 1, -1)), nz(rng, -12, 12, (0, 1, -1))
    if a > 0 and b > 0:
        return None
    if rng.random() < 0.5:
        return f"Вычисли: {n(a)} × {p(b)}", num_answer(a * b), f"({a})*({b})"
    return f"Вычисли: {n(a * b)} : {p(b)}", num_answer(a), f"({a * b})/({b})"


def gen_l1_order(rng):
    a, b, c = nz(rng, -9, 9, (0, 1)), nz(rng, -9, 9, (0, 1)), nz(rng, -15, 15)
    form = rng.randrange(4)
    if form == 0:
        return f"Вычисли: {n(a)} × {p(b)} + {p(c)}", num_answer(a * b + c), f"({a})*({b})+({c})"
    if form == 1:
        return f"Вычисли: {n(c)} + {p(a)} × {p(b)}", num_answer(c + a * b), f"({c})+({a})*({b})"
    if form == 2:
        return f"Вычисли: ({n(a)} + {p(c)}) × {p(b)}", num_answer((a + c) * b), f"(({a})+({c}))*({b})"
    return f"Вычисли: {n(a * b)} : {p(b)} − {p(c)}", num_answer(a - c), f"({a * b})/({b})-({c})"


# ── урок 2 ───────────────────────────────────────────────────────────────────────────────────────────────────────
def gen_l2_frac_same(rng):
    d = rng.randint(3, 12)
    a, b = rng.randint(1, d - 1), rng.randint(1, d - 1)
    if rng.random() < 0.5:
        if a + b > d:
            return None
        return f"Вычисли: {a}/{d} + {b}/{d}", num_answer(Fraction(a + b, d)), f"{a}/{d}+{b}/{d}"
    if a <= b:
        return None
    return f"Вычисли: {a}/{d} − {b}/{d}", num_answer(Fraction(a - b, d)), f"{a}/{d}-{b}/{d}"


DEN_PAIRS = [(2, 3), (2, 4), (3, 4), (2, 5), (3, 6), (4, 6), (2, 6), (4, 8), (3, 9), (5, 10), (2, 8), (3, 5), (4, 5),
             (6, 9), (2, 10), (4, 12), (3, 12), (6, 8)]


def gen_l2_frac_diff(rng):
    d1, d2 = rng.choice(DEN_PAIRS)
    if rng.random() < 0.5:
        d1, d2 = d2, d1
    a, b = rng.randint(1, d1 - 1), rng.randint(1, d2 - 1)
    x, y = Fraction(a, d1), Fraction(b, d2)
    if rng.random() < 0.6:
        return f"Вычисли: {a}/{d1} + {b}/{d2}", num_answer(x + y), f"{a}/{d1}+{b}/{d2}"
    if x <= y:
        return None
    return f"Вычисли: {a}/{d1} − {b}/{d2}", num_answer(x - y), f"{a}/{d1}-{b}/{d2}"


def gen_l2_frac_muldiv(rng):
    b, d = rng.randint(2, 9), rng.randint(2, 9)
    a, c = rng.randint(1, b - 1), rng.randint(1, d - 1)
    x, y = Fraction(a, b), Fraction(c, d)
    if rng.random() < 0.5:
        return f"Вычисли: {a}/{b} × {c}/{d}", num_answer(x * y), f"({a}/{b})*({c}/{d})"
    return f"Вычисли: {a}/{b} : {c}/{d}", num_answer(x / y), f"({a}/{b})/({c}/{d})"


def gen_l2_decimal(rng):
    scale = rng.choice([10, 100])
    a, b = Decimal(rng.randint(11, 999)) / scale, Decimal(rng.randint(11, 999)) / scale
    if rng.random() < 0.5:
        return f"Вычисли: {n(a)} + {n(b)}", num_answer(a + b), f"{a}+{b}"
    if a <= b:
        return None
    return f"Вычисли: {n(a)} − {n(b)}", num_answer(a - b), f"{a}-{b}"


PART_STORIES = [
    ("В классе {N} учеников, {f} из них — девочки. Сколько девочек в классе?", ""),
    ("У Пети было {N} рублей. Он потратил {f} всех денег. Сколько рублей он потратил?", ""),
    ("В корзине {N} яблок, {f} из них красные. Сколько красных яблок?", ""),
    ("Дорога длиной {N} км. Автобус проехал {f} пути. Сколько километров он проехал?", "км"),
]


def gen_l2_part(rng):
    q = rng.randint(2, 10)
    pnum = rng.randint(1, q - 1)
    if math.gcd(pnum, q) != 1:
        return None
    N = q * rng.randint(2, 12)
    if rng.random() < 0.5:
        return f"Найди {pnum}/{q} от числа {N}.", num_answer(N // q * pnum), f"{N}*{pnum}/{q}"
    story, unit = rng.choice(PART_STORIES)
    units = [unit] if unit else ["учеников", "рублей", "яблок", "девочек", "руб"]
    return story.format(N=N, f=f"{pnum}/{q}"), num_answer(N // q * pnum, units), f"{N}*{pnum}/{q}"


# ── урок 3 ───────────────────────────────────────────────────────────────────────────────────────────────────────
VARS = ["x", "a", "y", "b"]


def gen_l3_value(rng):
    a, b, v = nz(rng, -6, 9, (0, 1)), nz(rng, 1, 12), nz(rng, -5, 6)
    form = rng.randrange(3)
    if form == 0:
        text, calc = f"{a}x + {b}" if a > 0 else f"−{-a}x + {b}", f"({a})*({v})+{b}"
    elif form == 1:
        text, calc = f"{a}x − {b}" if a > 0 else f"−{-a}x − {b}", f"({a})*({v})-{b}"
    else:
        text, calc = f"{abs(a)}(x + {b})", f"{abs(a)}*(({v})+{b})"
    value = sympy.sympify(calc)
    return f"Найди значение выражения {text}, если x = {n(v)}.", num_answer(value), calc


def gen_l3_like(rng):
    var = rng.choice(VARS)
    cs = [nz(rng, -9, 9) for _ in range(rng.choice([2, 3]))]
    if cs[0] < 0 or sum(cs) == 0:
        return None
    text = "".join(term(c, var, i == 0) for i, c in enumerate(cs))
    calc = "+".join(f"({c})*{var}" for c in cs)
    return f"Упрости: {text}", expr_answer(calc, var), calc


def gen_l3_brackets(rng):
    var = rng.choice(VARS)
    c, d = rng.randint(2, 20), rng.randint(1, 12)
    form = rng.randrange(4)
    if form == 0:
        text, calc = f"{c} + ({var} − {d})", f"{c}+({var}-{d})"
    elif form == 1:
        text, calc = f"{c} − ({var} + {d})", f"{c}-({var}+{d})"
    elif form == 2:
        text, calc = f"{c} − ({var} − {d})", f"{c}-({var}-{d})"
    else:
        text, calc = f"{c} − ({d} − {var})", f"{c}-({d}-{var})"
    if c == d:
        return None
    return f"Раскрой скобки и упрости: {text}", expr_answer(calc, var), calc


def gen_l3_distribute(rng):
    var = rng.choice(VARS)
    k, a, b = nz(rng, -6, 7, (0, 1)), rng.randint(1, 4), rng.randint(1, 9)
    sign = rng.choice(["+", "−"])
    inner = f"{'' if a == 1 else a}{var} {sign} {b}"
    text = f"{k}({inner})" if k > 0 else f"−{-k}({inner})"
    calc = f"({k})*({a}*{var}{'+' if sign == '+' else '-'}{b})"
    return f"Раскрой скобки: {text}", expr_answer(calc, var), calc


# ── урок 9: углы ─────────────────────────────────────────────────────────────────────────────────────────────────
def pt(r, deg):
    return [round(r * math.cos(math.radians(deg)), 3), round(r * math.sin(math.radians(deg)), 3)]


KINDS = [(lambda a: a < 90, "острый"), (lambda a: a == 90, "прямой"), (lambda a: 90 < a < 180, "тупой"),
         (lambda a: a == 180, "развёрнутый")]


def gen_l9_kind(rng):
    ang = rng.choice([90, 180] * 5 + list(range(5, 180, 5)))
    kind = next(name for test, name in KINDS if test(ang))
    words = [kind, f"{kind} угол"] + (["развернутый", "развернутый угол"] if kind == "развёрнутый" else [])
    fig = {"points": {"O": [0, 0], "A": [3, 0], "B": pt(3, ang)}, "segments": [["O", "A"], ["O", "B"]],
           "angles": [{"at": "O", "a": "A", "b": "B", "label": f"{ang}°", "right": ang == 90}]}
    text = rng.choice([f"Угол равен {ang}°. Какой это угол?", f"Определи вид угла {ang}°."])
    return text, {"kind": "word", "value": kind, "words": words}, "", fig


def gen_l9_adjacent(rng):
    ang = rng.choice([a for a in range(10, 171, 5) if a != 90])
    fig = {"points": {"A": [-3, 0], "O": [0, 0], "C": [3, 0], "B": pt(3, ang)},
           "segments": [["A", "C"], ["O", "B"]],
           "angles": [{"at": "O", "a": "C", "b": "B", "label": f"{ang}°"}, {"at": "O", "a": "B", "b": "A", "label": "?"}]}
    text = rng.choice([f"Один из смежных углов равен {ang}°. Найди второй.",
                       f"Углы BOC и AOB смежные, ∠BOC = {ang}°. Найди ∠AOB.",
                       f"Найди угол, смежный с углом {ang}°."])
    return text, num_answer(180 - ang, DEG_UNITS), f"180-{ang}", fig


def gen_l9_vertical(rng):
    ang = rng.choice([a for a in range(15, 166, 5) if a != 90])
    fig = {"points": {"A": [3, 0], "B": pt(3, ang), "C": [-3, 0], "D": pt(-3, ang), "O": [0, 0]},
           "segments": [["A", "C"], ["B", "D"]],
           "angles": [{"at": "O", "a": "A", "b": "B", "label": f"{ang}°"}, {"at": "O", "a": "C", "b": "D", "label": "?"}]}
    form = rng.randrange(3)
    if form == 0:
        return (f"Две прямые пересекаются, ∠AOB = {ang}°. Найди вертикальный ему угол COD.",
                num_answer(ang, DEG_UNITS), f"{ang}", fig)
    if form == 1:
        return (f"Сумма двух вертикальных углов равна {2 * ang}°. Найди каждый из них.",
                num_answer(ang, DEG_UNITS), f"{2 * ang}/2", None)
    fig["angles"][1] = {"at": "O", "a": "B", "b": "C", "label": "?"}
    return (f"Две прямые пересекаются, ∠AOB = {ang}°. Найди ∠BOC.", num_answer(180 - ang, DEG_UNITS),
            f"180-{ang}", fig)


def gen_l9_parallel(rng):
    ang = rng.choice([a for a in range(30, 151, 5) if a != 90])
    d = (math.cos(math.radians(ang)), math.sin(math.radians(ang)))
    k = 2 / d[1]
    P, Q = (0.0, 2.0), (-d[0] * k, 0.0)
    S, T = (P[0] + d[0], P[1] + d[1]), (Q[0] - d[0], Q[1] - d[1])
    lo, hi = min(P[0], Q[0], S[0], T[0]) - 1.5, max(P[0], Q[0], S[0], T[0]) + 1.5
    r = lambda v: [round(v[0], 3), round(v[1], 3)]  # noqa: E731
    pts = {"A1": [round(lo, 3), 2], "A2": [round(hi, 3), 2], "B1": [round(lo, 3), 0], "B2": [round(hi, 3), 0],
           "P": r(P), "Q": r(Q), "S": r(S), "T": r(T)}
    fig = {"points": pts, "segments": [["A1", "A2"], ["B1", "B2"], ["S", "T"]], "show_points": False}
    form = rng.randrange(3)
    if form == 0:
        fig["angles"] = [{"at": "P", "a": "A1", "b": "Q", "label": f"{ang}°"}, {"at": "Q", "a": "B2", "b": "P", "label": "?"}]
        text = f"Прямые параллельны, секущая их пересекает. Один из накрест лежащих углов равен {ang}°. Найди второй."
        return text, num_answer(ang, DEG_UNITS), f"{ang}", fig
    if form == 1:
        fig["angles"] = [{"at": "P", "a": "A2", "b": "S", "label": f"{ang}°"}, {"at": "Q", "a": "B2", "b": "P", "label": "?"}]
        text = f"Прямые параллельны, секущая их пересекает. Один из соответственных углов равен {ang}°. Найди второй."
        return text, num_answer(ang, DEG_UNITS), f"{ang}", fig
    fig["angles"] = [{"at": "Q", "a": "B2", "b": "P", "label": f"{ang}°"}, {"at": "P", "a": "A2", "b": "Q", "label": "?"}]
    text = f"Прямые параллельны, секущая их пересекает. Один из односторонних углов равен {ang}°. Найди второй."
    return text, num_answer(180 - ang, DEG_UNITS), f"180-{ang}", fig


GENERATORS = {name[4:]: fn for name, fn in globals().items() if name.startswith("gen_")}


def build() -> Course:
    source = yaml.safe_load((HERE / "source.yaml").read_text(encoding="utf-8"))
    topics = {key: {"key": key, **t} for key, t in source["topics"].items()}
    problems = [Problem.model_validate({"source": "file", **p}) for p in source["problems"]]
    topic_models = {k: v for k, v in Course.model_validate(
        {"key": source["key"], "title": source["title"], "lessons": source["lessons"], "topics": topics,
         "problems": []}).topics.items()}
    for key in topics:
        gen = GENERATORS.get(key)
        if gen is None:
            continue
        rng = random.Random(f"{source['key']}:{key}")
        texts = {p.text for p in problems if p.topic == key}
        have = len([p for p in problems if p.topic == key])
        i = tries = 0
        while have < PER_TOPIC and tries < 20000:
            tries += 1
            out = gen(rng)
            if out is None:
                continue
            text, answer, calc, fig = (*out, None) if len(out) == 3 else out
            if text in texts:
                continue
            problem = Problem(id=f"{key}-g{i:02d}", topic=key, text=text, answer=answer, calc=calc, figure=fig)
            errors = _problem_errors(problem, topic_models)
            if errors:
                print("пропущена:", errors, file=sys.stderr)
                continue
            texts.add(text)
            problems.append(problem)
            i += 1
            have += 1
    course = Course.model_validate({"key": source["key"], "title": source["title"], "lessons": source["lessons"],
                                    "topics": topics, "problems": [p.model_dump() for p in problems]})
    errors = validate(course)
    if errors:
        raise SystemExit("курс не прошёл проверку:\n" + "\n".join(errors))
    return course


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else COURSES / "math8.json"
    course = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(course.model_dump(mode="json"), ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(f"{out}: уроков {len(course.lessons)}, тем {len(course.topics)}, задач {len(course.problems)}")


if __name__ == "__main__":
    main()
