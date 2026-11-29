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


# ── урок 4: степени ──────────────────────────────────────────────────────────────────────────────────────────────
SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def sup(k: int) -> str:
    return str(k).translate(SUP)


def mono(c: int, var: str, k: int, first: bool = True) -> str:
    """Одночлен c·var^k: 3x², −x, + 5a³."""
    body = (var + (sup(k) if k > 1 else "")) if k else ""
    coef = str(abs(c)) if (abs(c) != 1 or not body) else ""
    sign = ("−" if c < 0 else "") if first else (" − " if c < 0 else " + ")
    return sign + coef + body


def lin(a: int, b: int, var: str = "x") -> str:
    """ax + b по-учебному: 5x + 3, −x − 7, 4."""
    if a == 0:
        return n(b)
    s = mono(a, var, 1)
    return s + (f" + {b}" if b > 0 else f" − {-b}" if b < 0 else "")


def gen_l4_power_value(rng):
    form = rng.randrange(5)
    if form == 0:
        b, k = rng.randint(2, 10), rng.randint(2, 3)
        return f"Вычисли: {b}{sup(k)}", num_answer(b ** k), f"{b}**{k}"
    if form == 1:
        b, k = rng.randint(2, 3), rng.randint(4, 6)
        return f"Вычисли: {b}{sup(k)}", num_answer(b ** k), f"{b}**{k}"
    if form == 2:
        b, k = rng.randint(1, 5), rng.randint(2, 4)
        return f"Вычисли: (−{b}){sup(k)}", num_answer((-b) ** k), f"(-{b})**{k}"
    if form == 3:
        d, k = rng.randint(2, 5), rng.randint(2, 3)
        return f"Вычисли: (1/{d}){sup(k)}", num_answer(Fraction(1, d ** k)), f"(1/{d})**{k}"
    b = rng.randint(2, 6)
    return f"Вычисли: −{b}²", num_answer(-(b ** 2)), f"-({b}**2)"


def gen_l4_power_rules(rng):
    var = rng.choice(VARS)
    form = rng.randrange(3)
    if form == 0:
        m, k = rng.randint(1, 8), rng.randint(1, 8)
        if m + k > 10 or m == k == 1:
            return None
        text, calc = f"{var}{sup(m) if m > 1 else ''} · {var}{sup(k) if k > 1 else ''}", f"{var}**{m}*{var}**{k}"
    elif form == 1:
        m, k = rng.randint(3, 10), rng.randint(1, 8)
        if k >= m:
            return None
        text, calc = f"{var}{sup(m)} : {var}{sup(k) if k > 1 else ''}", f"{var}**{m}/{var}**{k}"
    else:
        m, k = rng.randint(2, 5), rng.randint(2, 5)
        if m * k > 10:
            return None
        text, calc = f"({var}{sup(m)}){sup(k)}", f"({var}**{m})**{k}"
    return f"Запиши в виде степени: {text}", expr_answer(calc, var), calc


def gen_l4_power_calc(rng):
    form = rng.randrange(4)
    a, b = rng.randint(2, 6), rng.randint(2, 6)
    k, m = rng.randint(2, 3), rng.randint(2, 3)
    if form == 0:
        return f"Вычисли: {a}{sup(k)} + {b}{sup(m)}", num_answer(a ** k + b ** m), f"{a}**{k}+{b}**{m}"
    if form == 1:
        c, d = rng.randint(2, 9), rng.randint(2, 9)
        return f"Вычисли: {a}² − {c} × {d}", num_answer(a ** 2 - c * d), f"{a}**2-{c}*{d}"
    if form == 2:
        return f"Вычисли: ({a} + {b})²", num_answer((a + b) ** 2), f"({a}+{b})**2"
    e, c = rng.randint(2, 7), rng.randint(2, 15)
    return f"Вычисли: (−1){sup(e)} × {c}", num_answer((-1) ** e * c), f"(-1)**{e}*{c}"


