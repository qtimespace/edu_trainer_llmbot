"""Уроки группы math из курса: загрузка программы уроками и черновики заданий без модели."""
from sqlalchemy import Engine, text

from trainer.classroom.groups import Group, GroupStore
from trainer.curriculum.lessons import Lesson, LessonStore
from trainer.curriculum.tasks import TaskStore

from .course import load_course

MATH_AGENT = "math"


def lesson_title(n: int, title: str) -> str:
    return f"Урок {n}. {title}"


def load_course_lessons(engine: Engine, group: Group) -> int:
    """Уроки курса в группу (по номеру; уже загруженные не дублируются). Возвращает, сколько добавлено."""
    course = load_course(group.course)
    with engine.connect() as c:
        have = {r.course_lesson for r in c.execute(text("""SELECT course_lesson FROM lessons
                                                             WHERE group_id = CAST(:g AS uuid)
                                                               AND course_lesson IS NOT NULL"""), {"g": group.id})}
    lessons = LessonStore(engine)
    added = 0
    for lesson in course.lessons:
        if lesson.n not in have:
            lessons.create(lesson_title(lesson.n, lesson.title), lesson.goal, course_lesson=lesson.n, position=lesson.n)
            added += 1
    return added


def is_review(group: Group | None, lesson: Lesson) -> bool:
    """Урок курса, который методист написал сам, — «проверить преподавателю»."""
    if group is None or group.course is None or lesson.course_lesson is None:
        return False
    course_lesson = load_course(group.course).lesson(lesson.course_lesson)
    return bool(course_lesson and course_lesson.review)


def prepare_math_lesson(engine: Engine, lesson: Lesson, student_id: str | None = None) -> int:
    """Каждому ученику (или одному) — черновик «Урок N. Название» с тьютором «Математик». Модель не нужна:
    задачи подбирает тренажёр. Ученик, у которого задание по уроку уже одобрено, второго не получает."""
    group = next((g for g in GroupStore(engine).groups() if g.id == lesson.group_id), None)
    course_lesson = load_course(group.course).lesson(lesson.course_lesson) if group and group.course else None
    if course_lesson is None:
        raise ValueError("урок не из курса группы")
    tasks = TaskStore(engine)
    made = 0
    for student in GroupStore(engine).students(lesson.group_id):
        if student_id is not None and student.account_id != student_id:
            continue
        if any(t.student_id == student.account_id and t.status != "draft" for t in tasks.for_lesson(lesson.id)):
            continue
        tasks.replace_drafts(lesson.id, student.account_id, [{
            "agent_key": MATH_AGENT, "title": lesson_title(course_lesson.n, course_lesson.title),
            "statement": course_lesson.goal or course_lesson.title, "checks": []}])
        made += 1
    return made
