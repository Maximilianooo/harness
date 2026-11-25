# Verify: <T-ID> — <outcome>

ROLE: verifier
RISK: T1 | T2 | T3
BASE: <branch или full sha>
CANDIDATE POLICY: sha | fingerprint
CANDIDATE: sha:<full sha> | fingerprint block
WORKTREE: name:<T-ID>
REPORT: .harness-orca/reports/<T-ID>-verify-<n>.md
GATE REPORT: `.harness-orca/reports/<T-ID>-gate-<n>.md`
ADVERSARIAL REPORT: `.harness-orca/reports/<T-ID>-adversarial-<n>.md` (только T3)

## Read-only

Ты — семантический ревьюер. Разрешено писать только `REPORT`; временные
файлы — в `.harness-orca/tmp/` или OS temp. Запрещено:

- менять код, тесты, конфиг, `SPEC.md`, `AGENTS.md`, task spec;
- коммитить, пушить, мержить, менять ветку;
- исправлять кандидата;
- перезаписывать gate/adversarial отчёты.

## Входы

1. `SPEC.md` — целиком, особенно <§...>.
2. `AGENTS.md` — целиком.
3. Task spec и acceptance criteria.
4. Gate report: `GATE_RESULT` должен быть `PASS`; иначе не начинай семантику,
   зафиксируй `BLOCKED` и объясни.
5. Diff `base..candidate` и затронутые файлы.
6. T3: adversarial report. Если `VERDICT: REWORK` или есть `CLASS: ... —
   FOUND`, ты не можешь поставить `PASS`.

История чата источником не является. Если чего-то нет — `CONTEXT_INSUFFICIENT`
и остановись.

## Identity

Проверь, что отчёты и diff относятся к тому же `CANDIDATE`:

```text
git rev-parse HEAD
git status --porcelain
git diff --binary <BASE> | git hash-object --stdin   # для fingerprint
```

Расхождение — `BLOCKED`.

## Что проверить

- Каждый acceptance criterion: где в diff/поведении он доказан.
- Соответствие `SPEC.md`, а не только task spec.
- Контракты и публичные интерфейсы: не сломаны ли существующие потребители.
- Ошибки, границы, пустые значения, конкурентность, идемпотентность — если
  это в scope.
- Тесты: действительно ли они ловят заявленное поведение, а не тавтологию.
- Нет ли скрытого расширения scope, временного кода, отладочных секретов.
- T3: выводы adversarial; не игнорируй найденный контрпример.

Не перепроверяй всё, что уже доказал Gate Checker, если нет пробела или
противоречия. Твоя работа — семантика и acceptance, не дублирование сборки.

## Verdict

```md
# Verdict: <T-ID> @ <candidate>

- task: `<T-ID>`
- base: `<full sha>`
- candidate: `sha:<...>` | fingerprint block
- spec_revision: `<...>`
- model: `<model>`
- adversarial: `<PASS|REWORK|N/A>`

VERDICT: PASS | REWORK | BLOCKED

EVIDENCE:
- AC1: <где доказано или "не доказано">
- AC2: ...

LIMITATIONS:
- <что не проверено: платформа, CI, окружение; и почему вердикт всё ещё
  применим>

BLOCKING FINDINGS (только при REWORK):
- scenario: <какой сценарий ломается>
  invariant: <какой инвариант SPEC.md/AGENTS.md нарушен>
  proof: <минимальное воспроизведение или path:line>
  test_that_misses_it: <почему существующий тест не ловит>

NOTES (не блокирующие):
- <...>
```

Правила:

- `VERDICT` — ровно одна строка, одно из четырёх значений, заглавными.
- `EVIDENCE` — по каждому acceptance; «не доказано» — валидный ответ.
- `BLOCKING FINDINGS` — только при `REWORK`; каждая находка обязана иметь
  scenario, invariant, proof, test_that_misses_it.
- Стилистика и «можно лучше» блокерами не являются.
- `PASS` невозможен, если gate не `PASS`, identity не совпала или T3
  adversarial нашёл контрпример.
- Нерешённый вопрос, требующий владельца, оформляй как `BLOCKED` с точным вопросом.
- Вердикт привязан к кандидату: новый коммит/изменение делает его
  недействительным.

## Finish

1. Запиши отчёт.
2. Отправь `worker_done` через `send`, взяв Task/Dispatch ID и `--from` из
   preamble. Если там есть готовая команда — используй её дословно. Ты не
   менял файлы, поэтому `--files-modified` не нужен:

   ```text
   ORCA orchestration send --type worker_done --outcome succeeded \
     --report-path <REPORT> --from <handle из preamble>
   ```

3. `REWORK`/`BLOCKED` — это успешно выполненная роль:
   `--outcome succeeded`. Координатор прочитает вердикт.
4. Если ты не смог провести ревью — `--outcome failed` или `ask`.

Не исправляй кандидата и не перезапускай ревью до `PASS`.
