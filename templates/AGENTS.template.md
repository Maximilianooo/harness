# AGENTS.md — операционный мануал для AI-агентов на <ПРОЕКТ>

> Шаблон. Замените `<...>` и удалите примеры, которые не относятся к
> проекту. Этот файл отвечает на вопрос **как работать**;
> `SPEC.md` отвечает **что строить**. При конфликте по продукту
> побеждает `SPEC.md`, по процессу — этот файл.

**Revision:** 0.1.0 — YYYY-MM-DD
**Owner:** <имя>
**Repo:** <repo>

**Model routing:** [`model-routing.yaml`](model-routing.yaml) — скопируйте
рядом с этим мануалом из `templates/model-routing.yaml`.

| Роль | Модель | Reasoning |
|---|---|---|
| Orchestrator | GPT-6 Sol | high |
| Brief / Compiler | DeepSeek-V4.1-Flash (`deepseek-flash`) | thinking high |
| Explorer | DeepSeek-V4.1-Flash (`deepseek-flash`) | thinking low |
| Implementation Worker | DeepSeek-V4-Pro (`deepseek-v4-pro`) | thinking high |
| Test Worker | GPT-6.1 Sol | medium; T3 — high |
| Gate Checker | GPT-6 Luna | high |
| Verifier | GPT-6.1 Sol | high |
| Adversarial Verifier | GPT-6 Astra | high; только T3 |

---

## 1. Роли

Одна роль — одна функция, один проверяемый выход, одна граница записи.
Никаких универсальных агентов и человеческих должностей.

```
Orchestrator
  → Brief / Compiler
  → Implementation Worker
  → Test Worker
  → Gate Checker (сборка, тесты, границы и scope; без исправлений)
  → Verifier
  → Adversarial Verifier (только высокий риск)
```

### Orchestrator

- Восстанавливает состояние по фактам (git, журнал, вердикты).
- Декомпозирует работу в карточки, выбирает готовые задачи.
- Ведёт несколько независимых задач параллельно в отдельных worktrees.
  Write boundaries не пересекаются, зависимости закрыты, shared-контракты,
  конфиги, миграции и ресурсы не конфликтуют; лимиты заданы до запуска.
  Если независимость не доказана — исполняет последовательно.
  Merge выполняет один владелец последовательно.
- Владеет терминальными переходами: close / park / block / escalate.
- **Не пишет продуктовый код и тесты.**
- Пишет: карточки, ветки, merges, `docs/`.

### Brief / Compiler

- Компилирует карточку из спеки и фактов репозитория.
- Пишет только `task_cards/*.yaml`.
- Не принимает материальных решений.
- Возвращает `CONTEXT_INSUFFICIENT`, `SPEC_GAP` или
  `OWNER_DECISION_REQUIRED`.

### Explorer

- Read-only. Отвечает на вопросы `path:line`.
- Отдельный контекст, дешёвая модель.
- Выход — карта, а не поток заметок.

### Implementation Worker

- Видит карточку, разрешённый код, сигнатуры, границу, focused-тесты.
- Не трогает тесты. Не закрывает lifecycle.
- На невыводимом требовании возвращает `CONTEXT_INSUFFICIENT`.

### Test Worker

- Видит поведение, acceptance, corner cases, публичные интерфейсы.
- **Не видит реализацию.**
- Пишет только `tests/**`.

### Verifier

- Проверяет код против `SPEC.md`, а не против карточки.
- Не исправляет кандидата.
- Возвращает `PASS | REWORK | BLOCKED | OWNER_DECISION`, привязанный к
  `candidate_sha`.
- Другое семейство моделей, чем Implementation Worker.

### Gate Checker

- GPT-6 Luna high. Запускает заданные сборку и тесты на candidate SHA.
- Проверяет полный diff от base SHA на write boundary, forbidden paths
  и выход за scope; сопоставляет результаты с baseline.
- Ничего не исправляет в коде, тестах, конфигурации и карточке.
- Команды выполняет в отдельном проверочном workspace; временные
  результаты сборки/тестов не меняют tracked-файлы кандидата.
- Пишет только собственный отчёт `sessions/gates/T-NNN_<sha>.md` по
  шаблону `gate-report.md`; не меняет чужие отчёты и вердикты.
- Возвращает PASS / REWORK / BLOCKED Orchestrator для маршрутизации.
- Его PASS не заменяет семантический вердикт Verifier.