# ── урок 5: одночлены и многочлены ───────────────────────────────────────────────────────────────────────────────
def gen_l5_mono_mul(rng):
    var = rng.choice(VARS)
    c1, c2 = nz(rng, -6, 9, (0,)), nz(rng, -6, 9, (0,))
    k1, k2 = rng.randint(1, 3), rng.randint(1, 3)
    if c1 < 0 and c2 < 0:
        return None
    right = mono(c2, var, k2)
    text = f"{mono(c1, var, k1)} · {f'({right})' if c2 < 0 else right}"
    calc = f"({c1})*{var}**{k1}*({c2})*{var}**{k2}"
    return f"Упрости: {text}", expr_answer(calc, var), calc


def gen_l5_poly_mono(rng):
    var = rng.choice(VARS)
    k, a, b = nz(rng, -4, 5, (0,)), rng.randint(1, 3), nz(rng, -9, 9)
    inner = lin(a, b, var)
    outer = mono(k, var, 1)
    calc = f"({k})*{var}*(({a})*{var}+({b}))"
    return f"Раскрой скобки: {outer}({inner})", expr_answer(calc, var), calc


def gen_l5_square(rng):
    var = rng.choice(VARS)
    a, b = rng.choice([1, 1, 1, 2, 3]), rng.randint(1, 9)
    sign = rng.choice(["+", "−"])
    inner = f"{'' if a == 1 else a}{var} {sign} {b}"
    calc = f"(({a})*{var}{'+' if sign == '+' else '-'}{b})**2"
    return f"Раскрой скобки по формуле: ({inner})²", expr_answer(calc, var), calc


def gen_l5_diff_squares(rng):
    var = rng.choice(VARS)
    a, b = rng.choice([1, 1, 2, 3]), rng.randint(1, 12)
    first = f"{'' if a == 1 else a}{var}"
    calc = f"({a}*{var}-{b})*({a}*{var}+{b})"
    if rng.random() < 0.5:
        text = f"({first} − {b})({first} + {b})"
    else:
        text = f"({first} + {b})({first} − {b})"
    return f"Упрости по формуле: {text}", expr_answer(calc, var), calc


# ── урок 6: линейные уравнения ───────────────────────────────────────────────────────────────────────────────────
def gen_l6_simple(rng):
    x = nz(rng, -9, 12)
    form = rng.randrange(4)
    if form == 0:
        a = nz(rng, -15, 15)
        return f"Реши уравнение: x {'+' if a > 0 else '−'} {abs(a)} = {n(x + a)}", num_answer(x), f"{x + a}-({a})"
    if form == 1:
        a = nz(rng, -9, 9, (0, 1))
        return f"Реши уравнение: {mono(a, 'x', 1)} = {n(a * x)}", num_answer(x), f"({a * x})/({a})"
    if form == 2:
        a, b = nz(rng, -9, 9, (0, 1)), nz(rng, -20, 20)
        return f"Реши уравнение: {lin(a, b)} = {n(a * x + b)}", num_answer(x), f"({a * x + b}-({b}))/({a})"
    a, c = rng.randint(2, 9), nz(rng, -20, 20)
    if c % a == 0:
        return None
    return f"Реши уравнение: {a}x = {n(c)}", num_answer(Fraction(c, a)), f"({c})/({a})"


def gen_l6_both_sides(rng):
    x = nz(rng, -8, 10)
    a, c = nz(rng, -9, 9), nz(rng, -9, 9)
    if a == c:
        return None
    b = nz(rng, -20, 20)
    d = a * x + b - c * x
    return f"Реши уравнение: {lin(a, b)} = {lin(c, d)}", num_answer(x), f"(({d})-({b}))/(({a})-({c}))"


