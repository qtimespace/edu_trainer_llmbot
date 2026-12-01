"""Офис группы: комната на место; свет и агенты — только когда ученик в сети; что делает каждый агент."""
from sqlalchemy import Engine, text

from trainer.agents.store import AgentStore
from trainer.classroom.groups import GroupStore
from trainer.classroom.presence import PresenceStore
from trainer.curriculum.flow import MATH_FLOW, FlowStore, agent_for
from trainer.curriculum.tasks import TaskStore
from trainer.tutor.jobs import JobStore


def _last_replies(engine: Engine, student_id: str) -> dict[str, str]:
    with engine.connect() as c:
        rows = c.execute(text("""SELECT DISTINCT ON (m.agent_key) m.agent_key, m.text
                                 FROM task_messages m JOIN tasks t ON t.id = m.task_id
                                 WHERE t.student_id = CAST(:s AS uuid) AND m.author = 'agent'
                                 ORDER BY m.agent_key, m.created_at DESC"""), {"s": student_id})
        return {r.agent_key: r.text for r in rows}


def _agent_state(agent_key: str, tasks: list, running_tasks: set[str], lead: dict[str, str]) -> tuple[str, object]:
    mine = [t for t in tasks if lead[t.id] == agent_key]  # задание ведёт агент его этапа
    for t in mine:
        if t.id in running_tasks:
            return "typing", t
    for t in mine:
        if t.status == "waiting_student":
            return "waiting", t
    active = [t for t in mine if t.status == "in_progress"]
    if active:
        return "idle", active[0]
    done = [t for t in mine if t.status == "done"]
    if done and not any(t.status == "todo" for t in mine):
        return "done", done[-1]
    return "idle", None


def room_for(engine: Engine, student, online: bool, tutors, flow=None) -> dict:
    room = {"seat": student.seat, "student": {"id": student.account_id, "name": student.name},
            "online": online, "lights": online, "agents": []}
    if not online:
        return room
    tasks = TaskStore(engine).for_student(student.account_id)
    running = {j.task_id for j in JobStore(engine).running(student.account_id) if j.task_id}
    replies = _last_replies(engine, student.account_id)
    flow, keys = flow or FlowStore(engine).get(), {a.key for a in tutors}
    lead = {t.id: agent_for(t, flow, keys) for t in tasks}
    for agent in tutors:
        state, task = _agent_state(agent.key, tasks, running, lead)
        room["agents"].append({"key": agent.key, "name": agent.name, "state": state,
                               "task": {"id": task.id, "title": task.title, "status": task.status} if task else None,
                               "last_reply": replies.get(agent.key)})
    return room


def office(engine: Engine, only_student: str | None = None) -> dict:
    store = GroupStore(engine)
    group = store.current()
    if only_student is not None:  # ученик видит свою группу, какая бы ни была активной у преподавателя
        me = store.student(only_student)
        group = next((g for g in store.groups() if me and g.id == me.group_id), None)
    if group is None:
        return {"size": 0, "rooms": []}
    students = {s.seat: s for s in store.students(group.id)}
    presence = PresenceStore(engine)
    online = presence.online([s.account_id for s in students.values()])
    # куда смотрит вкладка ученика — только преподавателю (табличка кабинета)
    attention = presence.current(list(online)) if only_student is None else {}
    tutors = AgentStore(engine).list(kind="tutor", enabled_only=True)
    math = group.subject == "math"  # у школьной группы в комнате — тьюторы её курсов, у остальных — их команда
    from trainer.maths.course import load_course
    from trainer.maths.lessons import COURSE_AGENTS, group_courses
    own = {load_course(k).agent for k in group_courses(group)}
    tutors = [a for a in tutors if (a.key in own if math else a.key not in COURSE_AGENTS)]
    flow = MATH_FLOW if math else FlowStore(engine).get()
    rooms = []
    for seat in range(1, group.size + 1):
        student = students.get(seat)
        if only_student is not None and (student is None or student.account_id != only_student):
            continue
        if student is None:
            rooms.append({"seat": seat, "student": None, "online": False, "lights": False, "agents": []})
        else:
            room = room_for(engine, student, student.account_id in online, tutors, flow)
            if student.account_id in attention:
                room["attention"] = attention[student.account_id]
            rooms.append(room)
    return {"size": group.size, "group": group.name, "subject": group.subject, "rooms": rooms}