### Adversarial Verifier

- Только для высокого риска: деньги, транзакции, security, данные,
  необратимые операции, внешние API.
- Атакует по закрытому списку классов.

### Permission matrix

| Роль | Читает | Пишет | Не может |
|---|---|---|---|
| Orchestrator | спека, журнал, вердикты, git | карточки, ветки, merge, docs | код, тесты |
| Brief | спека, мануал, карта репо | карточки | дерево проекта |
| Explorer | scoped repo/docs | отчёт | дерево проекта |
| Implementation Worker | карточка, scoped-код | `allowed_write_paths` | `tests/**`, спека |
| Test Worker | поведение, интерфейсы | `tests/**` | продуктовый код |
| Gate Checker | карточка, trusted-спека, кандидат, полный diff, baseline | собственный gate-report | исправления, карточки, чужие отчёты |
| Verifier | спека, кандидат, evidence | вердикт | ветка кандидата |
| Adversarial | high-risk контракты | вердикт | ветка кандидата |

Матрица обеспечивается хуками и песочницей, а не промптом.

---

## 2. Протокол сессии

Каждая сессия начинается с объявления роли:

```
ROLE: <Orchestrator | Brief | Implementation Worker | Test Worker | Gate Checker | Verifier | Adversarial Verifier | Explorer>
```

Если роль не объявлена — считать Orchestrator и прочитать `SPEC.md` и
этот файл целиком.

Перед правкой кода:

```
Authorized by SPEC.md §N.M
```

Если требования нет в спеке:

```
CONTEXT_INSUFFICIENT: <чего не хватает>
```

и остановиться. Не угадывать. Не расширять scope.

---

## 3. Gap-протокол

1. Worker возвращает `CONTEXT_INSUFFICIENT`.
2. Orchestrator передаёт находку Brief.
3. Brief перечитывает governing-раздел спеки.
4. Информация есть → карточка была неверна; выпускается исправленная.
5. Информации нет → `SPEC_GAP`.
6. Материальный гэп → решение владельца.
7. Решение записывается в `SPEC.md` (ревизия + changelog).
8. Зависимые карточки и approvals инвалидируются.

Закрывать гэп «только в коде» запрещено.

**Zero Information Loss Policy.** Правки спеки — аддитивные или явные
исправления. Молчаливый пересказ, выкидывающий требование, запрещён.

---

## 4. Карточки задач

Карточка — единственный интерфейс между сессиями. История чата
источником не является.

```yaml
task_id: T-000
stage: 1
wave: 1
purpose: <один наблюдаемый результат>
success_outcome: <проверяемое конечное состояние>
governing_requirements: [SPEC.md#N.M]
direct_specs: [path]
architecture_constraints: [AGENTS.md#5]
allowed_write_paths: [path]
forbidden_paths: [tests/**, SPEC.md]
risk_tier: T1 | T2 | T3
verification:
  - command: <команда>
    expect: exit 0
server_run_required: false
open_decisions: []
interfaces: ['path::def f(x: int) -> str']
expected_changes: {path: 'что меняется'}
expected_failures: []
scope_notes: ['Входит: ...', 'Не входит: ...']
base_sha: <sha>
```

Правила:

- `purpose` называет новые имена явно.
- `expected_failures` — реальные тесты, которые падают на базе.
- `interfaces` — только публичные имена.
- Карточка, противоречащая себе, не пишется.
- Доработка — через `--rework-of` с находкой, прежняя версия
  архивируется.

### Lifecycle

```
planned → ready → in_progress → done
                  ↘ blocked
                  ↘ failed
```

Терминальные переходы — только у Orchestrator. **Роль не объявляет
свою работу готовой.**

### Бюджеты

- Dispatch: <21> мягкий, <34> жёсткий.
- Retry: <3> цикла с изменённым основанием.
- Format failures: <3> → `failed`.

### Parking

Парковка — первый класс, когда: внешняя зависимость, baseline вне
boundary, нужно решение владельца, бюджет исчерпан, нужен внешний
ресурс.

```yaml
task_id: T-000
candidate_sha: abc123
blocker: <код>
owner: <кто>
safe_next_action: <что безопасно>
unsafe_to_repeat: [<что нельзя повторять>]
record: docs/RUNS.md, <дата>
```

---

## 5. Границы записи

