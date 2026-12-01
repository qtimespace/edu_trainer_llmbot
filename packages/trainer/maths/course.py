"""Курс: уроки, мелкие темы (по ним тепловая карта), объяснения с чертежами и банк задач с ответами.

Курс собирается скриптом content/<курс>/build.py в courses/<курс>.json и проверяется validate (тест курса):
ответ каждой задачи совпадает с пересчётом calc — задача с неверным ответом в курс не попадает.
"""
import json
import re
from functools import cache
from pathlib import Path
from typing import Literal

import sympy
from pydantic import BaseModel

from .answers import LETTERS, Answer, check, parse_number

COURSES = Path(__file__).parent / "courses"
MIN_PROBLEMS = 25
FIGURE_MARK = re.compile(r"\[\[figure:([\w-]+)\]\]")


class FigAngle(BaseModel):
    at: str
    a: str
    b: str
    label: str = ""
    right: bool = False


class Figure(BaseModel):
    """Чертёж: координаты точек математические (ось y вверх), панель масштабирует под рамку."""
    points: dict[str, tuple[float, float]]
    segments: list[tuple[str, str]] = []
    labels: dict[str, str] = {}
    angles: list[FigAngle] = []
    show_points: bool = True
    hide: list[str] = []  # точки без подписи (концы осей)


class Problem(BaseModel):
    id: str
    topic: str
    text: str
    answer: Answer
    calc: str = ""
    source: Literal["file", "methodist"] = "methodist"
    figure: Figure | None = None


class Topic(BaseModel):
    key: str
    title: str
    grade: int
    prereqs: list[str] = []
    explanation: str
    figures: dict[str, Figure] = {}


class CourseLesson(BaseModel):
    n: int
    title: str
    part: int = 1
    goal: str = ""
    topics: list[str] = []
    review: bool = False
    final: bool = False
    draft: bool = False


class Course(BaseModel):
    key: str
    title: str
    subject: str = "Математика"  # предмет — раздел уроков, карты и «Моих тем»
    agent: str = "math"  # тьютор курса: math — Математик, phys — Физик
    lessons: list[CourseLesson]
    topics: dict[str, Topic]
    problems: list[Problem]

    def problems_for(self, topic: str) -> list[Problem]:
        return [p for p in self.problems if p.topic == topic]

    def problem(self, problem_id: str) -> Problem | None:
        return self._by_id().get(problem_id)

    def lesson(self, n: int) -> CourseLesson | None:
        return next((lesson for lesson in self.lessons if lesson.n == n), None)

    def part_topics(self, part: int) -> list[str]:
        return [t for lesson in self.lessons if lesson.part == part for t in lesson.topics]

    def pool_topics(self, lesson_ns: list[int]) -> set[str]:
        """Темы уроков и все их опоры (транзитивно); итоговый урок — все темы своей части."""
        todo: list[str] = []
        for n in lesson_ns:
            lesson = self.lesson(n)
            if lesson is not None:
                todo += self.part_topics(lesson.part) if lesson.final else lesson.topics
        seen: set[str] = set()
        while todo:
            key = todo.pop()
            if key in seen or key not in self.topics:
                continue
            seen.add(key)
            todo += self.topics[key].prereqs
        return seen

    def _by_id(self) -> dict[str, Problem]:
        cached = self.__dict__.get("_ids")
        if cached is None:
            cached = {p.id: p for p in self.problems}
            self.__dict__["_ids"] = cached
        return cached


def calc_text(problem: Problem) -> str | None:
    """Ответ, пересчитанный из calc, в виде ввода ученика (None — пересчёта нет)."""
    if not problem.calc:
        return None
    symbols = {v: sympy.Symbol(v) for v in problem.answer.vars}
    value = sympy.sympify(problem.calc, locals=symbols, rational=True)
    if problem.answer.kind == "tuple":
        return "; ".join(str(sympy.nsimplify(v, rational=True)) for v in value)
    if problem.answer.kind == "expr":
        return str(sympy.expand(value))
    return str(sympy.nsimplify(value, rational=True))


