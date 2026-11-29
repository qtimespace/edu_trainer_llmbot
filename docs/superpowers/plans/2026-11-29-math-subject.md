# Тематика «Математика» — план работ

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** группа с тематикой `math`: уроки из курса `math8` (часть 1), объяснение темы, тренажёр задач с проверкой ответа программой, освоение темы по 10 верным подряд, тьютор «Математик» на ошибках, тепловая карта — без песочницы.

**Architecture:** курс — JSON в пакете (`trainer/maths/courses/math8.json`), собирается скриптом `content/math8/build.py` из исходника тем и генераторов задач и проверяется тестом. Математическое задание — обычная запись `tasks` (доска, одобрение, чат), а тренажёр (`trainer/maths/trainer.py`) хранит ответы и прогресс в своих таблицах и сам переводит задание в `done`. Ответ сверяет `trainer/maths/answers.py` (sympy, с белым списком ввода).

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy `text()`, Alembic, sympy; Next.js 16 + vitest.

**Spec:** `docs/superpowers/specs/2026-11-29-math-subject-design.md`

## Global Constraints

- Python 3.12; `sympy` — новая зависимость (`python -m uv add sympy`); SQL — `text()`; миграция `0008`.
- Пакет — `trainer.maths` (не `math`: не путать со стандартным модулем).
- Всё, что видит ученик, — по-русски, на «ты».
- Ученик никогда не получает правильный ответ, `calc`, чужие карты и задачи, которые ему не выдавались.
- Задание `math` в `done` — только программой: все темы урока освоены (урок 12 — 20 верных подряд в уроке).
- Порог освоения — `groups.mastery_streak`, по умолчанию 10.
- Группа `it` работает как раньше; существующие ученики сохраняют дом.
- Ввод ученика в `sympy.parse_expr` — только после белого списка; длина ≤ 100; показатель степени ≤ 10; без «^» в показателе.
- vitest — из пути с заглавной `G:`.

## Review Focus

1. Ввод вида `2**99999999`, `9^9^9`, `__import__('os')`, 5000 символов — ответ «не понял ответ», без зависания и без выполнения кода (тест в Task 1).
2. Ученик отвечает дважды параллельно / повторно шлёт верный ответ на ту же задачу — серия растёт один раз (тест в Task 5).
3. Ученик запрашивает задачу или отвечает по чужому заданию или заданию-черновику — 404 (тест в Task 7).
4. Ученик группы `math` открывает WebSocket терминала или «Пересоздать сервер» — отказ, контейнер не создаётся (тест в Task 7).
5. Переключение группы преподавателем не меняет то, что видит ученик `math` (своя тематика из своей группы) (тест в Task 7).

---

### Task 1: Сверка ответа

**Files:**
- Create: `packages/trainer/maths/__init__.py`, `packages/trainer/maths/answers.py`
- Modify: `pyproject.toml`, `uv.lock` (sympy)
- Test: `tests/maths/__init__.py`, `tests/maths/test_answers.py`

**Interfaces:**
- Produces:
  - `Answer` (pydantic): `kind: Literal["number","expr","choice","word","tuple"]`, `value: str`, `vars: list[str] = []`, `form: Literal["any","expanded"] = "any"`, `choices: list[str] = []`, `words: list[str] = []`, `units: list[str] = []`, `ordered: bool = True`.
  - `Verdict` (dataclass): `status: Literal["right","wrong","unclear","form"]`, `hint: str = ""`.
  - `check(answer: Answer, raw: str) -> Verdict`.
  - `parse_number(s: str) -> sympy.Rational | None` (для генератора и теста курса).

- [ ] **Step 1: тесты**

