# Repair: <T-ID> — <короткое имя дефекта>

ROLE: implementation-worker | test-worker
MODE: repair
RISK: T1 | T2 | T3
BASE: <branch или full sha>
PREVIOUS CANDIDATE: sha:<...> | fingerprint block
CANDIDATE POLICY: sha | fingerprint
WORKTREE: name:<T-ID>
REPORT: .harness-orca/reports/<T-ID>-repair-<n>.md
COMMIT: none
REWORK: <n>/<limit>

## Что сломано

<Одно предложение: наблюдаемый дефект.>

Источники:

- Gate report: `<path>` — `GATE_RESULT: <...>`.
- Verdict: `<path>` — `VERDICT: <...>`.
- Adversarial: `<path>` — `CLASS: <...>`.

## Воспроизведение

```text
<минимальная команда / шаги>
```

Ожидаемо: <...>. Фактически: <...>.

## Находки (обязательны к закрытию)

1. **scenario**: <сценарий>
   **invariant**: <нарушенный инвариант `SPEC.md`/`AGENTS.md`>
   **proof**: <команда, лог или `path:line`>
   **test_that_misses_it**: <почему текущий тест не поймал>
2. <...>

Не закрывай находку «объяснением». Закрытие — diff или тест, который её
ловит.

## Write boundary

Разрешено:

- `<allowed/path/1>`
- `<allowed/path/2>`

Запрещено:

- `SPEC.md`, `AGENTS.md`, `config/harness/**`
- `.harness-orca/**`, кроме отчёта
- `<forbidden/path>`
- любые пути вне разрешённых

## Requirements

1. Устранить причину, а не симптом.
2. Не ломать уже доказанные acceptance из `<T-ID>`.
3. Добавить или изменить тест, который ловит дефект, если это в границах роли.
4. Не менять несвязанный код и форматирование.
5. Если находка противоречит `SPEC.md` — `SPEC_GAP`, остановись.

## Verification

```text
<focused/regression команда>
<команда из gate/verdict>
```

Baseline: <...>. Non-zero exit означает <...>.

## Commit / candidate

Как в `task-spec.md`:

- `COMMIT: none` — без коммита; сообщить `base_sha`, `head_sha`,
  `status`, `diff_hash` и манифест untracked.

Новый кандидат делает прежние gate/verdict недействительными.

## Report

```md
# Run: <T-ID> — repair <n>

ROLE:
TASK:
RUN:
BASE:
PREVIOUS CANDIDATE:
CANDIDATE: sha:<...> | fingerprint block
FILES:
COMMANDS:
- <команда> -> exit <n>

FINDINGS CLOSED:
- <finding 1>: <diff/test, который закрывает>
- ...

ACCEPTANCE:
- <из исходного Task>: <не сломано / доказано>
- ...

RISKS:
- <...>

BLOCKERS:
- <... или "нет">
```

## Finish

1. Воспроизведи дефект до правки, если это безопасно.
2. Исправь, прогони verification, запиши отчёт.
3. Отправь `worker_done` через `send`, взяв Task/Dispatch ID и `--from` из
   preamble. Если там есть готовая команда — используй её дословно:

   ```text
   ORCA orchestration send --type worker_done --outcome succeeded \
     --report-path <REPORT> --files-modified <csv> \
     --from <handle из preamble>
   ```

4. Если нужен ответ — `ask` и закончи ход.

## Stop conditions

- Находка требует изменения `SPEC.md` / `AGENTS.md`.
- Нужен путь вне `allowed_paths`.
- Причина не воспроизводится и evidence противоречив.
- Нужен секрет, сеть, платный вызов или внешняя мутация.
- Лимит rework исчерпан — это решение владельца, не новая попытка.

