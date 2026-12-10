# Test task: <T-ID> — <outcome>

ROLE: test-worker
RISK: T1 | T2 | T3
TEST MODE: isolated
BASE: <branch или full sha>
CANDIDATE POLICY: sha | fingerprint
WORKTREE: name:<T-ID>-tests
REPORT: .harness-orca/reports/<T-ID>-tests.md
COMMIT: none

## Outcome

<Какое поведение должны доказать тесты. Один наблюдаемый результат.>

## Test mode

Работай параллельно с Implementation Worker в отдельном изолированном контексте
от `BASE`. Пиши тесты по `SPEC.md` и публичному контракту Brief. Существующие
тесты меняй от `BASE`. До сдачи не получай исходники, diff, отчёт или трассировки
реализации и не передавай свои тесты Implementation Worker. Первый совместный
прогон выполняет Gate Checker после сдачи обоих результатов.

## Read first

1. `SPEC.md` — разделы <§...>.
2. `AGENTS.md` — целиком.
3. Публичные контракты: `<contracts/path>`.
4. Существующие тесты: `<tests/path>` — стиль, фикстуры, запуск.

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
4. Тесты не импортируют продуктовый код, если он ещё не
   существует в базе; используй контракт/фикстуры, чтобы тест был осмысленным.
5. Не меняй существующие тесты без причины; новые — минимальны и читаемы.
6. Если тест требует нового публичного имени — это `SPEC_GAP`, остановись.

## Acceptance

- **AC1**: <какое поведение доказано>. Test: `<test name>`.
- **AC2**: <...>.
- **AC3**: <...>.

## Verification

```text
<точная команда запуска тестов на BASE>
```

Тест нового поведения может падать на BASE. Зафиксируй команду, exit-код и
почему результат ожидаем по контракту.
На BASE с точным тестовым вкладом отдельно запусти контроль сохраняемого
поведения на тех же финальных фикстурах, если раннее ожидаемое падение
скрывает его проверки. Для абсолютных ожиданий приложи расчёт по контракту.
Контроль должен проходить до заморозки вклада.

## Report

```md
# Run: <T-ID> — tests

ROLE: test-worker
TASK: <from preamble>
RUN: <from preamble>
MODE: isolated
BASE: <full sha>
CANDIDATE: sha:<...> | fingerprint block
FILES:
COMMANDS:
- <command> -> exit <n>
ACCEPTANCE:
- AC1: <test name / where proven>
- ...
BASE BEHAVIOR:
- Binding: <BASE SHA, SHA-256 контракта, fingerprint тестового вклада>
- Red: <команда, exit, лог, точные test ID и assertion по каждому критерию>
- Control: <отдельная команда, exit 0, лог, test ID, общая фикстура и расчёт ожиданий>
- Applicability: <если контроль не требуется, какие проверки исключают скрытое ожидание>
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
- Публичного контракта недостаточно для теста — верни `CONTEXT_INSUFFICIENT`.
