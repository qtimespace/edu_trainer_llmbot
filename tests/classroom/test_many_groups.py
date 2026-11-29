"""Несколько групп: преподаватель создаёт новые и переключает активную; ученик видит только свою группу; дом
ученика (том /home) закреплён за ним навсегда и не совпадает с чужим ни в какой группе."""
import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from tests.helpers import PASS, login
from trainer.accounts.store import AccountStore
from trainer.classroom.groups import GroupStore, HomesFull
from trainer.curriculum.lessons import LessonStore
from trainer.office import office


@pytest.fixture
def teacher(api):
    AccountStore(api).create_account("anna", PASS, role="teacher")
    c = TestClient(app)
    login(c, "anna")
    return c


def _add(teacher, login_: str) -> dict:
    r = teacher.post("/group/students", json={"login": login_, "name": login_})
    assert r.status_code == 200, r.text
    return r.json()["student"]


def test_new_group_becomes_active_and_teacher_switches_back(teacher):
    first = teacher.post("/group", json={"name": "Понедельник", "size": 3}).json()
    second = teacher.post("/group", json={"name": "Пятница", "size": 2})
    assert second.status_code == 200
    got = teacher.get("/group").json()
    assert got["group"]["name"] == "Пятница"
    assert [g["name"] for g in got["groups"]] == ["Понедельник", "Пятница"]
    assert teacher.post(f"/group/{first['id']}/activate").status_code == 200
    assert teacher.get("/group").json()["group"]["name"] == "Понедельник"
    assert teacher.post("/group/00000000-0000-0000-0000-000000000000/activate").status_code == 404


def test_students_belong_to_their_group_and_homes_never_clash(teacher, api):
    teacher.post("/group", json={"name": "Понедельник", "size": 3})
    a = _add(teacher, "kid1")
    teacher.post("/group", json={"name": "Пятница", "size": 2})
    b = _add(teacher, "kid2")
    assert (a["seat"], b["seat"]) == (1, 1)  # места — в своей группе
    assert a["home_slot"] != b["home_slot"]  # дом — свой у каждого
    assert [s["login"] for s in teacher.get("/group").json()["students"]] == ["kid2"]
    assert [s.login for s in GroupStore(api).students(group_id=a["group_id"])] == ["kid1"]


def test_no_free_home_on_the_server_409(teacher, api, monkeypatch):
    import trainer.classroom.groups as groups
    monkeypatch.setattr(groups, "HOME_SLOTS", 1)
    teacher.post("/group", json={"name": "g1", "size": 2})
    _add(teacher, "kid1")
    r = teacher.post("/group/students", json={"login": "kid2", "name": "x"})
    assert r.status_code == 409 and "дом" in r.json()["detail"]
    with pytest.raises(HomesFull):
        GroupStore(api).add_student("kid3", "x")


def test_lessons_are_per_group(teacher, api):
    teacher.post("/group", json={"name": "g1", "size": 2})
    LessonStore(api).create("Урок первой группы", "")
    teacher.post("/group", json={"name": "g2", "size": 2})
    LessonStore(api).create("Урок второй группы", "")
    assert [l["title"] for l in teacher.get("/lessons").json()] == ["Урок второй группы"]


def test_student_office_shows_own_group_while_another_is_active(teacher, api):
    teacher.post("/group", json={"name": "g1", "size": 2})
    kid = _add(teacher, "kid1")
    teacher.post("/group", json={"name": "g2", "size": 3})
    mine = office(api, only_student=kid["account_id"])
    assert mine["size"] == 2 and [r["student"]["id"] for r in mine["rooms"]] == [kid["account_id"]]
    assert office(api)["size"] == 3 and all(r["student"] is None for r in office(api)["rooms"])
