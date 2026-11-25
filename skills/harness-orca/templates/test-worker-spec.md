# Test task: <T-ID> — <outcome>

ROLE: test-worker
RISK: T1 | T2 | T3
TEST MODE: colocated | isolated
BASE: <branch или full sha>
CANDIDATE POLICY: sha | fingerprint
WORKTREE: name:<T-ID> | name:<T-ID>-tests
REPORT: .harness-orca/reports/<T-ID>-tests.md
COMMIT: none

## Outcome

<Какое поведение должны доказать тесты. Один наблюдаемый результат.>

## Test mode

- **colocated** — test-worker работает в том же worktree после
  implementation-worker. Тесты должны проходить на текущем кандидате. Не
  читай внутреннюю реализацию, чтобы подогнать assertions; публичные импорты
  и контракты разрешены.
- **isolated** — test-worker работает в отдельном worktree от `BASE`,
  параллельно или до implementation. Тесты пишутся против `SPEC.md` и
  контрактов, а не против реализации; на базе они могут падать — это
  ожидаемо. Владелец мержит тестовую ветку в task worktree до gate.

Если тесты задачи меняют файлы, которые уже существуют в candidate-ветке,
`isolated` даёт add/add при merge. Не копируй candidate-версию теста и не
переноси куски из неё: пиши изменения от `BASE` или сообщи
`CONTEXT_INSUFFICIENT`, если без этого тест не имеет смысла. Если outcome
нельзя проверить без существующего candidate-теста, это повод выбрать
`colocated`, а не обходить изоляцию.

Если режим не задан, используй `colocated` для T1/T2 и `isolated` для T3.

## Read first

1. `SPEC.md` — разделы <§...>.
2. `AGENTS.md` — целиком.
3. Публичные контракты: `<contracts/path>`.
4. Существующие тесты: `<tests/path>` — стиль, фикстуры, запуск.
5. Для isolated: implementation не читать вообще. Для colocated: не читать
   внутренности, только публичный интерфейс, необходимый для импорта.

История чата источником не является. Если требования нет —
`CONTEXT_INSUFFICIENT: <чего не хватает>` и остановись.

## Write boundary

Разрешено:

- `tests/**` (или конкретный test-файл `<tests/path>`)
- `.harness-orca/reports/<T-ID>-tests.md`

Запрещено:

- `src/**`, `service/**`, продуктовый код
- `SPEC.md`, `AGENTS.md`, `config/harness/**`
- `.harness-orca/**`, кроме отчёта
- любые пути вне `tests/**`

Не коммить, если `COMMIT: none`. Не пушь, не мержи, не меняй ветку.

## Requirements

1. Каждый acceptance criterion получает тест, который падает при нарушении
   поведения, а не тавтологию.
2. Негативные и граничные случаи: пустое значение, ошибка, повтор,
   неверный ввод — если это в scope.
3. Тест не дублирует реализацию и не проверяет приватные детали.
4. Для isolated: тесты не импортируют продуктовый код, если он ещё не
   существует в базе; используй контракт/фикстуры, чтобы тест был осмысленным.
5. Не меняй существующие тесты без причины; новые — минимальны и читаемы.
6. Если тест требует нового публичного имени — это `SPEC_GAP`, остановись.

## Acceptance

- **AC1**: <какое поведение доказано>. Test: `<test name>`.
- **AC2**: <...>.
- **AC3**: <...>.

## Verification

Для colocated:

```text
<точная команда запуска тестов на текущем кандидате>
```

Для isolated:

```text
<точная команда запуска тестов на BASE>
```

Ожидаемо для isolated: тесты падают на базе, потому что поведения ещё нет.
Зафиксируй команду, exit-код и краткий вывод. Для colocated: тесты должны
проходить; иначе это `TEST_FAILURE`/`IMPLEMENTATION_FAILURE`, не подгоняй.

## Report

```md
# Run: <T-ID> — tests

ROLE: test-worker
TASK: <from preamble>
RUN: <from preamble>
MODE: colocated | isolated
BASE: <full sha>
CANDIDATE: sha:<...> | fingerprint block
FILES:
COMMANDS:
- <command> -> exit <n>
ACCEPTANCE:
- AC1: <test name / where proven>
- ...
BASE BEHAVIOR:
- <для isolated: какие тесты падают на base и почему это ожидаемо>
LIMITATIONS:
- <платформа, проверка или среда, которые не покрыты>
RISKS:
- ...
BLOCKERS:
- none
```

## Finish

1. Запиши тесты и отчёт.
2. Отправь `worker_done` через `send`, взяв Task/Dispatch ID и `--from` из
   preamble. Если там есть готовая команда — используй её дословно:

   ```text
   ORCA orchestration send --type worker_done --outcome succeeded \
     --report-path .harness-orca/reports/<T-ID>-tests.md \
     --files-modified <tests files> --from <handle from preamble>
   ```

3. Если нужен ответ — `ask` и закончи ход.

## Stop conditions

- Требование не доказано в `SPEC.md`.
- Нужно изменить продуктовый код или чужие тесты.
- Нужен публичный интерфейс, которого нет в контракте.
- Для isolated: тесты невозможно написать без чтения реализации — это
  `CONTEXT_INSUFFICIENT`, не подглядывай.
