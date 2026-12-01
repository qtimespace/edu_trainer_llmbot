"""API тренажёра: задача без ответа, сверка, ход Математика на ошибке, тепловая карта, отказ песочницы для math."""
import json

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from trainer.accounts.store import AccountStore
from trainer.agents.seed import seed_agents
from trainer.agents.store import AgentStore
from trainer.curriculum.tasks import TaskStore
from trainer.maths.course import load_course
from trainer.sandbox.backend import FakeBackend

from apps.api.main import app
from tests.fakes import add_model, install_fake_llm, reply
from tests.helpers import PASS, login

ORIGIN = {"origin": "http://localhost:3000"}


@pytest.fixture
def world(api):
    import apps.api.sandbox as sandbox_api
    backend = FakeBackend()
    sandbox_api.BACKENDS["fake"] = backend
    seed_agents(AgentStore(api))
    add_model(api)
    AccountStore(api).create_account("anna", PASS, role="teacher")
    teacher = TestClient(app)
    login(teacher, "anna")
    teacher.post("/group", json={"name": "Математика", "size": 3, "subject": "math"})
    kids = []
    for name in ("kid", "kid2"):
        r = teacher.post("/group/students", json={"login": name, "name": name}).json()
        AccountStore(api).set_password(r["student"]["account_id"], PASS)
        kids.append(r["student"]["account_id"])
    teacher.post("/lessons/load-course")
    lesson = teacher.get("/lessons").json()[0]
    teacher.post(f"/lessons/{lesson['id']}/prepare", json={})
    tasks = {t["student_id"]: t["id"] for t in teacher.get(f"/lessons/{lesson['id']}/tasks").json()}
    teacher.post(f"/lessons/{lesson['id']}/approve", json={"student_id": kids[0]})  # kid2 — пока черновик
    kid = TestClient(app)
    login(kid, "kid")
    return {"engine": api, "teacher": teacher, "kid": kid, "kid_id": kids[0], "task": tasks[kids[0]],
            "draft": tasks[kids[1]], "backend": backend}


def _right(problem_id: str) -> str:
    return load_course("math8").problem(problem_id).answer.value


def _wrong(problem_id: str) -> str:
    p = load_course("math8").problem(problem_id)
    return {"number": "123456", "choice": "Г" if p.answer.value != "Г" else "А"}.get(p.answer.kind, "zzz")


def test_student_sees_problem_without_answer(world):
    r = world["kid"].get(f"/me/tasks/{world['task']}/math")
    assert r.status_code == 200
    body = r.json()
    p = load_course("math8").problem(body["problem"]["id"])
    raw = json.dumps(body, ensure_ascii=False)
    assert '"answer"' not in raw and '"calc"' not in raw and '"value"' not in raw
    assert body["problem"]["text"] == p.text
    assert [t["key"] for t in body["topics"]] == load_course("math8").lesson(1).topics
    assert body["need"] == 10 and body["explanation"][0]["text"]


def test_right_answer_moves_on(world):
    kid, task = world["kid"], world["task"]
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    r = kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _right(pid)})
    assert r.status_code == 200 and r.json()["status"] == "right"
    assert r.json()["problem"]["id"] != pid
    assert TaskStore(world["engine"]).get(task).status == "in_progress"


def _wrong_answer(world, tutor_reply="Посмотри на знак: минус на минус даёт плюс. Что получится?"):
    fake = install_fake_llm(app, [reply({"reply": tutor_reply, "done": False})])
    kid, task = world["kid"], world["task"]
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    r = kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _wrong(pid)})
    return fake, pid, r


def test_wrong_answer_starts_tutor_turn(world):
    fake, pid, r = _wrong_answer(world)
    assert r.status_code == 200 and r.json()["status"] == "wrong"
    msgs = world["kid"].get(f"/me/tasks/{world['task']}/messages").json()["messages"]
    assert any(m["author"] == "agent" and "минус на минус" in m["text"] for m in msgs)
    prompt = fake.calls[0].user if hasattr(fake.calls[0], "user") else str(fake.calls[0])
    assert "НЕ НАЗЫВАТЬ" in prompt and _right(pid) in prompt


