"""Группы (2–5 мест в каждой) и их ученики. Групп может быть несколько: преподаватель работает с активной
(последней созданной или выбранной), ученик — всегда со своей. Дом ученика (том /home на сервере) — номер
home_slot, свой навсегда и общий счёт по всем группам: дома создаёт deploy.sh, их HOME_SLOTS."""
from __future__ import annotations

import secrets
from dataclasses import dataclass

from sqlalchemy import Engine, text

from trainer.accounts.models import Account
from trainer.accounts.store import AccountStore

MIN_SIZE, MAX_SIZE = 2, 5
SUBJECTS = ("it", "math")
DEFAULT_COURSES = {"math": ("math8", "phys8")}  # школьные предметы: математика и физика
HOME_SLOTS = 10  # домов на сервере: deploy.sh (HOME_SLOTS) и тома API в docker-compose.yml — столько же
# учебный пароль ssh-урока: три простых слова — ребёнку легко набрать
_WORDS = ("kot", "les", "dom", "mir", "sok", "nos", "luk", "mak", "rak", "dub", "pol", "sol", "gol", "ris", "tok",
          "zub", "led", "mel", "nit", "pir", "rog", "sad", "tik", "vek", "yod", "fen", "gid", "kit", "lom", "mag")


class GroupFull(Exception):
    """Все места заняты."""


class SeatsTaken(Exception):
    """Нельзя уменьшить группу: места заняты."""


class HomesFull(Exception):
    """На сервере нет свободного дома для нового ученика."""


@dataclass(frozen=True)
class Group:
    id: str
    name: str
    size: int
    subject: str = "it"  # it — Linux и программирование (песочница), math — курс с тренажёром задач, без песочницы
    course: str | None = None  # первый курс группы (как было до нескольких курсов)
    mastery_streak: int = 10
    courses: tuple[str, ...] = ()  # курсы группы math: у каждого свои уроки, тьютор и тепловая карта


def _group(r) -> Group:
    return Group(str(r.id), r.name, r.size, r.subject, r.course, r.mastery_streak, tuple(r.courses or ()))


@dataclass(frozen=True)
class Student:
    account_id: str
    login: str
    name: str
    seat: int
    note: str
    budget_usd: float
    lesson_password: str
    site_dir: str | None = None
    site_published: bool = False
    group_id: str = ""
    home_slot: int | None = None  # у учеников группы math дома нет


def lesson_password() -> str:
    return "-".join(secrets.choice(_WORDS) for _ in range(3))


def login_password() -> str:
    return secrets.token_urlsafe(9)  # 12 символов


def _student(r) -> Student:
    return Student(account_id=str(r.account_id), login=r.login, name=r.name, seat=r.seat, note=r.note,
                   budget_usd=float(r.budget_usd), lesson_password=r.lesson_password,
                   site_dir=r.site_dir, site_published=r.site_published,
                   group_id=str(r.group_id), home_slot=r.home_slot)


_SELECT = """SELECT gs.*, a.login, a.name FROM group_students gs JOIN accounts a ON a.id = gs.account_id"""


