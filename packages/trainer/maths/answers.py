"""Сверка ответа ученика с правильным — программой, не моделью.

Ввод ученика в sympy попадает только после белого списка: parse_expr выполняет код, поэтому разрешены лишь цифры,
буквы-переменные задачи и знаки действий; длина, число цифр и показатель степени ограничены — сверка всегда
короткая (никаких 9^9^9).
"""
import re
from dataclasses import dataclass
from typing import Literal

import sympy
from pydantic import BaseModel
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

MAX_INPUT = 100
MAX_DIGITS = 15
MAX_POWER = 10
LETTERS = "АБВГДЕ"
UNCLEAR_HINT = "Не понял ответ — запиши его иначе, например 5/6, −2,5 или 3a − 12."
FORM_HINT = "Ответ верный по смыслу, но упрости до конца: раскрой скобки и приведи подобные."
_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_GLOBALS = {"Integer": sympy.Integer, "Rational": sympy.Rational, "Float": sympy.Float, "Symbol": sympy.Symbol}


class Answer(BaseModel):
    kind: Literal["number", "expr", "choice", "word", "tuple"]
    value: str
    vars: list[str] = []
    form: Literal["any", "expanded"] = "any"
    choices: list[str] = []
    words: list[str] = []
    units: list[str] = []
    ordered: bool = True


@dataclass(frozen=True)
class Verdict:
    status: Literal["right", "wrong", "unclear", "form"]
    hint: str = ""


_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_CYR = str.maketrans("асеорхукм", "aceopxykm")  # русские буквы, похожие на латинские: ученик пишет «х» вместо «x»


def _norm(s: str) -> str:
    s = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "^" + m[0].translate(_SUP), s.strip())
    for a, b in (("−", "-"), ("–", "-"), ("—", "-"), ("×", "*"), ("·", "*"), (":", "/"), ("**", "^")):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s)


def _word(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower().replace("ё", "е")).strip(" .!")


_MIXED = re.compile(r"^(-?)(\d{1,15}) (\d{1,15})/(\d{1,15})$")
_NUMBER = re.compile(r"^[-+]?\d{1,15}(\.\d{1,15})?(/\d{1,15}(\.\d{1,15})?)?$")


def parse_number(s: str) -> sympy.Rational | None:
    """Число в школьной записи: 5, −2,5, 3/4, 1 1/2. Иное — None."""
    s = _norm(s).rstrip("°").strip().replace(",", ".").replace(" /", "/").replace("/ ", "/")
    m = _MIXED.match(s)
    if m:
        whole = sympy.Integer(m[2]) + sympy.Rational(int(m[3]), int(m[4])) if int(m[4]) else None
        return None if whole is None else (-whole if m[1] else whole)
    s = s.replace(" ", "")
    if not _NUMBER.match(s):
        return None
    num, _, den = s.partition("/")
    value = sympy.Rational(num)
    if den:
        if sympy.Rational(den) == 0:
            return None
        value /= sympy.Rational(den)
    return value


_LAT_UNIT = str.maketrans("aceopxykmthb", "асеорхукмтнв")  # «м/c» с латинской c — та же единица
_NUM_TAIL = re.compile(r"^([-+]?\d(?:[\d.,/ ]*\d)?)\s*(\D.*)?$")


def _unit_key(s: str) -> str:
    return re.sub(r"[\s.]", "", s.lower().replace("ё", "е")).translate(_LAT_UNIT)


class ForeignUnit(Exception):
    """После числа — единица не из задачи («500 г», когда ответ нужен в кг)."""


def _strip_units(raw: str, units: list[str]) -> str:
    s = re.sub(r"^\s*[a-zа-яё]\s*=\s*", "", _norm(raw), flags=re.IGNORECASE)
    m = _NUM_TAIL.match(s.strip())
    if m is None or not m[2]:
        return s
    if _unit_key(m[2]) in {_unit_key(u) for u in units + ["°"]}:
        return m[1]
    if units and re.search(r"[a-zа-яё]", m[2], flags=re.IGNORECASE):
        raise ForeignUnit(m[2].strip())
    return s