def test_tutor_turn_never_marks_done(world):
    _wrong_answer(world)
    assert TaskStore(world["engine"]).get(world["task"]).status == "waiting_student"


def test_chat_message_goes_to_the_mathematician(world):
    fake = install_fake_llm(app, [reply({"reply": "Привет!", "done": True})])
    kid, task = world["kid"], world["task"]
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _right(pid)})
    assert kid.post(f"/me/tasks/{task}/messages", json={"text": "не понимаю тему"}).status_code == 202
    msgs = kid.get(f"/me/tasks/{task}/messages").json()["messages"]
    assert msgs[-1]["author"] == "agent" and msgs[-1]["agent_key"] == "math"
    assert TaskStore(world["engine"]).get(task).status == "waiting_student"  # «done» модели не закрывает


def test_next_and_scratch(world):
    kid, task = world["kid"], world["task"]
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    nxt = kid.post(f"/me/tasks/{task}/math/next").json()["problem"]
    assert nxt["id"] != pid
    assert kid.put(f"/me/tasks/{task}/math/scratch", json={"text": "−5 + 8 = 3?"}).status_code == 204
    assert kid.get(f"/me/tasks/{task}/math").json()["scratch"] == "−5 + 8 = 3?"


def test_other_students_and_draft_tasks_404(world, api):
    kid = world["kid"]
    assert kid.get(f"/me/tasks/{world['draft']}/math").status_code == 404
    assert kid.post(f"/me/tasks/{world['draft']}/math/answer", json={"answer": "1"}).status_code == 404
    other = TestClient(app)
    login(other, "kid2")
    assert other.get(f"/me/tasks/{world['task']}/math").status_code == 404


def test_answer_too_long_422(world):
    r = world["kid"].post(f"/me/tasks/{world['task']}/math/answer", json={"answer": "1" * 201})
    assert r.status_code == 422


def test_progress_for_student(world):
    kid, task = world["kid"], world["task"]
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _right(pid)})
    courses = kid.get("/me/math/progress").json()["courses"]
    assert [(c["key"], c["subject"]) for c in courses] == [("math8", "Математика"), ("phys8", "Физика")]
    lessons = courses[0]["lessons"]
    assert [x["n"] for x in lessons] == [1] and courses[1]["lessons"] == []
    assert sum(t["attempts"] for t in lessons[0]["topics"]) == 1


def test_heatmap_for_teacher_only(world):
    kid, task = world["kid"], world["task"]
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _right(pid)})
    r = world["teacher"].get("/group/math/heatmap")
    assert r.status_code == 200
    body = r.json()
    assert len(body["topics"]) == len(load_course("math8").topics)
    me = next(s for s in body["students"] if s["id"] == world["kid_id"])
    assert sum(c["attempts"] for c in me["cells"].values()) == 1
    assert kid.get("/group/math/heatmap").status_code == 403
    answers = world["teacher"].get(f"/group/students/{world['kid_id']}/math/answers").json()
    assert answers[0]["problem_id"] == pid and answers[0]["right_answer"] == _right(pid)


def test_math_student_terminal_refused_and_no_container(world):
    with pytest.raises(WebSocketDisconnect) as e:
        with world["kid"].websocket_connect("/ws/terminal", headers=ORIGIN) as ws:
            ws.receive_bytes()
    assert e.value.code == 4403
    assert world["backend"].boxes == {}


def test_math_student_reset_409(world):
    assert world["kid"].post("/me/sandbox/reset").status_code == 409
    assert world["backend"].boxes == {}


def test_math_student_has_no_site_and_review_console_is_empty(world, api):
    from trainer.classroom.groups import GroupStore
    GroupStore(api).set_site(world["kid_id"], "site", True)
    assert world["teacher"].get("/s/kid/").status_code == 404
    assert world["teacher"].get(f"/group/students/{world['kid_id']}/console").json() == []


