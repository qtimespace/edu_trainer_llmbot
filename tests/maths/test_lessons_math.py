"""Уроки группы math: программа курса загружается уроками, черновики — без модели, доска из трёх колонок."""
import pytest
from fastapi.testclient import TestClient
from trainer.accounts.store import AccountStore
from trainer.agents.seed import seed_agents
from trainer.agents.store import AgentStore
from trainer.curriculum.tasks import TaskStore

from apps.api.main import app
from tests.fakes import add_model, install_fake_llm
from tests.helpers import PASS, login


@pytest.fixture
def teacher(api):
    seed_agents(AgentStore(api))
    AccountStore(api).create_account("anna", PASS, role="teacher")
    c = TestClient(app)
    login(c, "anna")
    return c


def _math_group_with_kid(teacher) -> dict:
    assert teacher.post("/group", json={"name": "Математика", "size": 3, "subject": "math"}).status_code == 200
    r = teacher.post("/group/students", json={"login": "kid", "name": "Kid"})
    return {"id": r.json()["student"]["account_id"], "password": r.json()["password"]}


def _student(kid) -> TestClient:
    c = TestClient(app)
    login(c, "kid", kid["password"])
    return c


def test_load_course_adds_12_lessons_once(teacher):
    _math_group_with_kid(teacher)
    r = teacher.post("/lessons/load-course")
    assert r.status_code == 200 and r.json() == {"added": 12}
    lessons = teacher.get("/lessons").json()
    assert [x["title"] for x in lessons][:2] == ["Урок 1. Положительные и отрицательные числа",
                                                "Урок 2. Обыкновенные и десятичные дроби"]
    assert [x["course_lesson"] for x in lessons] == list(range(1, 13))
    assert lessons[0]["review"] is False and lessons[3]["review"] is True  # урок 4 — проверить преподавателю
    assert teacher.post("/lessons/load-course").json() == {"added": 0}


def test_load_course_refused_for_it_group(teacher):
    teacher.post("/group", json={"name": "Linux", "size": 3})
    assert teacher.post("/lessons/load-course").status_code == 409


def test_prepare_math_lesson_makes_drafts_without_llm(teacher, api):
    add_model(api)
    install_fake_llm(app, [])  # пустой сценарий: вызов модели уронил бы подготовку
    kid = _math_group_with_kid(teacher)
    teacher.post("/lessons/load-course")
    lesson = teacher.get("/lessons").json()[0]
    assert teacher.post(f"/lessons/{lesson['id']}/prepare", json={}).status_code == 202
    tasks = teacher.get(f"/lessons/{lesson['id']}/tasks").json()
    assert len(tasks) == 1 and tasks[0]["agent_key"] == "math" and tasks[0]["status"] == "draft"
    assert tasks[0]["student_id"] == kid["id"] and "складывать" in tasks[0]["statement"]
    assert teacher.get("/lessons").json()[0]["prep_status"] == "idle"
    teacher.post(f"/lessons/{lesson['id']}/approve", json={})
    teacher.post(f"/lessons/{lesson['id']}/prepare", json={})  # одобренное задание не дублируется
    assert len(teacher.get(f"/lessons/{lesson['id']}/tasks").json()) == 1


def _approved_task(teacher):
    kid = _math_group_with_kid(teacher)
    teacher.post("/lessons/load-course")
    lesson = teacher.get("/lessons").json()[0]
    teacher.post(f"/lessons/{lesson['id']}/prepare", json={})
    teacher.post(f"/lessons/{lesson['id']}/approve", json={})
    return kid, teacher.get(f"/lessons/{lesson['id']}/tasks").json()[0]


def test_math_board_has_three_stages(teacher):
    kid, task = _approved_task(teacher)
    board = _student(kid).get("/me/board").json()
    assert [s["name"] for s in board["stages"]] == ["К выполнению", "В работе", "Готово"]
    assert board["tasks"][0]["agent"]["key"] == "math"


def test_student_cannot_move_math_task_to_done_but_can_start(teacher, api):
    kid, task = _approved_task(teacher)
    s = _student(kid)
    r = s.post(f"/me/tasks/{task['id']}/move", json={"stage": "done"})
    assert r.status_code == 409 and "само" in r.json()["detail"]
    assert s.post(f"/me/tasks/{task['id']}/move", json={"stage": "work"}).status_code == 202
    t = TaskStore(api).get(task["id"])
    assert (t.status, t.stage) == ("in_progress", "work")


def test_it_board_unchanged(teacher, api):
    teacher.post("/group", json={"name": "Linux", "size": 3})
    r = teacher.post("/group/students", json={"login": "itkid", "name": "It"})
    c = TestClient(app)
    login(c, "itkid", r.json()["password"])
    names = [s["name"] for s in c.get("/me/board").json()["stages"]]
    assert names[0] == "К выполнению" and "Анализ" in names


def test_math_agent_seeded(engine):
    store = AgentStore(engine)
    seed_agents(store)
    agent = store.get("math")
    assert agent.kind == "tutor" and agent.name == "Математик"
    assert '{"reply"' in agent.system_prompt and "НИКОГДА" in agent.system_prompt
    assert "Linux" not in agent.system_prompt


def test_school_office_has_the_tutors_of_its_courses(teacher, api):
    from trainer.classroom.presence import PresenceStore
    kid, task = _approved_task(teacher)
    PresenceStore(api).ping(kid["id"])
    office = teacher.get("/office").json()
    assert office["subject"] == "math"
    assert sorted(a["key"] for a in office["rooms"][0]["agents"]) == ["math", "phys"]


def test_teacher_sees_lesson_content_with_answers(teacher):
    _math_group_with_kid(teacher)
    teacher.post("/lessons/load-course")
    lessons = teacher.get("/lessons").json()
    body = teacher.get(f"/lessons/{lessons[0]['id']}/course").json()
    assert body["n"] == 1 and body["goal"]
    assert [t["title"] for t in body["topics"]][0] == "Сравнение чисел со знаком"
    first = body["topics"][0]
    assert "числовую прямую" in first["explanation"] and first["count"] >= 25
    assert first["problems"][0]["answer"] and first["problems"][0]["text"]
    final = teacher.get(f"/lessons/{lessons[11]['id']}/course").json()
    assert final["final"] is True and final["topics"] == []


def test_lesson_content_404_for_own_lesson_and_teacher_only(teacher, api):
    _math_group_with_kid(teacher)
    own = teacher.post("/lessons", json={"title": "Свой", "description": ""}).json()
    assert teacher.get(f"/lessons/{own['id']}/course").status_code == 404
    teacher.post("/lessons/load-course")
    lesson = teacher.get("/lessons").json()[0]
    kid = TestClient(app)
    assert kid.get(f"/lessons/{lesson['id']}/course").status_code in (401, 403)
