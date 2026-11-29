"""Тренажёр: выбор задачи вперемешку, сверка ответа, освоение темы по N верным подряд, задание закрывает программа."""
import random
import threading
from collections import Counter

import pytest

from trainer.agents.seed import seed_agents
from trainer.agents.store import AgentStore
from trainer.classroom.groups import GroupStore
from trainer.curriculum.lessons import LessonStore
from trainer.curriculum.tasks import TaskStore
from trainer.maths.answers import Answer
from trainer.maths.course import Course, Problem, Topic
from trainer.maths.trainer import FINAL_STREAK, Trainer


def _course() -> Course:
    topics = {"a": Topic(key="a", title="A", grade=7, prereqs=["b"], explanation="…"),
              "b": Topic(key="b", title="B", grade=6, explanation="…"),
              "c": Topic(key="c", title="C", grade=6, explanation="…")}
    problems = [Problem(id=f"{t}{i}", topic=t, text=f"{t}: {i} + 1", answer=Answer(kind="number", value=str(i + 1)))
                for t in topics for i in range(30)]
    lessons = [{"n": 1, "title": "Урок A", "topics": ["a"]}, {"n": 2, "title": "Урок C", "topics": ["c"]},
               {"n": 3, "title": "Итог", "final": True}]
    return Course(key="test", title="t", lessons=lessons, topics=topics, problems=problems)


def _right(p: Problem) -> str:
    return p.answer.value


def _wrong(p: Problem) -> str:
    return str(int(p.answer.value) + 100)


@pytest.fixture
def setup(engine):
    seed_agents(AgentStore(engine))
    groups = GroupStore(engine)
    groups.create("Математика", 3, subject="math")
    account, _ = groups.add_student("kid", "Kid")
    lessons, tasks = LessonStore(engine), TaskStore(engine)

    def task_for(n: int):
        lesson = lessons.create(f"Урок {n}", "", course_lesson=n)
        t = tasks.create_draft(lesson.id, account.id, "devops", f"Урок {n}", "", [])
        tasks.approve(t.id)
        return tasks.get(t.id)

    return engine, account.id, task_for


def _trainer(engine, seed=1):
    return Trainer(engine, _course(), rng=random.Random(seed))


def test_ten_right_in_a_row_masters_topic(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    mastered = None
    for _ in range(200):
        p = tr.current(task)
        res = tr.answer(task, _right(p))
        assert res.status == "right" and res.counted
        if res.mastered_now:
            mastered = res.topic
            break
    assert mastered in ("a", "b")
    prog = tr.progress(sid)[mastered]
    assert prog.mastered and prog.streak >= 10


def test_wrong_resets_streak_and_unmasters(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    with engine.begin() as c:  # тема a уже освоена
        c.exec_driver_sql("INSERT INTO math_progress (student_id, course, topic, attempts, right_count, streak, mastered_at)"
                          f" VALUES ('{sid}', 'test', 'a', 10, 10, 10, now())")
    with engine.begin() as c:
        c.exec_driver_sql(f"INSERT INTO math_current (task_id, problem_id) VALUES ('{task.id}', 'a5')")
    res = tr.answer(task, "999")
    assert res.status == "wrong" and res.counted and res.topic == "a"
    prog = tr.progress(sid)["a"]
    assert prog.streak == 0 and not prog.mastered


def test_repeat_answer_counts_once(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    p = tr.current(task)
    assert tr.answer(task, _wrong(p)).counted
    again = tr.answer(task, _right(p))  # та же задача, вторая попытка — не учитывается
    assert again.status == "right" and not again.counted
    assert tr.progress(sid)[p.topic].attempts == 1
    assert tr.current(task).id != p.id  # после верного ответа — новая задача


def test_unclear_and_form_do_not_touch_streak(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    p = tr.current(task)
    tr.answer(task, _right(p))
    q = tr.current(task)
    res = tr.answer(task, "абв")
    assert res.status == "unclear" and not res.counted
    assert tr.current(task).id == q.id
    assert tr.progress(sid)[p.topic].attempts == 1


def test_task_moves_to_work_on_first_answer_and_done_when_all_lesson_topics_mastered(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    p = tr.current(task)
    tr.answer(task, _right(p))
    assert TaskStore(engine).get(task.id).status == "in_progress"
    done = False
    for _ in range(400):
        res = tr.answer(task, _right(tr.current(task)))
        if res.task_done:
            done = True
            break
    assert done
    t = TaskStore(engine).get(task.id)
    assert t.status == "done" and t.stage == "done"
    assert tr.progress(sid)["a"].mastered


def test_mixes_prereq_topics(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    prog = tr.progress(sid)
    seen = Counter(tr._pick_topic(task, prog) for _ in range(200))  # next() — та же тема; смесь — у выбора темы
    assert seen["a"] > seen["b"] > 0  # тема урока чаще, опора тоже попадается
    assert seen["c"] == 0  # урок 2 ученику не выдан


def test_mastered_topic_returns_rarely(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    with engine.begin() as c:
        c.exec_driver_sql("INSERT INTO math_progress (student_id, course, topic, attempts, right_count, streak, mastered_at)"
                          f" VALUES ('{sid}', 'test', 'b', 10, 10, 10, now())")
    prog = tr.progress(sid)
    seen = Counter(tr._pick_topic(task, prog) for _ in range(400))
    assert 0.05 <= seen["b"] / 400 <= 0.2


def test_does_not_repeat_solved_problem(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    solved = set()
    for _ in range(25):
        p = tr.current(task)
        assert p.id not in solved
        tr.answer(task, _right(p))
        solved.add(p.id)


def test_after_wrong_next_is_same_topic_other_problem(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    p = tr.current(task)
    tr.answer(task, _wrong(p))
    assert tr.current(task).id == p.id  # остаётся, пока ученик не попросит следующую
    q = tr.next(task)
    assert q.topic == p.topic and q.id != p.id


def test_final_lesson_done_after_20_in_a_row(setup):
    engine, sid, task_for = setup
    task_for(1), task_for(2)
    final = task_for(3)
    tr = _trainer(engine)
    topics = set()
    for i in range(FINAL_STREAK - 1):
        p = tr.current(final)
        topics.add(p.topic)
        assert not tr.answer(final, _right(p)).task_done
    assert topics <= {"a", "b", "c"} and len(topics) > 1
    p = tr.current(final)
    tr.answer(final, _wrong(p))  # ошибка обнуляет серию урока
    tr.next(final)
    for i in range(FINAL_STREAK):
        res = tr.answer(final, _right(tr.current(final)))
    assert res.task_done


def test_parallel_answers_count_once(setup):
    engine, sid, task_for = setup
    task = task_for(1)
    tr = _trainer(engine)
    p = tr.current(task)
    results = []
    threads = [threading.Thread(target=lambda: results.append(_trainer(engine, 2).answer(task, _wrong(p))))
               for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(r.counted for r in results) == 1
    assert tr.progress(sid)[p.topic].attempts == 1