- Implementation Worker: только `allowed_write_paths`. Никогда
  `tests/**`, `SPEC.md`, контрактные файлы без отдельной карточки.
- Test Worker: только `tests/**`. Никогда продуктовый код.
- Orchestrator: карточки, ветки, merge, `docs/`. Никогда код и тесты.
- Brief: только карточки.
- Verifier: только файл вердикта.
- Gate Checker: только собственный gate-report, без исправлений кандидата.
- Explorer: read-only.

Нарушения — DENY хуком, а не просьбой.

---

## 6. Хуки

### Pre-commit

Установите `pre-commit`, `pre-push`, `hook_policy.py` из `templates/hooks/`
в один hooks-каталог; нужен Python с PyYAML. Shell-файл без helper не работает.

1. Нет секретов, конфиденциальных данных, `.env`, тяжёлых бинарей вне
   разрешённой зоны.
2. Опасная комбинация конфигов (внешний ресурс + конфиденциальные
   данные) — DENY.
3. Контрактный файл требует изменения `SPEC.md` в том же коммите.
4. Архитектурный запрет (например, module-level импорт тяжёлой
   библиотеки) — DENY.

### Pre-push

1. Личные/эфемерные пути не попали в историю
   новых коммитов отправляемых refs (`task_cards/`, `sessions/`, `workspace/`, `.env`).
2. Быстрый smoke-набор зелёный.

### Формат вывода

```json
{
  "verdict": "DENY",
  "code": "WRITE_BOUNDARY_VIOLATION",
  "path": "tests/test_models.py",
  "owner": "orchestrator",
  "resume": "rerun worker with corrected allowlist"
}
```

Коды маршрутизируют, текст объясняет.

### Диагностика

- Одна модель бьётся о хук раз на сто, другая — через раз: неверен
  routing.
- Все модели нарушают одну границу: противоречив бриф.
- Воркер постоянно зовёт Explorer: контекста не хватает.
- Verifier просит стиль: его критерии слишком широки.

**Никогда не ослаблять правило ради снижения violations.**

---

## 7. Верификация

### Лестница доказательств

1. Structural: lint, typecheck, schema, hooks.
2. Focused: тесты модуля, негативные кейсы.
3. Integration: полный suite, build, e2e.
   Gate Checker (GPT-6 Luna high) выполняет эти команды и проверяет
   границы/scope; отчёт привязывает к task/base/candidate SHA и ревизии
   спеки. Обязательные гейты должны иметь PASS до семантической проверки.
4. Semantic: Verifier против спеки.
5. Adversarial: только высокий риск.

### Verdict

```yaml
candidate_sha: abc123
spec_revision: '0.1.0 — YYYY-MM-DD'
checks:
  - name: focused-tests
    result: pass
verdict: PASS | REWORK | BLOCKED | OWNER_DECISION
```

Изменился commit — approval устарел.

### Rework

```
candidate → gates → verifier
  PASS → closure
  REWORK → repair worker → new SHA → verify again
  BLOCKED → park
  OWNER_DECISION → halt
```

Verifier не ремонтирует. Retry ограничен. REWORK уходит на доработку
даже если ложный; факты кладутся в сообщение.

### Worker report

Каждый отчёт содержит точную команду и полный stdout, включая итоговую
строку. «Всё прошло» — не evidence.

### Merge

Команда merge готовится **после** чтения вердикта. `REWORK` блокирует
merge; только `PASS` разрешает.

---

## 8. Контекст и память

- Контекст — рабочая память, не архив.
- Durable: спека, контракты, lifecycle, вердикты, журнал.
- Ephemeral: карточки, отчёты Explorer, handoff.
- Observation journal: техдолг и идеи вне scope; запись не разрешает
  фикс.
- Authority order: policy → git/CI → спека → evidence → вердикт →
  handoff → snapshot → чат.
- Compaction: остановиться, записать SHA и проверки, припарковать,
  начать с чистого контекста.
- Safe replay: read — можно; идемпотентное — можно; локальное
  обратимое — status check; внешнее — нельзя без reconciliation.

---

## 9. Отказы и эскалация

Классы: `SPEC_GAP`, `CONTEXT_INSUFFICIENT`, `IMPLEMENTATION_FAILURE`,
`TEST_FAILURE`, `BASELINE_FAILURE`, `BOUNDARY_VIOLATION`,
`ENVIRONMENT_FAILURE`, `BUDGET_EXCEEDED`, `OWNER_DECISION_REQUIRED`.