def test_math_student_view_survives_teacher_switching_group(world):
    world["teacher"].post("/group", json={"name": "Linux", "size": 2})
    r = world["kid"].get(f"/me/tasks/{world['task']}/math")
    assert r.status_code == 200
    assert world["kid"].get("/office").json()["subject"] == "math"


def test_it_student_cannot_use_math_api(world, api):
    world["teacher"].post("/group", json={"name": "Linux", "size": 2})
    r = world["teacher"].post("/group/students", json={"login": "itkid", "name": "It"}).json()
    AccountStore(api).set_password(r["student"]["account_id"], PASS)
    it = TestClient(app)
    login(it, "itkid")
    assert it.get("/me/math/progress").status_code == 404
    assert world["teacher"].get("/group/math/heatmap").status_code == 409  # активная группа — не математика


def test_stale_answer_for_a_previous_problem_is_not_counted(world, api):
    kid, task = world["kid"], world["task"]
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    first = kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _right(pid), "problem_id": pid})
    assert first.json()["status"] == "right"
    again = kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _right(pid), "problem_id": pid})  # двойное нажатие
    assert again.status_code == 409
    from trainer.maths.trainer import Trainer
    prog = Trainer(api, load_course("math8")).progress(world["kid_id"])
    assert sum(p.attempts for p in prog.values()) == 1 and all(p.streak <= 1 for p in prog.values())


def test_tutor_discusses_the_problem_that_was_answered(world):
    from tests.fakes import reply
    fake = install_fake_llm(app, [reply({"reply": "Подумай про знак.", "done": False})])
    kid, task = world["kid"], world["task"]
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    import apps.api.maths as maths_api
    real = maths_api.math_turn
    pending = []
    app.dependency_overrides[__import__("apps.api.deps", fromlist=["x"]).runner_dep] = lambda: (lambda fn, *a: pending.append((fn, a)))
    kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _wrong(pid)})
    nxt = kid.post(f"/me/tasks/{task}/math/next").json()["problem"]["id"]  # ученик ушёл к следующей до хода тьютора
    fn, args = pending[0]
    fn(*args)
    prompt = fake.calls[0].user
    assert load_course("math8").problem(pid).text in prompt
    if load_course("math8").problem(nxt).text != load_course("math8").problem(pid).text:
        assert load_course("math8").problem(nxt).text not in prompt
    assert real is maths_api.math_turn


def test_teacher_sees_students_own_subject_and_analyze_is_409(world):
    world["teacher"].post("/group", json={"name": "Linux", "size": 2})  # активная — не математика
    board = world["teacher"].get(f"/group/students/{world['kid_id']}/board").json()
    assert board["subject"] == "math"
    r = world["teacher"].post(f"/group/students/{world['kid_id']}/tasks/{world['task']}/analyze")
    assert r.status_code == 409


# ── физика: второй курс той же группы ────────────────────────────────────────────────────────────────────────────
def _answer(course: str, problem_id: str, right: bool = True) -> str:
    p = load_course(course).problem(problem_id)
    if right:
        return p.answer.value
    return {"number": "123456", "choice": "Г" if p.answer.value != "Г" else "А"}.get(p.answer.kind, "zzz")


def _phys_task(world) -> str:
    t = world["teacher"]
    assert t.post("/lessons/load-course", json={"course": "phys8"}).json() == {"added": len(load_course("phys8").lessons)}
    phys = [x for x in t.get("/lessons").json() if x["course"] == "phys8"]
    assert phys[0]["position"] == 101 and phys[0]["title"].startswith("Урок 1.") and phys[0]["review"] is True
    t.post(f"/lessons/{phys[0]['id']}/prepare", json={})
    t.post(f"/lessons/{phys[0]['id']}/approve", json={"student_id": world["kid_id"]})
    task = next(x for x in t.get(f"/lessons/{phys[0]['id']}/tasks").json() if x["student_id"] == world["kid_id"])
    assert task["agent_key"] == "phys"
    return task["id"]


