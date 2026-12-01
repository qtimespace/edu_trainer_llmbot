"""Тренажёр задач группы math.

Задачи идут вперемешку: темы урока задания, неосвоенные темы-опоры и прошлых уроков, редкое повторение освоенных;
внутри — чаще те темы, где ученик ошибается. Ответ сверяет программа (answers.check). Учитывается только первый
ответ на задачу: верно — серия по теме +1, неверно — серия 0 и освоенная тема снова неосвоена. Серия
mastery_streak (по умолчанию 10) — тема освоена. Задание закрывает программа: когда освоены все темы урока
(итоговый урок — FINAL_STREAK верных подряд в этом задании).
"""
import random
from dataclasses import dataclass, field

from sqlalchemy import Engine, text

from trainer.classroom.groups import GroupStore
from trainer.curriculum.lessons import LessonStore

from .answers import check
from .course import Course, CourseLesson, Problem

TOPIC_SHARE = (0.6, 0.3, 0.1)  # темы урока · неосвоенные опоры и прошлые уроки · повторение освоенных
FINAL_STREAK = 20
REPEAT_GAP = 5  # неверно решённая задача — не раньше, чем через столько задач
RECENT = 10
MASTERED_WEIGHT = 0.3  # вес освоенной темы в итоговом уроке


@dataclass
class TopicProgress:
    attempts: int = 0
    right: int = 0
    streak: int = 0
    mastered: bool = False
    recent: list[bool] = field(default_factory=list)  # последние ответы по теме, по порядку


class StaleProblem(Exception):
    """Ответ пришёл на задачу, которая уже сменилась (двойное нажатие, вторая вкладка)."""


@dataclass(frozen=True)
class AnswerResult:
    status: str
    hint: str
    topic: str
    streak: int
    mastered_now: bool
    task_done: bool
    counted: bool