```python
@pytest.mark.parametrize("raw", ["3/2", "1,5", "1.5", "1 1/2", " 1,50 "])
def test_number_forms_are_equal(raw): assert check(Answer(kind="number", value="3/2"), raw).status == "right"
def test_number_minus_signs(): assert check(Answer(kind="number", value="-13"), "−13").status == "right"
def test_number_units_and_degrees():
    a = Answer(kind="number", value="120", units=["°", "градусов"])
    assert check(a, "120°").status == "right" and check(a, "120 градусов").status == "right"
def test_number_wrong(): assert check(Answer(kind="number", value="-5"), "5").status == "wrong"
def test_expr_equivalent(): assert check(Answer(kind="expr", value="7-x", vars=["x"]), "−x + 7").status == "right"
def test_expr_implicit_mult(): assert check(Answer(kind="expr", value="3*a-12", vars=["a"]), "3a − 12").status == "right"
def test_expr_expanded_rejects_brackets():
    a = Answer(kind="expr", value="3*a-12", vars=["a"], form="expanded")
    assert check(a, "3(a-4)").status == "form"
    assert check(a, "3a-4a+a-12+3a").status == "form"  # подобные не приведены
def test_expr_unknown_variable_is_unclear(): assert check(Answer(kind="expr", value="x+1", vars=["x"]), "y+1").status == "unclear"
def test_choice_letter_or_text():
    a = Answer(kind="choice", value="Б", choices=["−7", "−3", "−10", "−12"])
    assert check(a, "б").status == "right" and check(a, "-3").status == "right" and check(a, "А").status == "wrong"
def test_word_normalized(): assert check(Answer(kind="word", value="острый", words=["острый"]), " Острый ").status == "right"
def test_word_yo(): assert check(Answer(kind="word", value="нет решений", words=["нет решений", "нет корней"]), "НЕТ КОРНЕЙ").status == "right"
def test_tuple_point(): assert check(Answer(kind="tuple", value="2;-3"), "(2; −3)").status == "right"
def test_tuple_point_order_matters(): assert check(Answer(kind="tuple", value="2;-3"), "(-3; 2)").status == "wrong"
def test_tuple_roots_any_order(): assert check(Answer(kind="tuple", value="2;-3", ordered=False), "-3; 2").status == "right"
@pytest.mark.parametrize("raw", ["2**99999999", "9^9^9", "__import__('os')", "x" * 5000, "", "1/0"])
def test_hostile_input_is_unclear_fast(raw):
    t = time.monotonic()
    assert check(Answer(kind="expr", value="x", vars=["x"]), raw).status == "unclear"
    assert time.monotonic() - t < 2
```