def test_physics_lesson_gives_only_physics_problems_and_the_physicist(world):
    kid, task = world["kid"], _phys_task(world)
    body = kid.get(f"/me/tasks/{task}/math").json()
    assert body["subject"] == "Физика" and body["tutor"] == "Физик"
    assert all(t["key"].startswith("ph_") for t in body["topics"])
    topics = {body["problem"]["topic"]} | {kid.post(f"/me/tasks/{task}/math/next").json()["problem"]["topic"]
                                           for _ in range(12)}
    assert all(t.startswith("ph_") for t in topics), topics


def test_math_task_never_mixes_in_physics(world):
    _phys_task(world)
    kid, task = world["kid"], world["task"]
    for _ in range(12):
        pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
        kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _answer("math8", pid)})
    topics = {kid.post(f"/me/tasks/{task}/math/next").json()["problem"]["topic"] for _ in range(12)}
    assert not any(t.startswith("ph_") for t in topics), topics
    assert kid.get(f"/me/tasks/{task}/math").json()["tutor"] == "Математик"


def test_physics_mistake_goes_to_the_physicist(world):
    fake = install_fake_llm(app, [reply({"reply": "Переведи граммы в килограммы. Сколько это?", "done": False})])
    kid, task = world["kid"], _phys_task(world)
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    r = kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _answer("phys8", pid, right=False)})
    assert r.json()["status"] == "wrong"
    msgs = kid.get(f"/me/tasks/{task}/messages").json()["messages"]
    assert msgs[-1]["author"] == "agent" and msgs[-1]["agent_key"] == "phys"
    prompt = fake.calls[0].user if hasattr(fake.calls[0], "user") else str(fake.calls[0])
    assert "НЕ НАЗЫВАТЬ" in prompt and load_course("phys8").problem(pid).text in prompt


def test_progress_and_heatmap_are_per_course(world):
    kid, task, t = world["kid"], _phys_task(world), world["teacher"]
    pid = kid.get(f"/me/tasks/{task}/math").json()["problem"]["id"]
    kid.post(f"/me/tasks/{task}/math/answer", json={"answer": _answer("phys8", pid)})
    phys = kid.get("/me/math/progress").json()["courses"][1]
    assert phys["key"] == "phys8" and [x["n"] for x in phys["lessons"]] == [1]
    assert sum(c["attempts"] for c in phys["lessons"][0]["topics"]) == 1
    default = t.get("/group/math/heatmap").json()
    assert default["course"] == "math8" and [c["subject"] for c in default["courses"]] == ["Математика", "Физика"]
    heat = t.get("/group/math/heatmap?course=phys8").json()
    assert len(heat["topics"]) == len(load_course("phys8").topics)
    me = next(s for s in heat["students"] if s["id"] == world["kid_id"])
    assert sum(c["attempts"] for c in me["cells"].values()) == 1
    assert t.get("/group/math/heatmap?course=nope").status_code == 404
    answers = t.get(f"/group/students/{world['kid_id']}/math/answers").json()
    assert answers[0]["subject"] == "Физика" and answers[0]["right_answer"] == _answer("phys8", pid)


def test_lesson_sections_and_content_per_course(world):
    t = world["teacher"]
    _phys_task(world)
    assert [(c["key"], c["subject"]) for c in t.get("/lessons/courses").json()] == [("math8", "Математика"),
                                                                                  ("phys8", "Физика")]
    lesson = next(x for x in t.get("/lessons").json() if x["course"] == "phys8")
    content = t.get(f"/lessons/{lesson['id']}/course").json()
    assert content["subject"] == "Физика" and content["topics"][0]["key"].startswith("ph_")
    assert t.post("/lessons/load-course", json={"course": "chess"}).status_code == 404
