"""Ход тьютора курса («Математик», «Физик») по заданию школьной группы.

Видит задачу, ответы ученика на неё, правильный ответ (с пометкой не называть), объяснение темы, серию по теме,
черновик и переписку. Задание не закрывает никогда: это делает только тренажёр.
"""
import logging

from pydantic import ValidationError

from trainer.agents.store import AgentStore
from trainer.classroom.groups import GroupStore
from trainer.curriculum.methodist import extract_json
from trainer.curriculum.tasks import TaskStore
from trainer.domain import Budget
from trainer.llm.wiring import build_gateway, remaining_usd
from trainer.llm_gateway.gateway import GatewayError, GatewayRequest
from trainer.tutor.engine import (
    _REASON_TEXT,
    MESSAGE_CHARS,
    MIN_TURN_USD,
    NO_BUDGET,
    POLICY,
    SOFT_ERROR,
    TutorReply,
    _cut,
    _reason,
)
from trainer.tutor.jobs import JobStore, LlmDeps
from trainer.tutor.messages import MessageStore

from .lessons import course_of_task
from .trainer import Trainer

log = logging.getLogger(__name__)
AGENT = "math"
EXPLANATION_CHARS = 3000


def _answers_on(engine, task_id: str, problem_id: str) -> list[str]:
    from sqlalchemy import text
    with engine.connect() as c:
        return [f"«{r.raw}» — {'верно' if r.status == 'right' else 'неверно' if r.status == 'wrong' else 'не разобран'}"
                for r in c.execute(text("""SELECT raw, status FROM math_answers WHERE task_id = CAST(:t AS uuid)
                                             AND problem_id = :p ORDER BY created_at"""),
                                   {"t": task_id, "p": problem_id})]


def build_prompt(deps: LlmDeps, task, trainer: Trainer, messages, problem_id: str | None = None) -> str:
    # разбираем ту задачу, на которую ученик ответил (он мог уже перейти к следующей — её ответ не показываем)
    problem = (trainer.course.problem(problem_id) if problem_id else None) or trainer.current(task)
    topic = trainer.course.topics[problem.topic]
    prog = trainer.progress(task.student_id).get(problem.topic)
    answers = _answers_on(deps.engine, task.id, problem.id)
    talk = "\n".join(f"{'Ученик' if m.author == 'student' else 'Ты' if m.author == 'agent' else 'Система'}: "
                     f"{_cut(m.text, MESSAGE_CHARS)}" for m in messages[-20:]) or "(пока не было)"
    choices = "".join(f"\n  {'АБВГДЕ'[i]}) {c}" for i, c in enumerate(problem.answer.choices))
    scratch = trainer.scratch(task).strip()
    return (f"Урок: {task.title}\nТема задачи: {topic.title}\n\n"
            f"Объяснение темы (как в учебнике ученика):\n{_cut(topic.explanation, EXPLANATION_CHARS)}\n\n"
            f"Задача ученика: {problem.text}{choices}\n"
            f"Правильный ответ (НЕ НАЗЫВАТЬ ученику, только чтобы найти ошибку): {problem.answer.value}\n"
            f"Ответы ученика на эту задачу: {'; '.join(answers) or '(ещё не отвечал)'}\n"
            f"Черновик ученика: {_cut(scratch, 1500) if scratch else '(пусто)'}\n"
            f"Серия верных ответов подряд по теме: {prog.streak if prog else 0}, "
            f"верно {prog.right if prog else 0} из {prog.attempts if prog else 0}.\n\n"
            f"Переписка:\n{talk}")


def math_turn(deps: LlmDeps, task_id: str, student_id: str, job_id: str, problem_id: str | None = None) -> None:
    """Один ход Математика. Ход уже зарегистрирован в agent_jobs (job_id); задание — в работе."""
    engine = deps.engine
    tasks, messages = TaskStore(engine), MessageStore(engine)
    ok = False

    def wait_student() -> None:
        try:
            tasks.set_status(task_id, "waiting_student")
        except ValueError:  # задание успело закрыться (тренажёр) — статус не трогаем
            pass

    try:
        task = tasks.get(task_id)
        student = GroupStore(engine).student(student_id)
        course = course_of_task(engine, task)
        agent = AgentStore(engine).get(course.agent if course else AGENT)
        left = remaining_usd(engine, student_id, student.budget_usd)
        if left < MIN_TURN_USD:
            messages.add(task_id, "system", NO_BUDGET)
            wait_student()
            ok = True
            return
        trainer = Trainer(engine, course)
        prompt = build_prompt(deps, task, trainer, messages.for_task(task_id), problem_id)
        try:
            resp = build_gateway(engine, deps.settings, student_id=student_id, providers=deps.providers).execute(
                GatewayRequest(task_id=task_id, agent=agent.key, policy=POLICY, capabilities=[],
                               system=agent.system_prompt, user=prompt,
                               budget=Budget(max_input_tokens=32000, max_output_tokens=1500,
                                             max_usd=min(agent.max_usd_per_call, left)),
                               route=agent.route or None))
            answer = TutorReply.model_validate(extract_json(resp.text))
        except (GatewayError, ValueError, ValidationError) as e:
            reason = _reason(e)
            log.warning("ход Математика по заданию %s не удался: %s", task_id, reason)
            messages.add(task_id, "system", _REASON_TEXT.get(reason, SOFT_ERROR), meta={"reason": reason})
            wait_student()
            return
        messages.add(task_id, "agent", answer.reply, agent_key=agent.key,
                     meta={"model": resp.model_key, "cost_usd": resp.cost_usd, "model_done": answer.done})
        wait_student()
        ok = True
    except Exception:
        log.exception("ход Математика по заданию %s упал", task_id)
        try:
            messages.add(task_id, "system", SOFT_ERROR)
            wait_student()
        except Exception:  # noqa: BLE001
            pass
    finally:
        JobStore(engine).finish(job_id, ok)