- [ ] **Step 2:** `python -m uv run pytest tests/maths/test_answers.py -q` → FAIL (нет модуля).
- [ ] **Step 3:** реализовать. Нормализация: «−–» → «-», «×·» → «*», «:» → «/», запятая-разделитель дроби → точка (в `tuple` разделитель «;»). Белый список регуляркой (цифры, `vars`, `+-*/^().` пробел), затем `parse_expr(..., transformations=standard+implicit_multiplication_application+convert_xor, global_dict={"Symbol": Symbol, "Integer": Integer, "Rational": Rational, "Float": Float}, local_dict={v: Symbol(v)})`; `Float` → `nsimplify(rational=True)`; показатели проверить обходом дерева (`Pow` с показателем — не целое ≤ 10 → unclear); любое исключение → unclear. `expanded`: в исходной строке нет «(» перед/после переменной-множителя (после нормализации `expand(e) == e` структурно и `len(Add.make_args(e))` равно числу слагаемых, записанных учеником) — точный способ на усмотрение, тесты выше обязательны. `hint` для `form`: «Ответ верный по смыслу, но упрости до конца: раскрой скобки и приведи подобные.»; для `unclear`: «Не понял ответ — запиши его иначе, например 5/6 или 3a − 12.»
- [ ] **Step 4:** тест → PASS.
- [ ] **Step 5:** commit `feat(maths): answer checker — numbers, expressions, choices, words, tuples; hostile input is unclear`.

### Task 2: Формат курса и курс уроков 1, 2, 3, 9

**Files:**
- Create: `packages/trainer/maths/course.py`, `content/math8/source.yaml` (уроки, темы, объяснения, задачи из документа), `content/math8/build.py` (генераторы → JSON), `packages/trainer/maths/courses/math8.json`
- Test: `tests/maths/test_course.py`

**Interfaces:**
- Consumes: `Answer`, `check`, `parse_number` (Task 1).
- Produces:
  - `Figure` (pydantic): `points: dict[str, tuple[float, float]]`, `segments: list[tuple[str, str]] = []`, `labels: dict[str, str] = {}` (ключ — «AB» для отрезка), `angles: list[FigAngle] = []` (`at`, `a`, `b`: имена точек, `label: str = ""`, `right: bool = False`), `show_points: bool = True`. Все имена в `segments`/`labels`/`angles` — из `points` (проверяет `validate`).
  - `Problem` (pydantic): `id: str`, `topic: str`, `text: str`, `answer: Answer`, `calc: str = ""`, `source: Literal["file","methodist"]`, `figure: Figure | None = None`.
  - `Topic`: `key: str`, `title: str`, `grade: int`, `prereqs: list[str]`, `explanation: str` (может содержать `[[figure:<ключ>]]`), `figures: dict[str, Figure] = {}`.
  - `CourseLesson`: `n: int`, `title: str`, `part: int`, `goal: str`, `topics: list[str]`, `review: bool = False`, `final: bool = False` (урок 12).
  - `Course`: `key`, `title`, `lessons`, `topics: dict[str, Topic]`, `problems: list[Problem]`; методы `problems_for(topic) -> list[Problem]`, `problem(id) -> Problem | None`, `lesson(n) -> CourseLesson | None`, `pool_topics(lesson_ns: list[int]) -> set[str]` (темы уроков + все опоры, транзитивно).
  - `load_course(key: str) -> Course` (кэш, читает `courses/<key>.json`), `validate(course: Course) -> list[str]` (список ошибок).

- [ ] **Step 1: тесты**

```python
def test_math8_is_valid(): assert validate(load_course("math8")) == []
def test_every_problem_answer_matches_calc():
    for p in load_course("math8").problems:
        if p.calc: assert check(p.answer, str(sympify_calc(p.calc))).status == "right", p.id
def test_each_topic_has_25_problems_and_unique_ids(): ...  # validate это проверяет; отдельный тест — на validate с искусственным курсом: 24 задачи → ошибка
def test_prereqs_exist_and_acyclic(): ...  # validate на курсе с циклом a→b→a → ошибка
def test_choice_answer_is_among_choices(): ...  # validate на задаче с value="Д" → ошибка
def test_part1_lessons_1_2_3_9_present():
    c = load_course("math8"); assert [c.lesson(n).title for n in (1, 2, 3, 9)] == [
        "Положительные и отрицательные числа", "Обыкновенные и десятичные дроби", "Алгебраические выражения", "Углы и параллельные прямые"]
def test_file_problems_kept(): # задачи из документа преподавателя (например, «−9 + (−4)» → −13) есть с source="file"
def test_build_is_reproducible(): # запуск build.py в tmp даёт тот же JSON, что в пакете
```

- [ ] **Step 2:** тест → FAIL.
- [ ] **Step 3:** `course.py` и `build.py`. Исходник `source.yaml`: уроки 1–12 по плану документа (названия как в таблице «Часть 1»), для уроков 1, 2, 3, 9 — мелкие темы, объяснения (теория и разобранные примеры из документа, простым языком, по шагам), все задачи из документа (самостоятельная, тест как `choice`, домашнее) c `source: file`. Генераторы в `build.py` — функция на тему `gen_<topic>(rng) -> (text, Answer, calc)`, `random.Random(<зерно>)`, добивают до 30 задач на тему, без повторов текста; ответ задачи из генератора — из `calc` через sympy. Урок 9 «Углы и параллельные прямые» — материал урока «Углы и прямые» документа (виды углов — `word`, смежные/вертикальные — `number` с единицами «°»); текстовые рисунки углов заменяются на `figure` (в объяснении — `[[figure:…]]`, у геометрических задач генератора — свой чертёж с подписями). `validate` также проверяет: каждая метка `[[figure:k]]` есть в `figures` темы, имена точек чертежа существуют. Уроки 4–8, 10–12 в этой задаче — только заголовки без тем (тест `validate` разрешает урок без тем, если `review: true` и урок помечен `draft: true`; Task 3 их наполнит). JSON — `ensure_ascii=False, indent=1, sort_keys=True`.
- [ ] **Step 4:** тест → PASS.
- [ ] **Step 5:** commit `feat(maths): course format and math8 lessons 1, 2, 3, 9 with verified problem bank`.

### Task 3: Курс — уроки 4–8, 10–12

**Files:** Modify: `content/math8/source.yaml`, `content/math8/build.py`, `packages/trainer/maths/courses/math8.json`; Test: `tests/maths/test_course.py`.

- [ ] **Step 1: тест** `test_all_part1_lessons_have_topics`: у каждого из 12 уроков есть темы; `review` — `True` у 4–8, 10–12 и `False` у 1, 2, 3, 9; урок 12 — `final: True`, `topics == []`; убрать допуск `draft` из `validate`.
- [ ] **Step 2:** → FAIL.
- [ ] **Step 3:** темы, объяснения и генераторы: 4 «Степени и их свойства» (значение степени, произведение/частное/степень степени — `number`/`expr`), 5 «Одночлены, многочлены и формулы» (приведение подобных, умножение одночлена на многочлен, (a±b)², a²−b² — `expr` `expanded`), 6 «Линейные уравнения» (`number`; «нет корней»/«любое число» — `word`), 7 «Текстовые задачи» (`number` с единицами), 8 «Координатная плоскость и функции» (координаты точки — `tuple`; значение линейной функции — `number`), 10 «Треугольники и их свойства» (сумма углов, равнобедренный — `number` «°»), 11 «Признаки равенства треугольников» (`choice`/`word`: какой признак), 12 «Итоговое повторение» (`final: True`, без тем). Опоры — на темы уроков 1–3 (например, «линейные уравнения» → «подобные слагаемые», «действия со знаками»).
- [ ] **Step 4:** `python -m uv run pytest tests/maths -q` → PASS.
- [ ] **Step 5:** commit `feat(maths): math8 lessons 4–8, 10–12 (to be checked by the teacher)`.

### Task 4: Схема и тематика группы

**Files:**
- Create: `infra/migrations/versions/0008_math_subject.py`
- Modify: `packages/trainer/classroom/groups.py`, `packages/trainer/curriculum/lessons.py`, `apps/api/group.py`, `tests/conftest.py` (TABLES)
- Test: `tests/maths/test_groups_math.py`

**Interfaces:**
- Produces:
  - Миграция: `groups.subject TEXT NOT NULL DEFAULT 'it' CHECK (subject IN ('it','math'))`, `groups.course TEXT`, `groups.mastery_streak INT NOT NULL DEFAULT 10 CHECK (mastery_streak BETWEEN 3 AND 50)`; `group_students.home_slot` — `DROP NOT NULL` (уникальный индекс остаётся); `lessons.course_lesson INT`; таблицы
    `math_answers (id uuid pk, student_id uuid → accounts cascade, task_id uuid → tasks cascade, problem_id text, topic text, raw text, status text check in ('right','wrong','unclear','form'), counted bool, created_at timestamptz default clock_timestamp())`,
    `math_progress (student_id, course text, topic text, attempts int, right_ cnt int, streak int, mastered_at timestamptz null, PRIMARY KEY (student_id, course, topic))`,
    `math_current (task_id uuid pk → tasks cascade, problem_id text, tries int default 0, final_streak int default 0)`.
  - `Group` получает `subject: str = "it"`, `course: str | None = None`, `mastery_streak: int = 10`.
  - `GroupStore.create(name, size, subject: str = "it", course: str | None = None) -> Group` (`math` без курса → `course="math8"`).
  - `GroupStore.group_of(account_id: str) -> Group | None` — группа ученика.
  - `add_student` в группе `math` не выдаёт дом (`home_slot = NULL`) и не бросает `HomesFull`.
  - `Lesson.course_lesson: int | None`; `LessonStore.create(title, description, course_lesson: int | None = None)`.
  - API: `GroupBody.subject: Literal["it","math"] = "it"`; `GET /group` отдаёт `subject`, `course` в `group` и в `groups`.

- [ ] **Step 1: тесты**: `test_math_group_is_created_with_course` (subject `math`, course `math8`, streak 10); `test_math_student_gets_no_home_and_homes_stay_free` (10 учеников `it` + 1 `math` → без `HomesFull`, у `math` `home_slot is None`); `test_group_of_returns_students_own_group_after_switch`; `test_existing_group_is_it` (созданная без subject → `it`); API `POST /group {"subject":"math"}` → 200, `GET /group` → `group.subject == "math"`.
- [ ] **Step 2:** → FAIL. **Step 3:** реализовать. **Step 4:** `python -m uv run pytest tests/maths tests/classroom -q` → PASS.
- [ ] **Step 5:** commit `feat(maths): group subject (it/math), math students without a home, schema for answers and progress`.

### Task 5: Тренажёр — выбор задачи, ответ, освоение

**Files:** Create: `packages/trainer/maths/trainer.py`; Test: `tests/maths/test_trainer.py`.

**Interfaces:**
- Consumes: `Course`, `check`, `Verdict`; таблицы Task 4; `TaskStore`, `LessonStore`, `GroupStore.group_of`.
- Produces:
  - `TOPIC_SHARE = (0.6, 0.3, 0.1)`; `FINAL_STREAK = 20`; `REPEAT_GAP = 5`.
  - `class Trainer(engine, course: Course, rng: random.Random | None = None)`:
    - `current(task) -> Problem` — текущая задача задания (выбирает и сохраняет в `math_current`, если нет);
    - `next(task) -> Problem` — новая задача (после ошибки — та же тема, другая задача);
    - `answer(task, raw: str) -> AnswerResult` — dataclass `status`, `hint`, `topic`, `streak`, `mastered_now: bool`, `task_done: bool`, `counted: bool`;
    - `progress(student_id) -> dict[str, TopicProgress]` (`attempts`, `right`, `streak`, `mastered`, `recent: list[bool]` — последние 10);
    - `lesson_topics(task) -> list[str]`.
  - Правила: учитывается (`counted`) только первый ответ `right`/`wrong` на задачу; `unclear`/`form` не учитываются и не меняют серию; `right` → серия+1, при серии ≥ `mastery_streak` — `mastered_at = now()`; `wrong` → серия 0, `mastered_at = NULL`; после `right` текущая задача сменяется; после `wrong` остаётся (ответы на неё больше не учитываются) до `next`. Задание `done` (через `TaskStore.set_status(..., "done")` + `set_stage(DONE)`), когда все `lesson_topics` освоены; урок `final` — когда `final_streak` ≥ 20 (серия верных учтённых ответов в этом задании). Первый учтённый ответ переводит `todo` → `in_progress`. Ответ и обновление прогресса — одна транзакция с `SELECT … FOR UPDATE` строки `math_current`.
  - Выбор: пул — `course.pool_topics(уроки ученика с не-draft заданиями)`; доли `TOPIC_SHARE` между (темы урока задания, неосвоенные прочие, освоенные); пустая доля — её вес другим; внутри доли вес темы `1 + ошибки в последних 10`; урок `final` — все темы части 1, вес по слабости; задача — не решённая верно этим учеником; неверная — не из последних `REPEAT_GAP`; кончились — самая давняя.

- [ ] **Step 1: тесты** (курс-заглушка из 3 тем по 30 задач, `rng=Random(1)`):
  `test_ten_right_in_a_row_masters_topic`; `test_wrong_resets_streak_and_unmasters`; `test_repeat_answer_counts_once` (верно, ещё раз то же — серия +1 один раз); `test_unclear_and_form_do_not_touch_streak`; `test_task_done_when_all_lesson_topics_mastered` (status `done`); `test_mixes_prereq_topics` (из 200 выборов есть задачи темы-опоры и темы урока чаще остальных); `test_mastered_topic_returns_rarely` (доля освоенных ≈ 10% ± 5); `test_does_not_repeat_solved_problem`; `test_after_wrong_next_is_same_topic_other_problem`; `test_final_lesson_done_after_20_in_a_row`; `test_parallel_answers_count_once` (два потока `answer` на одну задачу → `attempts` +1).
- [ ] **Step 2:** → FAIL. **Step 3:** реализовать. **Step 4:** → PASS.
- [ ] **Step 5:** commit `feat(maths): trainer — mixed problem choice, answers, mastery after N in a row, task done by the program`.

### Task 6: Уроки, подготовка и доска группы math

**Files:** Modify: `apps/api/lessons.py`, `packages/trainer/curriculum/methodist.py` (ветка для `math`), `packages/trainer/curriculum/flow.py`, `apps/api/board.py`, `packages/trainer/agents/seed.py`; Test: `tests/maths/test_lessons_math.py`.

**Interfaces:**
- Produces:
  - `POST /lessons/load-course` (преподаватель; только активная группа `math`, иначе 409) → `{"added": int}`; создаёт уроки курса с `course_lesson`, `title` «Урок N. Название», `description` = цель, `position = N`; повторный вызов добавляет только отсутствующие.
  - «Подготовить задания» (`POST /lessons/{id}/prepare`) для урока с `course_lesson` — без модели, синхронно: каждому ученику (или одному) черновик с `agent_key="math"`, `title` = название урока, `statement` = цель урока (+ «проверить преподавателю», видно только преподавателю — в `for_teacher` поле `review`).
  - `MATH_FLOW: Flow` — этапы `todo` «К выполнению», `work` «В работе», `done` «Готово»; переходы `todo→work`, `work→todo`; в `done` — только программой. `flow_for(engine, student_id) -> Flow`: для учеников группы `math` — `MATH_FLOW`, иначе `FlowStore.get()`. Доска ученика и `move` используют `flow_for`; перенос в `done` для `math` → 409 «в «Готово» задание попадёт само, когда освоишь все темы».
  - Сид агента `math` (вид `tutor`, имя «Математик», промпт по спеке: простой язык, шаги, на «ты», при ошибке — найти шаг, объяснить правило на другом примере, наводящий вопрос, **никогда не называть ответ и не писать решение текущей задачи**; ответ — JSON `{"reply": "...", "done": false}`).

- [ ] **Step 1: тесты**: `test_load_course_adds_12_lessons_once`; `test_load_course_refused_for_it_group` (409); `test_prepare_math_lesson_makes_drafts_without_llm` (у каждого ученика черновик `agent_key == "math"`, модель не вызвана — fake без скрипта); `test_math_board_has_three_stages`; `test_student_cannot_move_math_task_to_done` (409); `test_it_board_unchanged`; `test_math_agent_seeded`.
- [ ] **Step 2:** → FAIL. **Step 3:** реализовать. **Step 4:** → PASS (+ `tests/curriculum tests/tutor` зелёные).
- [ ] **Step 5:** commit `feat(maths): load the course as lessons, drafts without the model, three-column board`.

### Task 7: API тренажёра, ход тьютора, отказ песочницы

**Files:** Create: `apps/api/maths.py`, `packages/trainer/maths/tutor.py`; Modify: `apps/api/main.py`, `apps/api/terminal.py`, `apps/api/sandbox.py`, `apps/api/sites.py`, `apps/api/review.py`, `apps/api/tasks.py`; Test: `tests/maths/test_api_math.py`, `tests/maths/test_math_tutor.py`.

**Interfaces:**
- Consumes: `Trainer` (Task 5), `flow_for` (Task 6), `JobStore`, `MessageStore`, `build_gateway`.
- Produces:
  - Ученик (свои задания, не `draft`, иначе 404):
    - `PUT /me/tasks/{id}/math/scratch {"text": str ≤ 4000}` — черновик текущей задачи (`math_current.scratch TEXT`, добавить в миграцию Task 4); не проверяется; тьютор видит его в `math_turn` («Черновик ученика: …»);
    - `GET /me/tasks/{id}/math` → `{"problem": {"id","text","kind","choices","figure"}, "scratch": str, "topics": [{"key","title","streak","mastered"}], "need": int, "explanation": [{"key","title","text"}], "final": bool}` — без `answer`/`calc`;
    - `POST /me/tasks/{id}/math/answer {"answer": str ≤ 200}` → `{"status","hint","streak","mastered_now","task_done","problem"}` (`problem` — следующая при `right`); при учтённом `wrong` запускает ход тьютора (как `send` в `apps/api/tasks.py`: `_lock` + `run`);
    - `POST /me/tasks/{id}/math/next` → `{"problem": …}`;
    - `GET /me/math/progress` → `{"lessons": [{"n","title","topics":[…]}]}`.
  - Преподаватель: `GET /group/math/heatmap` → `{"topics":[{"key","title","lesson"}], "students":[{"id","name","cells":{topic: {"attempts","right","recent","streak","mastered"}}}]}`; `GET /group/students/{id}/math/answers?limit=100` → лента ответов (с правильным ответом — преподавателю можно).
  - `packages/trainer/maths/tutor.py`: `math_turn(deps, task_id, student_id, job_id) -> None` — запрос модели с: задача, ответ ученика, правильный ответ с пометкой «НЕ НАЗЫВАТЬ ученику», объяснение темы, серия и ошибки по теме, переписка; статус задания после хода — `waiting_student` (не `done`: закрывает только тренажёр). Ход тьютора для задания `math` (из чата `send` тоже) — `math_turn` вместо `tutor_turn` (развилка там, где выбирается ход: по группе ученика).
  - Песочница для ученика группы `math`: WebSocket терминала закрывается кодом 4403 до создания контейнера; `POST /me/sandbox/reset` → 409; `_ensure_on_login` не создаёт контейнер; `/s/<login>/` → 404; `GET /review/{student}/console` и `/terminal` → пусто (`[]`/`{"data":""}`).

- [ ] **Step 1: тесты**: `test_student_sees_problem_without_answer` (в JSON нет `"answer"`, `"calc"`, нет значения ответа); `test_right_answer_moves_on`; `test_wrong_answer_starts_tutor_turn` (fake LLM — ответ тьютора появляется в `messages`, в промпте есть правильный ответ и пометка «НЕ НАЗЫВАТЬ»); `test_tutor_turn_never_marks_done`; `test_other_students_task_404`; `test_draft_task_404`; `test_answer_too_long_422`; `test_heatmap_for_teacher_only` (ученик → 403); `test_math_student_terminal_refused_and_no_container` (fake backend: контейнеров 0); `test_math_student_reset_409`; `test_math_student_view_survives_teacher_switching_group`; `test_it_student_terminal_still_works`.
- [ ] **Step 2:** → FAIL. **Step 3:** реализовать. **Step 4:** `python -m uv run pytest -q` (весь набор) → PASS.
- [ ] **Step 5:** commit `feat(maths): trainer API, Mathematician turns on mistakes, no sandbox for math students`.

### Task 8: Панель

**Files:**
- Create: `admin/lib/maths.ts` (+ `admin/lib/maths.test.ts`), `admin/components/MathTrainer.tsx`, `admin/components/Heatmap.tsx`, `admin/components/Figure.tsx` (SVG по `Figure`: точки с именами, отрезки, подписи у середины отрезка, дуга угла с подписью, квадратик прямого угла; масштаб под рамку; `admin/lib/figure.ts` — `fitBox(points)`, `arcPath(at,a,b,r)`, `splitFigureMarkers(text) -> (string | {figure:string})[]` с тестами), черновик под задачей (textarea, сохранение с задержкой)
- Modify: `admin/components/CreateGroup.tsx` (поле «Тематика»: «Программирование и Linux» / «Математика»), `admin/app/(app)/room/tasks/[id]/page.tsx` (для `math` — `MathTrainer` вместо `Terminal`, без «Пересоздать мой сервер»), `admin/app/(app)/room/page.tsx` (для `math` — «Мои темы» с картой вместо строки про сайт; подсказка доски — «в «Готово» задание попадёт само»), `admin/app/(app)/lessons/page.tsx` (кнопка «Загрузить программу курса» для `math`; пометка «проверить преподавателю»), `admin/app/(app)/group/page.tsx` (карта группы для `math`), `admin/app/(app)/group/[id]/page.tsx` (для `math`: без «Консоли» и «Сайта», вкладка «Ответы»), `admin/lib/rooms.ts` / `admin/lib/group.ts` (типы `subject`).

**Interfaces:**
- Consumes: API Task 4, 6, 7. Тематику ученика панель берёт из `/office` — добавить в ответ `office` поле `"subject"` (`packages/trainer/office.py`) и тест в `tests/test_office.py`.
- Produces (`admin/lib/maths.ts`): `heatColor(cell?: {attempts:number; recent:boolean[]; mastered:boolean}): string` (нет попыток — серый `bg-zinc-200`; освоена — `bg-emerald-500`; иначе по доле верных в `recent`: < 0.5 `bg-red-400`, < 0.8 `bg-amber-300`, иначе `bg-lime-300`); `needText(streak:number, need:number): string` («осталось 3 подряд» / «освоено»); `verdictText(status): string`.

- [ ] **Step 1: тесты vitest** для `heatColor` (4 цвета), `needText` (склонение не нужно: «осталось N подряд»), `verdictText` (`right` → «Верно!», `wrong` → «Неверно — разберём с Математиком», `form`/`unclear` — `hint` с сервера).
- [ ] **Step 2:** `cd G:/Users/Skolpakov/IdeaProjects/edu_trainer_llmbot/admin && npm test` → FAIL.
- [ ] **Step 3:** реализовать; `MathTrainer`: полоска тем урока (цвет + «осталось N подряд»), раскрывающееся «Объяснение» (открыто при первом входе; моноширинные блоки ```text сохраняют вид), задача, поле ответа и «Ответить» (Enter), для `choice` — кнопки вариантов, после `wrong` — «Следующая задача»; справа `TaskChat`.
- [ ] **Step 4:** `npm run typecheck && npm test && npm run build` → без ошибок.
- [ ] **Step 5:** commit `feat(maths): panel — subject at group creation, trainer screen, heat maps, course loading`.

### Task 9: Документация и выкладка

**Files:** Modify: `CLAUDE.md` (строка конвенции «Тематика math»: курс-файл и `build.py`, проверка ответа программой, без песочницы, 10 подряд), `docs/deploy.md` при необходимости.

- [ ] **Step 1:** `python -m uv run pytest -q` на сервере в worktree (как в прошлых задачах) и `npm run typecheck && npm test && npm run build` локально → всё зелёное.
- [ ] **Step 2:** commit, `git push -q origin feat/queue1 && git push -q origin feat/queue1:main`; дождаться автовыкладки (`/srv/trainer/deployed` = коммит), проверить: миграция `0008`, `GET /api/health`, место на диске ≥ 2 ГБ до сборки (при нехватке — `docker builder prune -af`).
- [ ] **Step 3:** на живой панели **не** создавать групп и уроков за преподавателя — сообщить, что нажать: в математической группе «Уроки → Загрузить программу курса», затем «Подготовить задания» и одобрить.