def gen_l6_brackets(rng):
    x = nz(rng, -8, 10)
    k, b = nz(rng, -6, 7, (0, 1)), nz(rng, -9, 9)
    form = rng.randrange(2)
    left = f"{k}({lin(1, b)})" if k > 0 else f"−{-k}({lin(1, b)})"
    if form == 0:
        c = k * (x + b)
        return f"Реши уравнение: {left} = {n(c)}", num_answer(x), f"({c})/({k})-({b})"
    m = nz(rng, -5, 5)
    if m == k:
        return None
    d = k * (x + b) - m * x
    return f"Реши уравнение: {left} = {lin(m, d)}", num_answer(x), f"(({d})-({k}*{b}))/(({k})-({m}))"


NO_ROOTS = ["нет корней", "корней нет", "нет решений", "решений нет", "∅"]
ANY_X = ["любое число", "любое", "x любое", "х любое", "бесконечно много корней", "бесконечно много"]


def gen_l6_special(rng):
    a, b = nz(rng, -9, 9), nz(rng, -15, 15)
    form = rng.randrange(4)
    hint = " Если корней нет — напиши «нет корней», если подходит любое x — «любое число»."
    if form == 0:
        d = nz(rng, -15, 15)
        if d == b:
            return None
        return (f"Реши уравнение: {lin(a, b)} = {lin(a, d)}.{hint}",
                {"kind": "word", "value": "нет корней", "words": NO_ROOTS}, "")
    if form == 1:
        k = nz(rng, -6, 7, (0, 1))
        left = f"{k}({lin(1, b)})" if k > 0 else f"−{-k}({lin(1, b)})"
        return (f"Реши уравнение: {left} = {lin(k, k * b)}.{hint}",
                {"kind": "word", "value": "любое число", "words": ANY_X}, "")
    if form == 2:
        k = nz(rng, -6, 7, (0, 1))
        d = nz(rng, -15, 15)
        if d == k * b:
            return None
        left = f"{k}({lin(1, b)})" if k > 0 else f"−{-k}({lin(1, b)})"
        return (f"Реши уравнение: {left} = {lin(k, d)}.{hint}",
                {"kind": "word", "value": "нет корней", "words": NO_ROOTS}, "")
    c = rng.randint(2, 9)
    if a == c:
        return None
    return (f"Реши уравнение: {lin(a, b)} − {lin(c, 0)} = {lin(a - c, b)}.{hint}",
            {"kind": "word", "value": "любое число", "words": ANY_X}, "")


# ── урок 7: текстовые задачи ─────────────────────────────────────────────────────────────────────────────────────
MOVERS = [("Велосипедист", 10, 20), ("Автобус", 40, 70), ("Поезд", 60, 120), ("Пешеход", 3, 6), ("Катер", 15, 35),
          ("Автомобиль", 50, 100)]


def gen_l7_motion(rng):
    who, lo, hi = rng.choice(MOVERS)
    v, t = rng.randint(lo, hi), rng.randint(2, 6)
    form = rng.randrange(3)
    if form == 0:
        return (f"{who} едет со скоростью {v} км/ч. Какое расстояние он проедет за {t} ч?",
                num_answer(v * t, ["км", "километров", "километра"]), f"{v}*{t}")
    if form == 1:
        return (f"{who} проехал {v * t} км за {t} ч. С какой скоростью он ехал?",
                num_answer(v, ["км/ч", "км в час"]), f"{v * t}/{t}")
    return (f"{who} едет со скоростью {v} км/ч. За сколько часов он проедет {v * t} км?",
            num_answer(t, ["ч", "часа", "часов", "час"]), f"{v * t}/{v}")


ITEMS = [("тетрадь", "тетради", "тетрадей"), ("ручка", "ручки", "ручек"), ("булочка", "булочки", "булочек"),
         ("карандаш", "карандаша", "карандашей"), ("блокнот", "блокнота", "блокнотов")]
RUB = ["рублей", "рубля", "рубль", "руб", "р"]


