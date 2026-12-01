"""Уроки школьной группы (math) из курсов: программа загружается уроками, черновики заданий — без модели.

У группы несколько курсов (math8, phys8): урок знает свой курс (lessons.course), задание — через урок. Тьютор
задания — агент курса (Course.agent: math — Математик, phys — Физик)."""
from sqlalchemy import Engine, text

from trainer.classroom.groups import Group, GroupStore
from trainer.curriculum.lessons import Lesson, LessonStore
from trainer.curriculum.tasks import TaskStore

from .course import Course, load_course

MATH_AGENT = "math"
COURSE_AGENTS = {"math", "phys"}  # тьюторы курсов: методист их не назначает, в комнате — только у школьных групп
POSITION_STEP = 100  # уроки второго курса — 101, 102…: в общем списке не перемешиваются с первым


def lesson_title(n: int, title: str) -> str:
    return f"Урок {n}. {title}"


def group_courses(group: Group | None) -> list[str]:
    if group is None or group.subject != "math":
        return []
    return list(group.courses) or ([group.course] if group.course else [])


def course_of_lesson(engine: Engine, lesson: Lesson | None) -> Course | None:
    """Курс урока: свой (lessons.course) или — у старых уроков — первый курс группы."""
    if lesson is None or lesson.course_lesson is None:
        return None
    key = lesson.course
    if key is None:
        group = next((g for g in GroupStore(engine).groups() if g.id == lesson.group_id), None)
        key = group.course if group else None
    return load_course(key) if key else None


def course_of_task(engine: Engine, task) -> Course | None:
    return course_of_lesson(engine, LessonStore(engine).get(task.lesson_id)) if task else None


def load_course_lessons(engine: Engine, group: Group, course_key: str | None = None) -> int:
    """Уроки курса в группу (по номеру; уже загруженные не дублируются). Возвращает, сколько добавлено."""
    keys = group_courses(group)
    course_key = course_key or (keys[0] if keys else None)
    if course_key not in keys:
        raise ValueError(f"у группы нет курса {course_key}")
    course = load_course(course_key)
    with engine.connect() as c:
        have = {r.course_lesson for r in c.execute(text("""SELECT course_lesson FROM lessons
                                                             WHERE group_id = CAST(:g AS uuid) AND course_lesson IS NOT NULL
                                                               AND COALESCE(course, :first) = :c"""),
                                                    {"g": group.id, "c": course_key, "first": group.course})}
    offset = keys.index(course_key) * POSITION_STEP
    lessons = LessonStore(engine)
    added = 0
    for lesson in course.lessons:
        if lesson.n not in have:
            lessons.create(lesson_title(lesson.n, lesson.title), lesson.goal, course_lesson=lesson.n,
                           position=offset + lesson.n, course=course_key)
            added += 1
    return added


def is_review(engine: Engine, lesson: Lesson) -> bool:
    """Урок курса, который методист написал сам, — «проверить преподавателю»."""
    course = course_of_lesson(engine, lesson)
    course_lesson = course.lesson(lesson.course_lesson) if course else None
    return bool(course_lesson and course_lesson.review)


def prepare_math_lesson(engine: Engine, lesson: Lesson, student_id: str | None = None) -> int:
    """Каждому ученику (или одному) — черновик «Урок N. Название» с тьютором курса. Модель не нужна:
    задачи подбирает тренажёр. Ученик, у которого задание по уроку уже одобрено, второго не получает."""
    course = course_of_lesson(engine, lesson)
    course_lesson = course.lesson(lesson.course_lesson) if course else None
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
            "agent_key": course.agent, "title": lesson_title(course_lesson.n, course_lesson.title),
            "statement": course_lesson.goal or course_lesson.title, "checks": []}])
        made += 1
    return made
