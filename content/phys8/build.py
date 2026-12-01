"""Сборка курса phys8 «Физика. 8 класс» (по Пёрышкину, с повторением 7 класса) → packages/trainer/maths/courses/phys8.json.

Курс по частям: parts/partN.yaml — уроки, темы с объяснениями (и задачи, написанные руками, если есть),
parts/genN.py — генераторы задач gen_<ключ темы>(rng) с пересчётом ответа (см. common.py). Каждая задача
проверяется как в math8 (_problem_errors), весь курс — validate. Зерно у каждой темы своё — сборка повторяема.
Ключи тем — с префиксом ph_ (ответы учеников по всем курсам лежат в одной таблице).

Запуск: python -m uv run python content/phys8/build.py [путь.json]
Только свои части (проверка при написании): PHYS8_PARTS=1,3 … build.py /tmp/phys8-part1.json
"""
import importlib.util
import json
import os
import random
import sys
from pathlib import Path

import yaml
from trainer.maths.course import COURSES, Course, Problem, _problem_errors, validate

HERE = Path(__file__).parent
PARTS = HERE / "parts"
PER_TOPIC = 30
KEY, TITLE = "phys8", "Физика. 8 класс · с повторением 7 класса"
sys.path.insert(0, str(HERE))  # генераторы импортируют common


def _generators(path: Path) -> dict:
    spec = importlib.util.spec_from_file_location(f"phys8_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {name[4:]: fn for name, fn in vars(module).items() if name.startswith("gen_") and callable(fn)}


def load_parts() -> tuple[list[dict], dict[str, dict], list[dict], dict]:
    lessons, topics, problems, gens = [], {}, [], {}
    only = {x.strip() for x in os.environ.get("PHYS8_PARTS", "").split(",") if x.strip()}
    for path in sorted(PARTS.glob("part*.yaml")):
        if only and path.stem.removeprefix("part") not in only:
            continue
        source = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        lessons += source.get("lessons", [])
        for key, t in (source.get("topics") or {}).items():
            if not key.startswith("ph_"):
                raise SystemExit(f"{path.name}: тема {key} — ключ должен начинаться с ph_")
            if key in topics:
                raise SystemExit(f"{path.name}: тема {key} уже есть в другой части")
            topics[key] = {"key": key, **t}
        problems += [{"source": "file", **p} for p in source.get("problems") or []]
        gen_path = PARTS / path.name.replace("part", "gen").replace(".yaml", ".py")
        if gen_path.exists():
            gens.update(_generators(gen_path))
    lessons.sort(key=lambda lesson: lesson["n"])
    return lessons, topics, problems, gens


def build() -> Course:
    lessons, topics, raw_problems, gens = load_parts()
    problems = [Problem.model_validate(p) for p in raw_problems]
    topic_models = Course.model_validate({"key": KEY, "title": TITLE, "lessons": lessons, "topics": topics,
                                          "problems": []}).topics
    for key in topics:
        gen = gens.get(key)
        if gen is None:
            continue
        rng = random.Random(f"{KEY}:{key}")
        texts = {p.text for p in problems if p.topic == key}
        have = len([p for p in problems if p.topic == key])
        i = tries = 0
        while have < PER_TOPIC and tries < 20000:
            tries += 1
            out = gen(rng)
            if out is None:
                continue
            text, answer, calc, fig = (*out, None) if len(out) == 3 else out
            if text in texts:
                continue
            problem = Problem(id=f"{key}-g{i:02d}", topic=key, text=text, answer=answer, calc=calc, figure=fig)
            errors = _problem_errors(problem, topic_models)
            if errors:
                print("пропущена:", errors, file=sys.stderr)
                continue
            texts.add(text)
            problems.append(problem)
            i += 1
            have += 1
    course = Course.model_validate({"key": KEY, "title": TITLE, "subject": "Физика", "agent": "phys",
                                    "lessons": lessons, "topics": topics, "problems": [p.model_dump() for p in problems]})
    errors = validate(course)
    if errors:
        raise SystemExit("курс не прошёл проверку:\n" + "\n".join(errors))
    return course


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else COURSES / f"{KEY}.json"
    course = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(course.model_dump(mode="json"), ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"{out}: уроков {len(course.lessons)}, тем {len(course.topics)}, задач {len(course.problems)}")


if __name__ == "__main__":
    main()