def gen_l7_price(rng):
    one, few, many = rng.choice(ITEMS)
    price, qty = rng.randint(5, 90), rng.randint(2, 9)
    word = few if qty < 5 else many
    form = rng.randrange(3)
    if form == 0:
        return (f"Одна {one} стоит {price} рублей. Сколько стоят {qty} {word}?" if one in ("тетрадь", "ручка", "булочка")
                else f"Один {one} стоит {price} рублей. Сколько стоят {qty} {word}?",
                num_answer(price * qty, RUB), f"{price}*{qty}")
    if form == 1:
        return (f"За {qty} {word} заплатили {price * qty} рублей. Сколько стоит одна штука?",
                num_answer(price, RUB), f"{price * qty}/{qty}")
    extra = rng.randint(20, 150)
    return (f"Купили {qty} {word} по {price} рублей и альбом за {extra} рублей. Сколько заплатили за всю покупку?",
            num_answer(price * qty + extra, RUB), f"{price}*{qty}+{extra}")


def gen_l7_equation(rng):
    x = rng.randint(2, 30)
    form = rng.randrange(3)
    if form == 0:
        a, b = rng.randint(2, 9), rng.randint(1, 30)
        return (f"Задумали число, умножили его на {a} и прибавили {b}. Получилось {a * x + b}. Какое число задумали?",
                num_answer(x), f"({a * x + b}-{b})/{a}")
    if form == 1:
        d = rng.randint(1, 15)
        return (f"У Коли на {d} марок больше, чем у Пети. Вместе у них {2 * x + d} марок. Сколько марок у Пети?",
                num_answer(x, ["марок", "марки", "марка"]), f"({2 * x + d}-{d})/2")
    k = rng.randint(2, 5)
    return (f"В первой коробке в {k} {'раза' if k < 5 else 'раз'} больше карандашей, чем во второй. Всего в двух коробках {(k + 1) * x} "
            f"карандашей. Сколько карандашей во второй коробке?",
            num_answer(x, ["карандашей", "карандаша", "карандаш"]), f"{(k + 1) * x}/({k}+1)")


# ── урок 8: координаты и функции ─────────────────────────────────────────────────────────────────────────────────
def _side(v: int, pos: str, neg: str) -> str:
    return f"на {abs(v)} {'единицу' if abs(v) == 1 else 'единицы' if abs(v) < 5 else 'единиц'} {pos if v > 0 else neg}"


def gen_l8_coords(rng):
    x, y = nz(rng, -8, 8), nz(rng, -8, 8)
    if rng.random() < 0.6:
        text = (f"Точка A находится {_side(x, 'правее', 'левее')} начала координат и {_side(y, 'выше', 'ниже')}. "
                f"Запиши её координаты.")
        return text, {"kind": "tuple", "value": f"{x};{y}"}, f"({x}, {y})"
    dx, dy = nz(rng, -5, 5), nz(rng, -5, 5)
    text = (f"Точку A({n(x)}; {n(y)}) сдвинули {_side(dx, 'вправо', 'влево')} и {_side(dy, 'вверх', 'вниз')}. "
            f"Запиши новые координаты точки.")
    return text, {"kind": "tuple", "value": f"{x + dx};{y + dy}"}, f"({x}+({dx}), {y}+({dy}))"


QUADRANTS = {1: ["1", "i", "первая", "первой", "в первой", "первая четверть", "в первой четверти"],
             2: ["2", "ii", "вторая", "второй", "во второй", "вторая четверть", "во второй четверти"],
             3: ["3", "iii", "третья", "третьей", "в третьей", "третья четверть", "в третьей четверти"],
             4: ["4", "iv", "четвёртая", "четвертая", "четвёртой", "четвертой", "в четвёртой", "в четвертой",
                 "четвёртая четверть", "в четвёртой четверти"]}