def _safe_expr(raw: str, variables: list[str]) -> sympy.Expr | None:
    """Выражение ученика или None, если ввод вне белого списка или слишком тяжёлый."""
    s = _norm(raw).replace(",", ".").translate(_CYR)
    if not s or len(s) > MAX_INPUT:
        return None
    allowed = "".join(re.escape(v) for v in variables)
    if not re.fullmatch(rf"[0-9{allowed}+\-*/^(). ]+", s):
        return None
    if any(len(d) > MAX_DIGITS for d in re.findall(r"\d+", s)):
        return None
    if re.search(r"\)\s*\^", s):  # степень скобки складывает показатели: (9^10)^10 = 9^100 — так не считаем
        return None
    for m in re.finditer(r"\^", s):  # показатель — только целое число до MAX_POWER, без «^(…)» и «^^»
        tail = re.match(r"\s*(\d+)(?!\s*[\^.\d])", s[m.end():])
        if not tail or int(tail[1]) > MAX_POWER:
            return None
    try:
        expr = parse_expr(s, local_dict={v: sympy.Symbol(v) for v in variables}, global_dict=dict(_GLOBALS),
                          transformations=_TRANSFORMS)
    except Exception:  # noqa: BLE001 — любой неразборчивый ввод
        return None
    if not isinstance(expr, sympy.Expr) or expr.has(sympy.zoo, sympy.nan, sympy.oo, -sympy.oo):
        return None
    return sympy.nsimplify(expr, rational=True)


def _not_simplified(raw: str, want: sympy.Expr, variables: list[str]) -> bool:
    """Запись не доведена до конца: скобки, подобные не приведены, в слагаемом два числа («3x·4x»), буква дважды
    («a³·a⁴») или деление там, где ответ без дробей."""
    s = _norm(raw).replace(" ", "").translate(_CYR)
    if "(" in s:
        return True
    terms = [t for t in re.split(r"[+-]", s) if t]
    if len(terms) > len(sympy.Add.make_args(sympy.expand(want))):
        return True
    fractional = any(not c.is_integer for c in sympy.Poly(sympy.expand(want), *[sympy.Symbol(v) for v in variables]
                                                           ).coeffs()) if variables else False
    for t in terms:
        if "/" in t and not fractional:
            return True
        if len(re.findall(r"(?<!\^)\d+", t)) > 1 or any(t.count(v) > 1 for v in variables):
            return True
    return False


def _check_number(a: Answer, raw: str) -> Verdict:
    try:
        stripped = _strip_units(raw, a.units)
    except ForeignUnit as e:  # не «неверно»: число может быть верным в других единицах — просим перевести
        return Verdict("unclear", f"Ответ нужен в единицах «{a.units[0]}», а у тебя — «{e}»: переведи в "
                                  f"«{a.units[0]}» и запиши число.")
    got, want = parse_number(stripped), parse_number(a.value)
    if got is None:
        return Verdict("unclear", UNCLEAR_HINT)
    return Verdict("right" if got == want else "wrong")


def _check_expr(a: Answer, raw: str) -> Verdict:
    got = _safe_expr(raw, a.vars)
    want = sympy.nsimplify(parse_expr(a.value.replace("^", "**"), local_dict={v: sympy.Symbol(v) for v in a.vars}),
                           rational=True)
    if got is None:
        return Verdict("unclear", UNCLEAR_HINT)
    if sympy.simplify(sympy.expand(got - want)) != 0:
        return Verdict("wrong")
    if a.form == "expanded" and _not_simplified(raw, want, a.vars):
        return Verdict("form", FORM_HINT)
    return Verdict("right")


def _check_choice(a: Answer, raw: str) -> Verdict:
    s = _word(raw).upper().rstrip(")")
    if len(s) == 1 and s in LETTERS:
        return Verdict("right" if s == a.value.upper() else "wrong")
    index = LETTERS.index(a.value.upper())
    right = a.choices[index] if index < len(a.choices) else ""
    got, want = parse_number(raw), parse_number(right)
    if got is not None and want is not None:
        return Verdict("right" if got == want else "wrong")
    if _word(raw) == _word(right):
        return Verdict("right")
    known = [_word(c) for c in a.choices]
    return Verdict("wrong") if _word(raw) in known else Verdict("unclear", "Выбери вариант: напиши букву, например Б.")


def _check_word(a: Answer, raw: str) -> Verdict:
    return Verdict("right" if _word(raw) in {_word(w) for w in a.words + [a.value]} else "wrong")


def _split_tuple(s: str) -> list[str]:
    s = _norm(s).strip("()[]{} ")
    if ";" in s:
        return [p for p in s.split(";")]
    return [p for p in re.split(r",\s+|\s+", s) if p]


def _check_tuple(a: Answer, raw: str) -> Verdict:
    got = [parse_number(p) for p in _split_tuple(raw)]
    want = [parse_number(p) for p in _split_tuple(a.value)]
    if not got or any(g is None for g in got):
        return Verdict("unclear", "Запиши числа через точку с запятой, например (2; −3).")
    if not a.ordered:
        got, want = sorted(got), sorted(want)
    return Verdict("right" if got == want else "wrong")


_CHECKS = {"number": _check_number, "expr": _check_expr, "choice": _check_choice, "word": _check_word,
           "tuple": _check_tuple}


def check(answer: Answer, raw: str) -> Verdict:
    if not raw or len(raw) > 4 * MAX_INPUT:
        return Verdict("unclear", UNCLEAR_HINT)
    return _CHECKS[answer.kind](answer, raw)
