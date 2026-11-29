"""Тренажёр группы math: ученику — задача без ответа, сверка, следующая задача, черновик, свой прогресс;
преподавателю — тепловая карта группы и лента ответов ученика (с правильными ответами)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Engine, text
from trainer.classroom.groups import GroupStore
from trainer.curriculum.tasks import TaskStore
from trainer.maths.course import Course, Problem, load_course
from trainer.maths.trainer import StaleProblem, TopicProgress, Trainer
from trainer.maths.tutor import AGENT, math_turn
from trainer.settings import Settings
from trainer.tutor.jobs import JobStore, LlmDeps
from trainer.tutor.messages import MessageStore

from apps.api.auth import student_dep, teacher_dep
from apps.api.board import _student_or_404
from apps.api.deps import engine_dep, providers_dep, runner_dep, settings_dep
from apps.api.tasks import own_task_or_404

router = APIRouter()


class AnswerBody(BaseModel):
    answer: str = Field(min_length=1, max_length=200)
    problem_id: str | None = Field(default=None, max_length=64)  # на какую задачу ответ: двойное нажатие не засчитать


class ScratchBody(BaseModel):
    text: str = Field(default="", max_length=4000)


def _student_course(engine: Engine, student_id: str) -> Course:
    group = GroupStore(engine).group_of(student_id)
    if group is None or group.subject != "math" or not group.course:
        raise HTTPException(status_code=404, detail="тренажёр — только у математической группы")
    return load_course(group.course)


def _math_task(engine: Engine, task_id: str, student_id: str):
    task = own_task_or_404(engine, task_id, student_id)
    trainer = Trainer(engine, _student_course(engine, student_id))
    if trainer.lesson(task) is None:
        raise HTTPException(status_code=404, detail="задание не из курса")
    return task, trainer


def problem_view(p: Problem) -> dict:
    """Задача для ученика — без ответа и пересчёта."""
    return {"id": p.id, "text": p.text, "kind": p.answer.kind, "choices": p.answer.choices,
            "figure": p.figure.model_dump() if p.figure else None, "topic": p.topic}


def _topic_view(course: Course, key: str, prog: TopicProgress | None) -> dict:
    prog = prog or TopicProgress()
    return {"key": key, "title": course.topics[key].title, "attempts": prog.attempts, "right": prog.right,
            "streak": prog.streak, "mastered": prog.mastered, "recent": prog.recent}


@router.get("/me/tasks/{task_id}/math")
def my_math(task_id: str, who=Depends(student_dep), engine: Engine = Depends(engine_dep)) -> dict:
    task, trainer = _math_task(engine, task_id, who.id)
    course, progress = trainer.course, trainer.progress(who.id)
    lesson = trainer.lesson(task)
    topics = trainer.lesson_topics(task)
    return {"problem": problem_view(trainer.current(task)), "scratch": trainer.scratch(task),
            "topics": [_topic_view(course, t, progress.get(t)) for t in topics],
            "need": GroupStore(engine).group_of(who.id).mastery_streak, "final": lesson.final,
            "explanation": [{"key": t, "title": course.topics[t].title, "text": course.topics[t].explanation,
                             "figures": {k: f.model_dump() for k, f in course.topics[t].figures.items()}}
                            for t in ([] if lesson.final else topics)],
            "status": TaskStore(engine).get(task.id).status}


@router.post("/me/tasks/{task_id}/math/answer")
def answer(task_id: str, body: AnswerBody, who=Depends(student_dep), engine: Engine = Depends(engine_dep),
           settings: Settings = Depends(settings_dep), providers=Depends(providers_dep),
           run=Depends(runner_dep)) -> dict:
    task, trainer = _math_task(engine, task_id, who.id)
    problem = trainer.current(task)
    try:
        result = trainer.answer(task, body.answer.strip(), body.problem_id)
    except StaleProblem as e:
        raise HTTPException(status_code=409, detail="задача уже сменилась — ответь на новую") from e
    if body.problem_id is not None:
        problem = trainer.course.problem(body.problem_id) or problem
    if result.status == "wrong" and result.counted:
        _tutor_on_mistake(engine, settings, providers, run, task.id, who.id, problem, body.answer.strip())
    return {"status": result.status, "hint": result.hint, "streak": result.streak, "topic": result.topic,
            "mastered_now": result.mastered_now, "task_done": result.task_done,
            "problem": problem_view(trainer.current(task))}


def _tutor_on_mistake(engine, settings, providers, run, task_id: str, student_id: str, problem: Problem,
                      raw: str) -> None:
    """Ошибка — Математик сразу разбирает её (если уже не отвечает)."""
    tasks = TaskStore(engine)
    job = JobStore(engine).start(AGENT, task_id=task_id, student_id=student_id)
    if job is None:
        return
    try:
        if tasks.get(task_id).status == "waiting_student":
            tasks.set_status(task_id, "in_progress")
    except ValueError:
        JobStore(engine).finish(job, ok=False)
        return
    MessageStore(engine).add(task_id, "system", f"Задача: {problem.text}\nОтвет ученика «{raw}» — неверно.")
    run(math_turn, LlmDeps(engine, settings, providers), task_id, student_id, job, problem.id)


@router.post("/me/tasks/{task_id}/math/next")
def next_problem(task_id: str, who=Depends(student_dep), engine: Engine = Depends(engine_dep)) -> dict:
    task, trainer = _math_task(engine, task_id, who.id)
    return {"problem": problem_view(trainer.next(task))}


@router.put("/me/tasks/{task_id}/math/scratch", status_code=204)
def scratch(task_id: str, body: ScratchBody, who=Depends(student_dep), engine: Engine = Depends(engine_dep)) -> None:
    task, trainer = _math_task(engine, task_id, who.id)
    trainer.set_scratch(task, body.text)


@router.get("/me/math/progress")
def my_progress(who=Depends(student_dep), engine: Engine = Depends(engine_dep)) -> dict:
    course = _student_course(engine, who.id)
    trainer = Trainer(engine, course)
    progress = trainer.progress(who.id)
    opened = set(trainer._student_lessons(who.id))
    return {"lessons": [{"n": lesson.n, "title": lesson.title,
                         "topics": [_topic_view(course, t, progress.get(t)) for t in lesson.topics]}
                        for lesson in course.lessons if lesson.n in opened and lesson.topics]}


@router.get("/group/math/heatmap", dependencies=[Depends(teacher_dep)])
def heatmap(engine: Engine = Depends(engine_dep)) -> dict:
    group = GroupStore(engine).current()
    if group is None or group.subject != "math" or not group.course:
        raise HTTPException(status_code=409, detail="тепловая карта — у математической группы")
    course = load_course(group.course)
    trainer = Trainer(engine, course)
    topics = [{"key": t, "title": course.topics[t].title, "lesson": lesson.n}
              for lesson in course.lessons for t in lesson.topics]
    students = []
    for s in GroupStore(engine).students(group.id):
        progress = trainer.progress(s.account_id)
        students.append({"id": s.account_id, "name": s.name,
                         "cells": {t: _topic_view(course, t, p) for t, p in progress.items()}})
    return {"need": group.mastery_streak, "topics": topics, "students": students}


@router.get("/group/students/{student_id}/math/answers", dependencies=[Depends(teacher_dep)])
def student_answers(student_id: str, limit: int = 100, engine: Engine = Depends(engine_dep)) -> list[dict]:
    _student_or_404(engine, student_id)
    group = GroupStore(engine).group_of(student_id)
    if group is None or not group.course:
        return []
    course = load_course(group.course)
    with engine.connect() as c:
        rows = c.execute(text("""SELECT * FROM math_answers WHERE student_id = CAST(:s AS uuid)
                                  ORDER BY created_at DESC LIMIT :n"""),
                         {"s": student_id, "n": max(1, min(limit, 500))}).all()
    out = []
    for r in rows:
        p = course.problem(r.problem_id)
        out.append({"at": r.created_at.isoformat(), "problem_id": r.problem_id, "topic": r.topic,
                    "topic_title": course.topics[r.topic].title if r.topic in course.topics else r.topic,
                    "text": p.text if p else "", "right_answer": p.answer.value if p else "",
                    "raw": r.raw, "status": r.status, "counted": r.counted})
    return out