class Trainer:
    def __init__(self, engine: Engine, course: Course, rng: random.Random | None = None):
        self._engine = engine
        self.course = course
        self._rng = rng or random.Random()

    # ── уроки и темы ─────────────────────────────────────────────────────────────────────────────────────────────
    def lesson(self, task) -> CourseLesson | None:
        lesson = LessonStore(self._engine).get(task.lesson_id)
        if lesson is None or not lesson.course_lesson or lesson.course not in (None, self.course.key):
            return None  # урок другого курса группы (физика у Математика) — не наш
        return self.course.lesson(lesson.course_lesson)

    def lesson_topics(self, task) -> list[str]:
        lesson = self.lesson(task)
        if lesson is None:
            return []
        return self.course.part_topics(lesson.part) if lesson.final else list(lesson.topics)

    def _student_lessons(self, student_id: str) -> list[int]:
        with self._engine.connect() as c:
            return [r.n for r in c.execute(text("""SELECT DISTINCT l.course_lesson AS n FROM tasks t
                                                     JOIN lessons l ON l.id = t.lesson_id
                                                    WHERE t.student_id = CAST(:s AS uuid) AND t.status <> 'draft'
                                                      AND l.course_lesson IS NOT NULL
                                                      AND (l.course IS NULL OR l.course = :c)"""),
                                           {"s": student_id, "c": self.course.key})]

    def _need(self, student_id: str) -> int:
        group = GroupStore(self._engine).group_of(student_id)
        return group.mastery_streak if group else 10

    # ── прогресс ─────────────────────────────────────────────────────────────────────────────────────────────────
    def progress(self, student_id: str) -> dict[str, TopicProgress]:
        out: dict[str, TopicProgress] = {}
        with self._engine.connect() as c:
            for r in c.execute(text("""SELECT * FROM math_progress WHERE student_id = CAST(:s AS uuid) AND course = :c"""),
                               {"s": student_id, "c": self.course.key}):
                out[r.topic] = TopicProgress(r.attempts, r.right_count, r.streak, r.mastered_at is not None)
            for r in c.execute(text("""SELECT topic, status FROM math_answers
                                        WHERE student_id = CAST(:s AS uuid) AND counted ORDER BY created_at DESC"""),
                               {"s": student_id}):
                if r.topic in self.course.topics:
                    p = out.setdefault(r.topic, TopicProgress())
                    if len(p.recent) < RECENT:
                        p.recent.insert(0, r.status == "right")
        return out

    def _history(self, student_id: str) -> list:
        with self._engine.connect() as c:
            return c.execute(text("""SELECT problem_id, status, created_at FROM math_answers
                                      WHERE student_id = CAST(:s AS uuid) ORDER BY created_at DESC"""),
                             {"s": student_id}).all()

    # ── выбор задачи ─────────────────────────────────────────────────────────────────────────────────────────────
    def _weighted(self, items: list[str], weight) -> str:
        return self._rng.choices(items, weights=[weight(t) for t in items])[0]

    def _pick_topic(self, task, progress: dict[str, TopicProgress]) -> str:
        lesson = self.lesson(task)
        weak = lambda t: 1 + sum(1 for ok in progress.get(t, TopicProgress()).recent if not ok)
        mastered = lambda t: progress.get(t, TopicProgress()).mastered
        if lesson is None:
            raise ValueError("задание не связано с уроком курса")
        if lesson.final:
            topics = self.course.part_topics(lesson.part)
            return self._weighted(topics, lambda t: MASTERED_WEIGHT if mastered(t) else weak(t))
        pool = self.course.pool_topics(sorted(set(self._student_lessons(task.student_id)) | {lesson.n}))
        own = [t for t in lesson.topics if not mastered(t)]
        others = sorted(t for t in pool - set(lesson.topics) if not mastered(t))
        done = sorted(t for t in pool if mastered(t))
        groups = [(share, items) for share, items in zip(TOPIC_SHARE, (own, others, done)) if items]
        if not groups:
            return self._rng.choice(lesson.topics)
        items = self._rng.choices([g[1] for g in groups], weights=[g[0] for g in groups])[0]
        return self._weighted(items, weak)

    def _pick(self, task, topic: str | None, exclude: str | None) -> Problem:
        if topic is None:
            topic = self._pick_topic(task, self.progress(task.student_id))
        history = self._history(task.student_id)
        solved = {r.problem_id for r in history if r.status == "right"}
        recent: list[str] = []
        for r in history:
            if r.problem_id not in recent:
                recent.append(r.problem_id)
            if len(recent) >= REPEAT_GAP:
                break
        candidates = [p for p in self.course.problems_for(topic) if p.id != exclude]
        fresh = [p for p in candidates if p.id not in solved and p.id not in recent]
        if fresh:
            return self._rng.choice(fresh)
        last_seen = {}
        for r in history:
            last_seen.setdefault(r.problem_id, r.created_at)
        candidates.sort(key=lambda p: (p.id in last_seen, last_seen.get(p.id)))  # не встречавшиеся, потом самые давние
        return candidates[0]

    def _set_current(self, task, problem: Problem) -> Problem:
        with self._engine.begin() as c:
            c.execute(text("""INSERT INTO math_current (task_id, problem_id) VALUES (CAST(:t AS uuid), :p)
                              ON CONFLICT (task_id) DO UPDATE SET problem_id = :p, answered = false"""),
                      {"t": task.id, "p": problem.id})
        return problem

    def _current_row(self, task):
        with self._engine.connect() as c:
            return c.execute(text("SELECT * FROM math_current WHERE task_id = CAST(:t AS uuid)"), {"t": task.id}).first()

    def current(self, task) -> Problem:
        """Текущая задача задания (выбирается, если её ещё нет)."""
        row = self._current_row(task)
        problem = self.course.problem(row.problem_id) if row else None
        return problem or self._set_current(task, self._pick(task, None, None))

    def next(self, task) -> Problem:
        """Следующая задача по той же теме, другая (после ошибки ученик сам просит следующую)."""
        row = self._current_row(task)
        problem = self.course.problem(row.problem_id) if row else None
        return self._set_current(task, self._pick(task, problem.topic if problem else None,
                                                  problem.id if problem else None))

    def scratch(self, task) -> str:
        row = self._current_row(task)
        return row.scratch if row else ""

    def set_scratch(self, task, value: str) -> None:
        self.current(task)
        with self._engine.begin() as c:
            c.execute(text("UPDATE math_current SET scratch = :v WHERE task_id = CAST(:t AS uuid)"),
                      {"t": task.id, "v": value})

    # ── ответ ────────────────────────────────────────────────────────────────────────────────────────────────────
    def answer(self, task, raw: str, problem_id: str | None = None) -> AnswerResult:
        self.current(task)
        need = self._need(task.student_id)
        lesson = self.lesson(task)
        topics = self.lesson_topics(task)
        with self._engine.begin() as c:
            row = c.execute(text("SELECT * FROM math_current WHERE task_id = CAST(:t AS uuid) FOR UPDATE"),
                            {"t": task.id}).first()
            if problem_id is not None and row.problem_id != problem_id:
                raise StaleProblem(problem_id)
            problem = self.course.problem(row.problem_id)
            verdict = check(problem.answer, raw)
            counted = verdict.status in ("right", "wrong") and not row.answered
            ok = verdict.status == "right"
            c.execute(text("""INSERT INTO math_answers (student_id, task_id, problem_id, topic, raw, status, counted)
                              VALUES (CAST(:s AS uuid), CAST(:t AS uuid), :p, :tp, :raw, :st, :cnt)"""),
                      {"s": task.student_id, "t": task.id, "p": problem.id, "tp": problem.topic, "raw": raw[:400],
                       "st": verdict.status, "cnt": counted})
            prog = c.execute(text("""SELECT * FROM math_progress WHERE student_id = CAST(:s AS uuid) AND course = :c
                                        AND topic = :tp FOR UPDATE"""),
                             {"s": task.student_id, "c": self.course.key, "tp": problem.topic}).first()
            streak = prog.streak if prog else 0
            was_mastered = bool(prog and prog.mastered_at)
            mastered_now = False
            if counted:
                streak = streak + 1 if ok else 0
                mastered_now = ok and not was_mastered and streak >= need
                c.execute(text("""INSERT INTO math_progress (student_id, course, topic, attempts, right_count, streak,
                                                             mastered_at)
                                  VALUES (CAST(:s AS uuid), :c, :tp, 1, :r, :st,
                                          CASE WHEN :m THEN now() ELSE NULL END)
                                  ON CONFLICT (student_id, course, topic) DO UPDATE SET
                                    attempts = math_progress.attempts + 1,
                                    right_count = math_progress.right_count + :r, streak = :st,
                                    mastered_at = CASE WHEN NOT :ok THEN NULL WHEN :m THEN now()
                                                       ELSE math_progress.mastered_at END"""),
                          {"s": task.student_id, "c": self.course.key, "tp": problem.topic, "r": int(ok), "st": streak,
                           "m": mastered_now, "ok": ok})
                final = c.execute(text("""UPDATE math_current SET answered = true,
                                            final_streak = CASE WHEN :ok THEN final_streak + 1 ELSE 0 END
                                          WHERE task_id = CAST(:t AS uuid) RETURNING final_streak"""),
                                  {"t": task.id, "ok": ok}).scalar_one()
                c.execute(text("""UPDATE tasks SET status = 'in_progress', stage = 'work', updated_at = now()
                                  WHERE id = CAST(:t AS uuid) AND status = 'todo'"""), {"t": task.id})
            else:
                final = row.final_streak
            done = False
            if counted and ok and lesson is not None:
                if lesson.final:
                    done = final >= FINAL_STREAK
                else:
                    n_mastered = c.execute(text("""SELECT count(*) FROM math_progress
                                                    WHERE student_id = CAST(:s AS uuid) AND course = :c
                                                      AND topic = ANY(:tps) AND mastered_at IS NOT NULL"""),
                                           {"s": task.student_id, "c": self.course.key, "tps": topics}).scalar_one()
                    done = n_mastered == len(topics) > 0
                if done:
                    done = c.execute(text("""UPDATE tasks SET status = 'done', stage = 'done', updated_at = now()
                                             WHERE id = CAST(:t AS uuid) AND status <> 'done'"""),
                                     {"t": task.id}).rowcount == 1
        if ok:
            self._set_current(task, self._pick(task, None, problem.id))
        return AnswerResult(verdict.status, verdict.hint, problem.topic, streak, mastered_now, done, counted)
