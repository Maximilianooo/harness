# Owner acceptance: <T-ID> — <outcome>

ROLE: owner
WORKER: none
BASE: <full sha или ref>
CANDIDATE: sha:<...> | fingerprint block

## Что принять

<Один наблюдаемый outcome.>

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

## Вопрос

Принять кандидата по ref `<ref>`, который будет смержен?

- `accept` — принять; merge делает владелец.
- `rework` — вернуть в repair с находками.
- `park` — остановить без удаления worktree и отчётов.

## Правила

- Worker для этого Task'а не запускается.
- Решение принимает владелец через `gate-resolve`.
- `ACCEPTED` без owner receipt невозможно.
- После `accept` координатор ставит Task `completed` и делает
  `worker-release`; merge остаётся за владельцем.
- Если remote head принятого ref отличается от `CANDIDATE`, приёмка
  недействительна: нужен новый gate на новом SHA.
- После `rework` координатор создаёт repair Task и новый gate.
- После `park` Task получает `failed`, `status: blocked`; worktree и отчёты
  сохраняются.