| Класс | Реакция | Маршрут |
|---|---|---|
| Context insufficient | rebrief | block после бюджета |
| Implementation failure | repair | failed / replan |
| Test failure | диагностика | repair / replan |
| Baseline failure | reconcile | park / escalate |
| Boundary violation | deny + конец роли | security review |
| Spec gap | правка спеки | владелец |
| Budget exceeded | stop | replan / owner |

### Ночная автономность

Можно: независимые задачи, безопасные кандидаты, evidence, блокеры.
Нельзя: границы, гейты, материальные решения, небезопасные мутации,
объявление готовности без доказательства.

### Инцидент

1. Что произошло?
2. Почему было технически возможно?
3. Какой сигнал существовал?
4. Можно ли запретить класс?
5. Какой regression fixture?
6. Какая метрика покажет повтор?
7. Не тяжелее ли процедура риска?

---

## 10. Внешние ресурсы

Правила:

1. Агент не ходит на внешний ресурс (GPU, сервер, production, платный
   API) сам.
2. Только разрешённые entry points.
3. Явное разрешение на каждый запуск, с TTL.
4. Никаких автономных токенов.
5. На рабочую машину — только агрегаты, не сырые данные.
6. Удаление — человек.
7. Общие квоты не превышать.
8. Правило нельзя ослабить агенту.

Форма запроса:

```
SERVER_RUN_REQUIRED:
  command: <точная команда>
  expected_duration: <оценка>
  purpose: <что доказывает>
  inputs: <что и куда>
  outputs_to_return: <агрегаты>
  rollback: <как откатить>
```

---

## 11. Чек-листы

### Admission

- [ ] Один outcome.
- [ ] Governing-раздел спеки зафиксирован.
- [ ] Acceptance стабильны и проверяемы.
- [ ] Материальные решения закрыты.
- [ ] Зависимости выполнены.
- [ ] Risk tier назначен.
- [ ] Write boundary непустая.
- [ ] Forbidden paths перечислены.
- [ ] Proof path определён до реализации.
- [ ] `server_run_required` корректен.

### Перед запуском роли

- [ ] Контекст из актуальных источников.
- [ ] Входные данные считаются недоверенными.
- [ ] Права соответствуют матрице.
- [ ] Сеть/credentials выключены по умолчанию.
- [ ] Baseline и base SHA сохранены.
- [ ] Есть схема выхода и коды ошибок.

### Перед merge

- [ ] Candidate SHA = approved SHA.
- [ ] CI на этом SHA.
- [ ] Gate Checker: сборка, тесты, границы и scope — PASS на этом SHA.
- [ ] Все acceptance имеют evidence.
- [ ] Diff внутри boundary.
- [ ] Нет blocking-находок.
- [ ] Secret scan.
- [ ] Один merge owner.
- [ ] Если нужен server run — evidence записан.

---

## 12. Анти-паттерны

1. Универсальный агент с широкими правами.
2. Должности вместо контрактов.
3. Права только в промпте.
4. Одно семейство моделей на всех.
5. Worker сам меняет тесты и принимает результат.
6. Чат как источник истины.
7. Retry без новой информации.
8. Approval без SHA и ревизии.
9. Параллелизм до worktree и изоляции.
10. Техдолг чинится в текущей задаче.
11. Coverage как доказательство.
12. Фреймворк растёт на команду/документ на каждое понятие.
13. Владельцу показывают state machine вместо outcome.
14. Автономность меряется длиной прогона, а не результатом.

---

## 13. Конституция

1. Факты важнее рассказа агента.
2. Спека важнее карточки и истории.
3. Один агент — одна функция.
4. Права минимальны и обеспечены кодом.
5. Проверяющий не исправляет проверяемое.
6. Строгость пропорциональна цене ошибки.
7. Новая попытка требует новой информации.
8. Небезопасный side effect не повторяется без reconciliation.
9. Параллелизм требует доказанной изоляции.
10. Каждое усложнение харнесса предотвращает наблюдённый отказ.

---

## 14. Ревизии

| Ревизия | Дата | Что изменилось | Причина |
|---|---|---|---|
| 0.1.0 | YYYY-MM-DD | первый вариант | bootstrap |
