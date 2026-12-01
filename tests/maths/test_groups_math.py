"""Тематика группы: math — свой курс, ученикам не выдаётся дом (песочница не нужна)."""
import pytest
from fastapi.testclient import TestClient
from trainer.accounts.store import AccountStore
from trainer.classroom.groups import GroupStore
from trainer.curriculum.lessons import LessonStore

from apps.api.main import app
from tests.helpers import PASS, login


@pytest.fixture
def teacher(api):
    AccountStore(api).create_account("anna", PASS, role="teacher")
    c = TestClient(app)
    login(c, "anna")
    return c


def test_math_group_is_created_with_course(engine):
    g = GroupStore(engine).create("Математика", 3, subject="math")
    assert (g.subject, g.course, g.mastery_streak) == ("math", "math8", 10)
    assert g.courses == ("math8", "phys8")  # школьные предметы: математика и физика


def test_existing_style_group_is_it(engine):
    g = GroupStore(engine).create("Linux", 3)
    assert (g.subject, g.course) == ("it", None)
    assert GroupStore(engine).current().subject == "it"


def test_math_student_gets_no_home_and_homes_stay_free(engine, monkeypatch):
    from trainer.classroom import groups
    monkeypatch.setattr(groups, "HOME_SLOTS", 1)
    store = GroupStore(engine)
    store.create("Linux", 2)
    store.add_student("kid1", "Kid")
    store.create("Математика", 2, subject="math")
    account, _ = store.add_student("mathkid", "Math")  # домов больше нет — математике и не нужен
    assert store.student(account.id).home_slot is None
    store.add_student("mathkid2", "Math2")


def test_group_of_returns_students_own_group_after_switch(engine):
    store = GroupStore(engine)
    math = store.create("Математика", 2, subject="math")
    account, _ = store.add_student("mathkid", "Math")
    store.create("Linux", 2)
    assert store.current().subject == "it"
    own = store.group_of(account.id)
    assert own.id == math.id and own.subject == "math"
    assert store.group_of("not-a-uuid") is None


def test_lesson_keeps_course_lesson(engine):
    GroupStore(engine).create("Математика", 2, subject="math")
    lesson = LessonStore(engine).create("Урок 1", "цель", course_lesson=1)
    assert LessonStore(engine).get(lesson.id).course_lesson == 1
    assert LessonStore(engine).create("Свой урок", "").course_lesson is None


def test_api_creates_math_group(teacher):
    r = teacher.post("/group", json={"name": "Математика", "size": 3, "subject": "math"})
    assert r.status_code == 200, r.text
    got = teacher.get("/group").json()
    assert got["group"]["subject"] == "math" and got["group"]["course"] == "math8"
    assert got["groups"][0]["subject"] == "math"
    assert teacher.post("/group", json={"name": "x", "size": 3, "subject": "art"}).status_code == 422
