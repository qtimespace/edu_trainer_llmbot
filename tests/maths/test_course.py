import json
import subprocess
import sys
from pathlib import Path

from trainer.maths.answers import Answer, check
from trainer.maths.course import COURSES, Course, Problem, Topic, calc_text, load_course, validate

ROOT = Path(__file__).resolve().parents[2]


def _topic(key, prereqs=()):
    return Topic(key=key, title=key, grade=7, prereqs=list(prereqs), explanation="…")


def _problems(topic, n, start=0):
    return [Problem(id=f"{topic}-{i}", topic=topic, text=f"{i} + 1", answer=Answer(kind="number", value=str(i + 1)),
                    calc=f"{i} + 1") for i in range(start, start + n)]


def _course(**kw) -> Course:
    base = dict(key="t", title="t", lessons=[{"n": 1, "title": "У", "topics": ["a"]}], topics={"a": _topic("a")},
                problems=_problems("a", 25))
    base.update(kw)
    return Course.model_validate(base)


def test_math8_is_valid():
    assert validate(load_course("math8")) == []


def test_every_problem_answer_matches_calc():
    course = load_course("math8")
    for p in course.problems:
        text = calc_text(p)
        if text is not None and p.answer.kind != "choice":
            assert check(p.answer.model_copy(update={"form": "any"}), text).status == "right", p.id


def test_too_few_problems_is_an_error():
    errors = validate(_course(problems=_problems("a", 24)))
    assert any("нужно не меньше 25" in e for e in errors)


def test_duplicate_ids_are_an_error():
    problems = _problems("a", 25)
    errors = validate(_course(problems=problems + [problems[0]]))
    assert any("повтор id" in e for e in errors)


def test_wrong_answer_against_calc_is_an_error():
    problems = _problems("a", 25)
    problems[3] = problems[3].model_copy(update={"answer": Answer(kind="number", value="100")})
    assert any("a-3" in e and "пересчёту" in e for e in validate(_course(problems=problems)))


def test_prereqs_exist_and_acyclic():
    topics = {"a": _topic("a", ["b"]), "b": _topic("b", ["a"])}
    errors = validate(_course(topics=topics, problems=_problems("a", 25) + _problems("b", 25)))
    assert any("по кругу" in e for e in errors)
    assert any("нет опоры" in e for e in validate(_course(topics={"a": _topic("a", ["zz"])})))


def test_choice_answer_is_among_choices():
    problems = _problems("a", 25) + [Problem(id="c", topic="a", text="?", answer=Answer(
        kind="choice", value="Д", choices=["1", "2", "3", "4"]))]
    assert any("не из вариантов" in e for e in validate(_course(problems=problems)))


def test_figure_marks_and_points_are_checked():
    topic = Topic(key="a", title="a", grade=7, explanation="см. [[figure:f1]]",
                  figures={"f2": {"points": {"A": (0, 0)}, "segments": [("A", "B")]}})
    errors = validate(_course(topics={"a": topic}))
    assert any("нет чертежа f1" in e for e in errors)
    assert any("нет точки B" in e for e in errors)


def test_part1_lessons_1_2_3_9_present():
    c = load_course("math8")
    assert [c.lesson(n).title for n in (1, 2, 3, 9)] == [
        "Положительные и отрицательные числа", "Обыкновенные и десятичные дроби", "Алгебраические выражения",
        "Углы и параллельные прямые"]
    assert len(c.lessons) == 12
    assert all(c.lesson(n).topics and not c.lesson(n).review for n in (1, 2, 3, 9))


def test_file_problems_kept():
    c = load_course("math8")
    file_texts = {p.text for p in c.problems if p.source == "file"}
    assert "Вычисли: −9 + (−4)" in file_texts
    assert any(p.answer.kind == "choice" for p in c.problems if p.source == "file")


def test_topic_problem_texts_do_not_repeat():
    c = load_course("math8")
    for key in c.topics:
        texts = [p.text for p in c.problems_for(key) if p.figure is None]
        assert len(texts) == len(set(texts)), key


def test_pool_includes_prereqs_transitively():
    c = load_course("math8")
    pool = c.pool_topics([3])
    assert set(c.lesson(3).topics) <= pool
    assert pool & set(c.lesson(1).topics)  # выражения опираются на действия со знаками


def test_build_is_reproducible(tmp_path):
    out = tmp_path / "math8.json"
    subprocess.run([sys.executable, str(ROOT / "content" / "math8" / "build.py"), str(out)], check=True)
    assert json.loads(out.read_text(encoding="utf-8")) == json.loads(
        (COURSES / "math8.json").read_text(encoding="utf-8"))


def test_all_part1_lessons_have_topics():
    c = load_course("math8")
    assert [lesson.n for lesson in c.lessons] == list(range(1, 13))
    for lesson in c.lessons:
        if lesson.n == 12:
            assert lesson.final and lesson.topics == []
        else:
            assert lesson.topics, lesson.n
        assert lesson.review == (lesson.n not in (1, 2, 3, 9)), lesson.n
        assert not lesson.draft


def test_draft_lesson_without_topics_is_an_error():
    lessons = [{"n": 1, "title": "У", "topics": ["a"]}, {"n": 2, "title": "Пусто", "review": True, "draft": True}]
    assert any("урок 2" in e for e in validate(_course(lessons=lessons)))


# ── физика (Пёрышкин): 30 уроков в 4 частях, все — «проверить» ─────────────────────────────────────────────────────
def test_phys8_is_valid_and_has_its_own_tutor():
    c = load_course("phys8")
    assert validate(c) == []
    assert (c.subject, c.agent) == ("Физика", "phys")
    assert all(key.startswith("ph_") for key in c.topics)
    assert not set(c.topics) & set(load_course("math8").topics)


def test_phys8_lessons_by_parts():
    c = load_course("phys8")
    assert [lesson.n for lesson in c.lessons] == list(range(1, 31))
    assert {lesson.part for lesson in c.lessons} == {1, 2, 3, 4}
    finals = [lesson.n for lesson in c.lessons if lesson.final]
    assert finals == [8, 17, 25, 30]
    for lesson in c.lessons:
        assert lesson.review, lesson.n
        assert lesson.final or lesson.topics, lesson.n


def test_phys8_build_is_reproducible(tmp_path):
    out = tmp_path / "phys8.json"
    subprocess.run([sys.executable, str(ROOT / "content" / "phys8" / "build.py"), str(out)], check=True)
    assert json.loads(out.read_text(encoding="utf-8")) == json.loads(
        (COURSES / "phys8.json").read_text(encoding="utf-8"))
