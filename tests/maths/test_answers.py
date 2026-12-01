import time

import pytest
from trainer.maths.answers import Answer, check, parse_number


@pytest.mark.parametrize("raw", ["3/2", "1,5", "1.5", "1 1/2", " 1,50 "])
def test_number_forms_are_equal(raw):
    assert check(Answer(kind="number", value="3/2"), raw).status == "right"


def test_number_minus_signs():
    assert check(Answer(kind="number", value="-13"), "−13").status == "right"


def test_number_units_and_degrees():
    a = Answer(kind="number", value="120", units=["°", "градусов"])
    assert check(a, "120°").status == "right"
    assert check(a, "120 градусов").status == "right"


def test_number_wrong():
    assert check(Answer(kind="number", value="-5"), "5").status == "wrong"


def test_number_garbage_is_unclear():
    assert check(Answer(kind="number", value="5"), "пять").status == "unclear"


def test_expr_equivalent():
    assert check(Answer(kind="expr", value="7-x", vars=["x"]), "−x + 7").status == "right"


def test_expr_implicit_mult():
    assert check(Answer(kind="expr", value="3*a-12", vars=["a"]), "3a − 12").status == "right"


def test_expr_wrong():
    assert check(Answer(kind="expr", value="3*a-12", vars=["a"]), "3a − 4").status == "wrong"


def test_expr_expanded_rejects_brackets():
    a = Answer(kind="expr", value="3*a-12", vars=["a"], form="expanded")
    assert check(a, "3(a-4)").status == "form"
    assert check(a, "3a-4a+a-12+3a").status == "form"  # подобные не приведены
    assert check(a, "-12 + 3a").status == "right"


def test_expr_unknown_variable_is_unclear():
    assert check(Answer(kind="expr", value="x+1", vars=["x"]), "y+1").status == "unclear"


def test_choice_letter_or_text():
    a = Answer(kind="choice", value="Б", choices=["−7", "−3", "−10", "−12"])
    assert check(a, "б").status == "right"
    assert check(a, "-3").status == "right"
    assert check(a, "А").status == "wrong"


def test_word_normalized():
    assert check(Answer(kind="word", value="острый", words=["острый"]), " Острый ").status == "right"


def test_word_yo_and_synonyms():
    a = Answer(kind="word", value="нет решений", words=["нет решений", "нет корней"])
    assert check(a, "НЕТ КОРНЕЙ").status == "right"
    assert check(Answer(kind="word", value="ещё", words=["ещё"]), "еще").status == "right"


def test_tuple_point():
    assert check(Answer(kind="tuple", value="2;-3"), "(2; −3)").status == "right"


def test_tuple_point_order_matters():
    assert check(Answer(kind="tuple", value="2;-3"), "(-3; 2)").status == "wrong"


def test_tuple_roots_any_order():
    assert check(Answer(kind="tuple", value="2;-3", ordered=False), "-3; 2").status == "right"


def test_tuple_with_fraction_commas():
    assert check(Answer(kind="tuple", value="1/2;3"), "(0,5; 3)").status == "right"


@pytest.mark.parametrize("raw", ["2**99999999", "9^9^9", "x^100", "__import__('os')", "x" * 5000, "", "1/0",
                                 "lambda: 1", "x.__class__"])
def test_hostile_input_is_unclear_fast(raw):
    t = time.monotonic()
    assert check(Answer(kind="expr", value="x", vars=["x"]), raw).status == "unclear"
    assert time.monotonic() - t < 2


def test_hostile_number_input():
    assert check(Answer(kind="number", value="1"), "9^9^9").status == "unclear"


def test_hints():
    assert "упрости" in check(Answer(kind="expr", value="3*a", vars=["a"], form="expanded"), "a+a+a").hint
    assert check(Answer(kind="number", value="1"), "абв").hint


def test_parse_number():
    assert parse_number("1,25") == parse_number("5/4")
    assert parse_number("abc") is None


def test_superscript_powers():
    assert check(Answer(kind="expr", value="a^7", vars=["a"]), "a⁷").status == "right"
    assert check(Answer(kind="expr", value="x^2+6*x+9", vars=["x"], form="expanded"), "x²+6x+9").status == "right"


def test_equation_style_number():
    assert check(Answer(kind="number", value="5"), "x = 5").status == "right"
    assert check(Answer(kind="number", value="-2"), "х=−2").status == "right"  # русская «х»


def test_expr_expanded_rejects_unmultiplied():
    a = Answer(kind="expr", value="12*x^2", vars=["x"], form="expanded")
    assert check(a, "3x*4x").status == "form"
    assert check(a, "12x²").status == "right"
    p = Answer(kind="expr", value="a^7", vars=["a"], form="expanded")
    assert check(p, "a^3*a^4").status == "form"
    assert check(p, "a³a⁴").status == "form"
    assert check(p, "a^7").status == "right"
    assert check(Answer(kind="expr", value="2*x", vars=["x"], form="expanded"), "4x/2").status == "form"


@pytest.mark.parametrize("raw", ["(9^10)^10", "(((9^10)^10)^10)^10", "((x^10)^10)^10", "(x+1)^10^10"])
def test_stacked_powers_are_unclear_fast(raw):
    t = time.monotonic()
    assert check(Answer(kind="expr", value="x", vars=["x"]), raw).status == "unclear"
    assert time.monotonic() - t < 1


def test_builtin_names_are_not_reachable():
    # даже если буквы переменных складываются в имя встроенной функции — это произведение букв, не вызов
    a = Answer(kind="expr", value="p*o*w", vars=["p", "o", "w"])
    assert check(a, "pow").status == "right"
    assert check(a, "pow(9,9)").status in ("wrong", "unclear")


SPEED = Answer(kind="number", value="12", units=["м/с", "метров в секунду"])


@pytest.mark.parametrize("raw", ["12", "12 м/с", "12м/с", "12 м / с", "12 М/С", "v = 12 м/с", "12 метров в секунду",
                                 "12 м/c"])
def test_physics_answer_with_units_is_accepted(raw):
    assert check(SPEED, raw).status == "right"


def test_wrong_number_with_right_units_is_wrong():
    assert check(SPEED, "15 м/с").status == "wrong"


@pytest.mark.parametrize("raw,unit", [("500 г", "кг"), ("43,2 км/ч", "м/с")])
def test_answer_in_other_units_asks_to_convert_and_is_not_counted(raw, unit):
    a = Answer(kind="number", value="0,5", units=["кг"]) if unit == "кг" else SPEED
    verdict = check(a, raw)
    assert verdict.status == "unclear" and unit in verdict.hint and "перевед" in verdict.hint


def test_negative_optical_power():
    assert check(Answer(kind="number", value="-2", units=["дптр"]), "−2 дптр").status == "right"


@pytest.mark.parametrize("raw,units", [("5H", ["Н"]), ("220 B", ["В"]), ("5 кн", ["кН"])])
def test_latin_lookalike_unit_letters_are_the_same_unit(raw, units):
    value = raw.split()[0].rstrip("HB") if " " in raw else raw.rstrip("H")
    assert check(Answer(kind="number", value=value, units=units), raw).status == "right"


def test_foreign_unit_hint_names_the_unit_in_quotes():
    hint = check(Answer(kind="number", value="90", units=["градусов"]), "90 рад").hint
    assert "«градусов»" in hint
