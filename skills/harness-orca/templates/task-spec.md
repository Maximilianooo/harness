# <Imperative sentence naming the final change.>

ROLE: implementation-worker | test-worker
TASK_ID: <T-ID>
TYPE: <conventional type>
BRANCH: <type>/<slug>
RISK: T1 | T2 | T3
BASE: <branch или full sha>
CANDIDATE POLICY: sha | fingerprint
WORKTREE: <T-ID>-<slug>
REPORT: .harness-orca/reports/<T-ID>-implement.md
COMMIT: none
REWORK: <0>/<limit>

## Outcome

<Что должно измениться для пользователя или потребителя. Один наблюдаемый
результат. Без «улучшить» и «отрефакторить».>

## Read first

1. `SPEC.md` — разделы <§...>.
2. `AGENTS.md` — целиком.
3. `<path:line>` — <почему это важно>.
4. `<path:line>` — <...>.

История чата источником не является. Если файла или требования нет —
`CONTEXT_INSUFFICIENT: <чего не хватает>` и остановись.

## Context

<Минимум фактов, без которых нельзя начать: текущее поведение, контракт,
известные ограничения, baseline.>

## Write boundary

При параллельной работе с Test Worker используй общий публичный контракт Brief.
До сдачи своей работы не читай и не запускай новые или изменённые тесты этой
задачи, не открывай их diff, отчёты и вывод. Собственный прогон использует
разрешённый baseline. Совместную проверку проводит Gate Checker после сдачи
обоих результатов.

Разрешено писать только:

- `<allowed/path/1>`
- `<allowed/path/2>`

Запрещено:

- `tests/**` (для implementation-worker; для test-worker наоборот — только
  `tests/**`)
- `SPEC.md`, `AGENTS.md`, `config/harness/**`
- `.harness-orca/**`, кроме своего отчёта
- `<forbidden/path>`

Не создавай worktree, не меняй ветку, не пушь, не мержи, не удаляй файлы вне
разрешённых путей.

## Requirements

1. <Требование, проверяемое по diff или поведению.>
2. <...>
3. <...>

Если требование противоречит `SPEC.md` или `AGENTS.md` — остановись и задай
вопрос. Не расширяй scope.

## Code discipline

Перед решением пройди лестницу минимального решения
([ponytail](https://github.com/DietrichGebert/ponytail)):

1. Нужно ли это вообще — может, задача уже решается.
2. Есть ли это в этом репозитории: компонент, хелпер, конвенция.
3. Есть ли это в стандартной библиотеке.
4. Есть ли штатная возможность платформы или фреймворка.
5. Есть ли это в уже установленной зависимости.
6. Только после этого — минимум, который работает.

Не сокращается никогда: валидация на границе доверия, обработка ошибок и потерь
данных, безопасность, доступность. Логика с ветвлением, циклом, парсером,
деньгами или security требует теста.

**Тесты писать нельзя.** Ponytail советует оставить один маленький тест на
логику, но в харнессе тесты пишет отдельный Test Worker, не видя реализации:
так тест не наследует ошибочную структуру кода. В этой роли `tests/**`
запрещены. Если новое поведение требует теста — опиши в отчёте, какое
поведение закрепить и почему, и его напишет Test Worker.

В отчёте укажи в `RISKS`, что сознательно не проверено и чем это грозит.

## Acceptance (докажи каждый пункт)

- **AC1**: <наблюдаемое утверждение>. Evidence: <команда/файл/строка>.
- **AC2**: <...>. Evidence: <...>.
- **AC3**: <...>. Evidence: <...>.

«Не доказано» — валидный ответ. Пустое место — нет.

## Verification

Выполни из корня task-worktree:

```text
<команда 1>
<команда 2>
```

Baseline: <что уже падает на base / «baseline зелёный» / «известные падения:
...»>.

Non-zero exit означает <провал Task'а | это и есть deliverable>. Не скрывай
падения и не подменяй команды.

## Constraints

- Не читай `<чужие пути>` (для разделения ролей).
- Не ходи в сеть, не используй секреты и платные API.
- Не трогай чужие незакоммиченные изменения. Если дерево грязное не тобой —
  остановись и спроси.
- Не оставляй временные файлы в tracked-путях.
- Не объявляй работу готовой: терминальный переход делает координатор.

## Commit / candidate

`CANDIDATE` — либо `sha:<full sha>`, либо блок fingerprint:

```text
CANDIDATE: fingerprint
  base_sha: <...>
  head_sha: <...>
  status: <git status --porcelain, пусто или строки>
  diff_hash: <...>
  untracked:
    - <path>: <git hash-object>
```

Для `COMMIT: none`:

```text
git rev-parse HEAD
git status --porcelain
git diff --binary <BASE> | git hash-object --stdin
git ls-files --others --exclude-standard
```

Коммита нет. Приложи SHA-256 точного diff или патча. В отчёт — `base_sha`, `head_sha`, `status`, `diff_hash` и для
каждого untracked-файла `path -> git hash-object <path>`. Считай fingerprint
до записи отчёта, чтобы сам отчёт не попал в манифест.

## Report

Запиши `REPORT` (Task ID возьми из своего preamble):

```md
# Run: <T-ID> — <role>

ROLE:
TASK:
RUN:
BASE:
CANDIDATE: sha:<...> | fingerprint block
FILES:
COMMANDS:
- <команда> -> exit <n>
- ...

ACCEPTANCE:
- AC1: <доказано / не доказано> — <где>
- AC2: ...

RISKS:
- <...>

BLOCKERS:
- <... или "нет">
```

Отчёт — единственный файл, который ты создаёшь вне `allowed_paths`.

## Finish

1. Выполни verification.
2. Запиши отчёт.
3. Отправь `worker_done` через `send`. Возьми Task/Dispatch ID и `--from`
   из своего preamble; если там есть готовая команда — используй её дословно:

   ```text
   ORCA orchestration send --type worker_done --outcome succeeded \
     --report-path <REPORT> --files-modified <csv> \
     --from <handle из preamble>
   ```

   Не придумывай ID и `--from`. Опусти `--to`: по умолчанию уйдёт
   координатору.
4. Если не знаешь `--from` — `ask` у координатора и закончи ход.

Если нужен ответ:

```text
ORCA orchestration ask --question "<точный вопрос>" --options "<a>,<b>"
```

и закончи ход. Orca разбудит с ответом.

## Stop conditions

Остановись и спроси, если:

- нет `SPEC.md`, acceptance или границ;
- требуемое изменение выходит за `allowed_paths`;
- baseline падает не из-за твоего изменения;
- нужен секрет, сеть, платный вызов или внешняя мутация;
- дерево содержит чужие изменения;
- требование противоречит `SPEC.md` / `AGENTS.md`.