class GroupStore:
    def __init__(self, engine: Engine):
        self._engine = engine

    def current(self) -> Group | None:
        """Активная группа преподавателя — последняя созданная или выбранная."""
        with self._engine.connect() as c:
            r = c.execute(text("SELECT * FROM groups ORDER BY active_at DESC NULLS LAST, created_at DESC LIMIT 1")).first()
        return _group(r) if r else None

    def groups(self) -> list[Group]:
        with self._engine.connect() as c:
            return [_group(r) for r in c.execute(text("SELECT * FROM groups ORDER BY created_at"))]

    def group_of(self, account_id: str) -> Group | None:
        """Группа ученика — какая бы ни была активной у преподавателя."""
        from trainer.accounts.store import is_uuid
        if not is_uuid(account_id):
            return None
        with self._engine.connect() as c:
            r = c.execute(text("""SELECT g.* FROM groups g JOIN group_students gs ON gs.group_id = g.id
                                  WHERE gs.account_id = CAST(:a AS uuid)"""), {"a": account_id}).first()
        return _group(r) if r else None

    def activate(self, group_id: str) -> Group | None:
        from trainer.accounts.store import is_uuid
        if not is_uuid(group_id):
            return None
        with self._engine.begin() as c:
            r = c.execute(text("UPDATE groups SET active_at = clock_timestamp() WHERE id = CAST(:i AS uuid) RETURNING *"),
                          {"i": group_id}).first()
        return _group(r) if r else None

    def create(self, name: str, size: int, subject: str = "it", course: str | None = None) -> Group:
        """Новая группа сразу становится активной. У группы math по умолчанию — курсы math8 и phys8."""
        if subject not in SUBJECTS:
            raise ValueError(f"неизвестная тематика {subject!r}")
        courses = [course] if course else list(DEFAULT_COURSES.get(subject, ()))
        with self._engine.begin() as c:
            r = c.execute(text("""INSERT INTO groups (name, size, active_at, subject, course, courses)
                                  VALUES (:n, :s, clock_timestamp(), :subj, :c, :cs) RETURNING *"""),
                          {"n": name, "s": size, "subj": subject, "c": courses[0] if courses else None,
                           "cs": courses}).first()
        return _group(r)

    def resize(self, size: int, name: str | None = None) -> Group:
        group = self.current()
        if group is None:
            raise KeyError("группы нет")
        if any(s.seat > size for s in self.students(group.id)):
            raise SeatsTaken(f"места выше {size} заняты")
        with self._engine.begin() as c:
            r = c.execute(text("UPDATE groups SET size = :s, name = COALESCE(:n, name) WHERE id = :i RETURNING *"),
                          {"s": size, "n": name, "i": group.id}).first()
        return _group(r)

    def add_student(self, login: str, name: str, note: str = "") -> tuple[Account, str]:
        group = self.current()
        if group is None:
            raise KeyError("группы нет")
        taken = {s.seat for s in self.students(group.id)}
        free = [s for s in range(1, group.size + 1) if s not in taken]
        if not free:
            raise GroupFull("все места заняты")
        homes: list[int | None] = [None]  # группе math песочница не нужна — и дом тоже
        if group.subject == "it":
            with self._engine.connect() as c:
                used = {r.home_slot for r in c.execute(text("SELECT home_slot FROM group_students"))}
            homes = [h for h in range(1, HOME_SLOTS + 1) if h not in used]
            if not homes:
                raise HomesFull(f"на сервере нет свободного дома для ученика (всего {HOME_SLOTS})")
        password = login_password()
        account = AccountStore(self._engine).create_account(login, password, name=name, role="student")
        with self._engine.begin() as c:
            c.execute(text("""INSERT INTO group_students (group_id, account_id, seat, note, lesson_password, home_slot)
                              VALUES (:g, CAST(:a AS uuid), :s, :n, :p, :h)"""),
                      {"g": group.id, "a": account.id, "s": free[0], "n": note, "p": lesson_password(), "h": homes[0]})
        return account, password

    def students(self, group_id: str | None = None) -> list[Student]:
        """Ученики группы (по умолчанию — активной)."""
        if group_id is None:
            group = self.current()
            if group is None:
                return []
            group_id = group.id
        with self._engine.connect() as c:
            return [_student(r) for r in c.execute(text(_SELECT + " WHERE gs.group_id = CAST(:g AS uuid) ORDER BY gs.seat"),
                                                   {"g": group_id})]

    def student(self, account_id: str) -> Student | None:
        from trainer.accounts.store import is_uuid
        if not is_uuid(account_id):
            return None
        with self._engine.connect() as c:
            r = c.execute(text(_SELECT + " WHERE gs.account_id = CAST(:a AS uuid)"), {"a": account_id}).first()
        return _student(r) if r else None

    def student_by_login(self, login: str) -> Student | None:
        with self._engine.connect() as c:
            r = c.execute(text(_SELECT + " WHERE lower(a.login) = lower(:l)"), {"l": login}).first()
        return _student(r) if r else None

    def set_site(self, account_id: str, site_dir: str | None, published: bool) -> None:
        with self._engine.begin() as c:
            c.execute(text("""UPDATE group_students SET site_dir = :d, site_published = :p
                              WHERE account_id = CAST(:a AS uuid)"""), {"a": account_id, "d": site_dir, "p": published})

    def update_student(self, account_id: str, note: str | None = None, budget_usd: float | None = None,
                       name: str | None = None) -> None:
        with self._engine.begin() as c:
            c.execute(text("""UPDATE group_students SET note = COALESCE(:n, note), budget_usd = COALESCE(:b, budget_usd)
                              WHERE account_id = CAST(:a AS uuid)"""), {"a": account_id, "n": note, "b": budget_usd})
        if name is not None:
            AccountStore(self._engine).update(account_id, name=name)