def _figure_errors(where: str, fig: Figure) -> list[str]:
    names = set(fig.points)
    used = [n for s in fig.segments for n in s] + [n for a in fig.angles for n in (a.at, a.a, a.b)]
    used += [n for key in fig.labels for n in key] if all(len(k) == 2 for k in fig.labels) else []
    return [f"{where}: на чертеже нет точки {n}" for n in sorted(set(used) - names)]


def _problem_errors(p: Problem, topics: dict[str, Topic]) -> list[str]:
    errors = []
    if p.topic not in topics:
        errors.append(f"{p.id}: нет темы {p.topic}")
    a = p.answer
    if a.kind == "choice":
        if a.value.upper() not in LETTERS[: len(a.choices)]:
            errors.append(f"{p.id}: ответ {a.value} не из вариантов")
    elif a.kind == "number" and parse_number(a.value) is None:
        errors.append(f"{p.id}: ответ {a.value} — не число")
    if a.kind in ("number", "tuple", "word") and check(a, a.value).status != "right":
        errors.append(f"{p.id}: сам ответ {a.value!r} не засчитывается")
    try:
        text = calc_text(p)
    except Exception as e:  # noqa: BLE001
        errors.append(f"{p.id}: calc не считается: {e}")
        text = None
    if text is not None:
        target = a.model_copy(update={"form": "any"})
        if a.kind == "choice":
            index = LETTERS.index(a.value.upper())
            if index < len(a.choices) and parse_number(a.choices[index]) != parse_number(text):
                errors.append(f"{p.id}: вариант {a.value} не равен пересчёту {text}")
        elif check(target, text).status != "right":
            errors.append(f"{p.id}: ответ {a.value!r} не равен пересчёту {text!r}")
    if p.figure is not None:
        errors += _figure_errors(p.id, p.figure)
    return errors


def _cycle(topics: dict[str, Topic]) -> str | None:
    state: dict[str, int] = {}

    def visit(key: str) -> str | None:
        state[key] = 1
        for nxt in topics[key].prereqs:
            if state.get(nxt) == 1:
                return f"{key} → {nxt}"
            if nxt in topics and nxt not in state and (found := visit(nxt)):
                return found
        state[key] = 2
        return None

    for key in topics:
        if key not in state and (found := visit(key)):
            return found
    return None


def validate(course: Course) -> list[str]:
    errors: list[str] = []
    ids = [p.id for p in course.problems]
    errors += [f"повтор id задачи {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for key, topic in course.topics.items():
        if key != topic.key:
            errors.append(f"тема {key}: ключ не совпадает")
        errors += [f"тема {key}: нет опоры {p}" for p in topic.prereqs if p not in course.topics]
        n = len(course.problems_for(key))
        if n < MIN_PROBLEMS:
            errors.append(f"тема {key}: задач {n}, нужно не меньше {MIN_PROBLEMS}")
        for mark in FIGURE_MARK.findall(topic.explanation):
            if mark not in topic.figures:
                errors.append(f"тема {key}: нет чертежа {mark}")
        for name, fig in topic.figures.items():
            errors += _figure_errors(f"тема {key}, чертёж {name}", fig)
    if (loop := _cycle(course.topics)) is not None:
        errors.append(f"опоры по кругу: {loop}")
    for lesson in course.lessons:
        errors += [f"урок {lesson.n}: нет темы {t}" for t in lesson.topics if t not in course.topics]
        if not lesson.topics and not lesson.final:
            errors.append(f"урок {lesson.n}: нет тем")
    for p in course.problems:
        errors += _problem_errors(p, course.topics)
    return errors


@cache
def load_course(key: str) -> Course:
    if not re.fullmatch(r"[a-z0-9_]+", key):
        raise ValueError(f"неизвестный курс {key!r}")
    return Course.model_validate(json.loads((COURSES / f"{key}.json").read_text(encoding="utf-8")))
