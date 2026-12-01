"""Общие помощники генераторов задач курса phys8: запись чисел как в учебнике, ответ-число с единицами, выбор варианта.

Правила для генераторов (parts/genN.py): функция gen_<ключ темы>(rng) возвращает (текст, ответ, calc) или
(текст, ответ, calc, чертёж) либо None (условие не подошло — генератор вызовут снова). calc — выражение sympy,
из которого программа пересчитывает ответ (у выбора варианта calc пустой). Числа подбирать так, чтобы ответ
был конечной десятичной дробью (не 1/3), а g = 10 Н/кг.
"""
from decimal import Decimal
from fractions import Fraction

LETTERS = "АБВГДЕ"


def n(x) -> str:
    """Число как в учебнике: запятая, знак «−», без лишних нулей (2,50 → 2,5; 3,0 → 3)."""
    if isinstance(x, Fraction):
        if x.denominator == 1:
            x = x.numerator
        else:
            x = Decimal(x.numerator) / Decimal(x.denominator)
    if isinstance(x, float):
        x = Decimal(repr(x))
    if isinstance(x, Decimal):
        x = x.normalize()
        text = format(abs(x), "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return ("−" if x < 0 else "") + text.replace(".", ",")
    return ("−" if x < 0 else "") + str(abs(x))


def d(x) -> Decimal:
    """Точное десятичное из int/str/Fraction (без ошибок float)."""
    if isinstance(x, Fraction):
        return Decimal(x.numerator) / Decimal(x.denominator)
    return Decimal(str(x))


def num(x, units: list[str]) -> dict:
    """Ответ-число в единицах задачи. units — как ученик может их записать: первая — главная («м/с»), дальше
    синонимы («м/с», «метров в секунду»). Ответ без единиц тоже засчитывается."""
    value = n(x).replace("−", "-")
    return {"kind": "number", "value": value, "units": list(units)}


def choice(rng, right: str, wrong: list[str]) -> dict:
    """Вопрос с выбором (2–6 вариантов, перемешаны). Варианты панель показывает сама — в текст их не писать.
    calc у такой задачи пустой."""
    options = [right] + [w for w in dict.fromkeys(wrong) if w != right]
    rng.shuffle(options)
    return {"kind": "choice", "value": LETTERS[options.index(right)], "choices": options}


def word(right: str, synonyms: list[str] | None = None) -> dict:
    """Ответ одним словом (регистр и «ё» не важны)."""
    return {"kind": "word", "value": right, "words": list(synonyms or [])}