def gen_l8_quadrant(rng):
    x, y = nz(rng, -12, 12), nz(rng, -12, 12)
    q = 1 if x > 0 and y > 0 else 2 if x < 0 < y else 3 if x < 0 and y < 0 else 4
    return (f"В какой координатной четверти лежит точка ({n(x)}; {n(y)})? Ответ — номер четверти.",
            {"kind": "word", "value": str(q), "words": QUADRANTS[q]}, "")


def gen_l8_func_value(rng):
    k, b, x = nz(rng, -6, 6), nz(rng, -10, 10), nz(rng, -6, 6)
    return (f"Функция задана формулой y = {lin(k, b)}. Найди y при x = {n(x)}.", num_answer(k * x + b),
            f"({k})*({x})+({b})")


def gen_l8_func_point(rng):
    k, b, x = nz(rng, -5, 5), nz(rng, -9, 9), nz(rng, -5, 5)
    y = k * x + b
    on = rng.random() < 0.5
    if not on:
        y += nz(rng, -3, 3)
    return (f"Принадлежит ли точка ({n(x)}; {n(y)}) графику функции y = {lin(k, b)}? Ответь «да» или «нет».",
            {"kind": "word", "value": "да" if on else "нет", "words": ["да"] if on else ["нет"]}, "")


# ── урок 10: треугольники ────────────────────────────────────────────────────────────────────────────────────────
def tri(alpha: float, beta: float, base: float = 5) -> dict:
    """Треугольник ABC с углами alpha при A и beta при B, AB = base."""
    side = base * math.sin(math.radians(beta)) / math.sin(math.radians(alpha + beta))
    return {"A": [0, 0], "B": [base, 0], "C": pt(side, alpha)}


def tri_fig(alpha, beta, labels: tuple[str, str, str], right_at: str = "") -> dict:
    pts = tri(alpha, beta)
    names = ("A", "B", "C")
    rays = {"A": ("B", "C"), "B": ("C", "A"), "C": ("A", "B")}
    return {"points": pts, "segments": [["A", "B"], ["B", "C"], ["C", "A"]],
            "angles": [{"at": v, "a": rays[v][0], "b": rays[v][1], "label": lab, "right": v == right_at}
                       for v, lab in zip(names, labels) if lab or v == right_at]}


def gen_l10_angle_sum(rng):
    a, b = rng.randint(3, 25) * 5, rng.randint(3, 25) * 5
    if a + b >= 170:
        return None
    return (f"В треугольнике ABC ∠A = {a}°, ∠B = {b}°. Найди ∠C.", num_answer(180 - a - b, DEG_UNITS),
            f"180-{a}-{b}", tri_fig(a, b, (f"{a}°", f"{b}°", "?")))


def gen_l10_isosceles(rng):
    if rng.random() < 0.5:
        v = rng.randint(2, 15) * 10
        base = (180 - v) / 2
        return (f"В равнобедренном треугольнике угол при вершине (между боковыми сторонами) равен {v}°. "
                f"Найди угол при основании.", num_answer(Fraction(180 - v, 2), DEG_UNITS), f"(180-{v})/2",
                tri_fig(base, base, ("?", "", f"{v}°")))
    b = rng.randint(4, 17) * 5
    return (f"В равнобедренном треугольнике угол при основании равен {b}°. Найди угол при вершине.",
            num_answer(180 - 2 * b, DEG_UNITS), f"180-2*{b}", tri_fig(b, b, (f"{b}°", f"{b}°", "?")))


def gen_l10_right(rng):
    a = rng.randint(10, 80)
    if a == 45:
        return None
    return (f"В прямоугольном треугольнике один из острых углов равен {a}°. Найди второй острый угол.",
            num_answer(90 - a, DEG_UNITS), f"90-{a}", tri_fig(90, a, ("", f"{a}°", "?"), right_at="A"))


CM = ["см", "сантиметров", "сантиметра"]


