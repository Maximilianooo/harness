# Owner acceptance: <T-ID> — <outcome>

ROLE: owner
WORKER: none
BASE: <full sha или ref>
CANDIDATE: sha:<...> | fingerprint block
GATE_TASK: <id>
VERIFY_TASK: <id>

## Текст PR (публикуется как есть)

**Title:** <повелительное предложение о конечном изменении>

```markdown
## Summary
<одно-два предложения: что меняется и зачем>

## Problem
<воспроизведение или наблюдаемая проблема>

## Changes
- <файл или модуль>: <что изменено>

## Verification
- `<команда>` → <результат>

## Still rejected
<только при известных ограничениях; иначе раздел опускается>
```

## Привязка терминала

```sh
cd <worktree кандидата>
orca orchestration run-use --id <run_id>
orca orchestration dispatch-show --task <task_id>
```

## Evidence

- Gate: `.harness-orca/reports/<T-ID>-gate-<n>.md` — `GATE_RESULT: <...>`.
- Adversarial (T3): `.harness-orca/reports/<T-ID>-adversarial-<n>.md` —
  `VERDICT: <...>`.
- Verify: `.harness-orca/reports/<T-ID>-verify-<n>.md` — `VERDICT: <...>`.
- Diff: `git diff <BASE>..<CANDIDATE>`; изменённые файлы: <...>.

## Ограничения

Перечисли `LIMITATIONS` из gate/verifier и то, что останется непроверенным
после merge. Приёмка означает, что владелец принимает и эти ограничения.

- <например: Linux-only тесты не запускались; CI недоступен по billing>

## Публикуемый SHA

`<full sha>` — вершина head-ветки. Любой новый коммит аннулирует решение.

## Решение — одной из трёх команд

```sh
# accept: принять, опубликовать и смержить показанные SHA и текст PR
orca orchestration gate-resolve --id <gate_id> --resolution "accept: <причина>"

# rework: вернуть в repair с находками
orca orchestration gate-resolve --id <gate_id> --resolution "rework: <находки>"

# park: остановить без удаления worktree и отчётов
orca orchestration gate-resolve --id <gate_id> --resolution "park: <причина>"
```

## Правила

- Worker для этого Task'а не запускается.
- Решение принимает владелец одной командой из блока выше.
- `ACCEPTED` без owner receipt невозможно.
- После `accept` координатор пишет маркер публикации на принятый SHA, выполняет
  push, создаёт PR с показанным текстом и мержит; затем `status: done` и
  `worker-release` для терминалов ролей.
- Если remote head принятого ref отличается от `CANDIDATE` или текст PR изменился,
  приёмка недействительна: нужен новый gate на новом SHA и новом тексте.
- После `rework` координатор создаёт repair Task и новый gate.
- После `park` Task получает `failed`, `status: blocked`; worktree и отчёты
  сохраняются.