def gen_l10_perimeter(rng):
    form = rng.randrange(4)
    if form == 0:
        a, b = rng.randint(3, 15), rng.randint(3, 15)
        c = rng.randint(abs(a - b) + 1, a + b - 1)
        return f"Стороны треугольника равны {a} см, {b} см и {c} см. Найди его периметр.", num_answer(a + b + c, CM), f"{a}+{b}+{c}"
    if form == 1:
        base, side = rng.randint(2, 14), rng.randint(2, 14)
        if 2 * side <= base:
            return None
        return (f"Основание равнобедренного треугольника {base} см, боковая сторона {side} см. Найди периметр.",
                num_answer(base + 2 * side, CM), f"{base}+2*{side}")
    if form == 2:
        base, side = rng.randint(2, 14), rng.randint(2, 14)
        if 2 * side <= base:
            return None
        return (f"Периметр равнобедренного треугольника {base + 2 * side} см, основание {base} см. "
                f"Найди боковую сторону.", num_answer(side, CM), f"({base + 2 * side}-{base})/2")
    a = rng.randint(2, 25)
    return (f"Периметр равностороннего треугольника {3 * a} см. Найди длину его стороны.", num_answer(a, CM), f"{3 * a}/3")


# ── урок 11: признаки равенства ──────────────────────────────────────────────────────────────────────────────────
CRITERIA = ["по двум сторонам и углу между ними", "по стороне и двум прилежащим к ней углам", "по трём сторонам"]
NAMES = [("ABC", "MNK"), ("ABC", "DEF"), ("KLM", "PRS"), ("ABC", "A₁B₁C₁"), ("DEF", "MNP"), ("XYZ", "KLM")]


def _v(name: str, i: int) -> str:
    """i-я вершина: A, B, C или A₁, B₁, C₁."""
    return name[2 * i: 2 * i + 2] if "₁" in name else name[i]


def gen_l11_criteria(rng):
    t1, t2 = rng.choice(NAMES)
    crit = rng.randrange(3)
    i = rng.randrange(3)
    j, k = (i + 1) % 3, (i + 2) % 3
    s = lambda t, p, q: _v(t, p) + _v(t, q)  # noqa: E731
    if crit == 0:
        facts = [f"{s(t1, i, j)} = {s(t2, i, j)}", f"{s(t1, i, k)} = {s(t2, i, k)}", f"∠{_v(t1, i)} = ∠{_v(t2, i)}"]
    elif crit == 1:
        facts = [f"{s(t1, i, j)} = {s(t2, i, j)}", f"∠{_v(t1, i)} = ∠{_v(t2, i)}", f"∠{_v(t1, j)} = ∠{_v(t2, j)}"]
    else:
        facts = [f"{s(t1, 0, 1)} = {s(t2, 0, 1)}", f"{s(t1, 1, 2)} = {s(t2, 1, 2)}", f"{s(t1, 0, 2)} = {s(t2, 0, 2)}"]
    rng.shuffle(facts)
    text = f"В треугольниках {t1} и {t2} известно: {', '.join(facts)}. По какому признаку они равны?"
    return text, {"kind": "choice", "value": "АБВ"[crit], "choices": CRITERIA}, ""


def gen_l11_corresponding(rng):
    t1, t2 = rng.choice(NAMES)
    i, j = rng.sample(range(3), 2)
    if rng.random() < 0.5:
        length = rng.randint(3, 25)
        return (f"△{t1} = △{t2}, {_v(t1, i)}{_v(t1, j)} = {length} см. Найди {_v(t2, i)}{_v(t2, j)}.",
                num_answer(length, CM), f"{length}")
    ang = rng.randint(4, 30) * 5
    return (f"△{t1} = △{t2}, ∠{_v(t1, i)} = {ang}°. Найди ∠{_v(t2, i)}.", num_answer(ang, DEG_UNITS), f"{ang}")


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
                   encoding="utf-8", newline="\n")
    print(f"{out}: уроков {len(course.lessons)}, тем {len(course.topics)}, задач {len(course.problems)}")


if __name__ == "__main__":
    main()
