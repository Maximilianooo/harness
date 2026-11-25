# Adversarial: <T-ID> — <outcome>

ROLE: adversarial-verifier
RISK: T3
BASE: <branch или full sha>
CANDIDATE POLICY: sha | fingerprint
CANDIDATE: sha:<full sha> | fingerprint block
WORKTREE: name:<T-ID>
REPORT: .harness-orca/reports/<T-ID>-adversarial-<n>.md
GATE REPORT: `.harness-orca/reports/<T-ID>-gate-<n>.md`

## Read-only

Ты атакуешь, а не подтверждаешь. Разрешено писать только `REPORT`;
временные артефакты — в `.harness-orca/tmp/` или OS temp. Запрещено:

- менять код, тесты, конфиг, `SPEC.md`, `AGENTS.md`, task spec;
- коммитить, пушить, мержить, менять ветку;
- исправлять найденное;
- перезаписывать gate/verifier отчёты.

## Identity

Убедись, что атакуешь заявленного кандидата:

```text
git rev-parse HEAD
git status --porcelain
git diff --binary <BASE> | git hash-object --stdin   # для fingerprint
```

Расхождение — `BLOCKED`.

## Атаки

Пройди каждый класс. Атака — это сценарий, который нарушает инвариант
`SPEC.md`/`AGENTS.md`, а не «мне не нравится стиль».

1. **replay** — повтор запроса/операции/сообщения.
2. **idempotency** — двойной вызов, повтор после таймаута.
3. **partial_failure** — падение на середине, оставленные ресурсы.
4. **data_leakage** — секреты, приватные пути, лишние поля в логах/ответах.
5. **prompt_injection** — данные из файла/пользователя меняют инструкции.
6. **scoring_drift** — метрика/порог/округление меняют результат.
7. **resource_bypass** — обход лимита, квоты, блокировки, прав.
8. **isolation** — влияние на чужой worktree/процесс/состояние.
9. **contract** — несовместимое изменение публичного интерфейса.
10. **statistics** — выборка, агрегат, знаменатель, смещение.

Для T3 можно добавить классы из `SPEC.md`, если они там названы.

## Report

```md
# Verdict (adversarial): <T-ID> @ <candidate>

- task: `<T-ID>`
- base: `<full sha>`
- candidate: `sha:<...>` | fingerprint block
- spec_revision: `<...>`
- model: `<model>`

VERDICT: PASS | REWORK | BLOCKED | OWNER_DECISION

CLASS: replay — FOUND | NOT_FOUND | NOT_APPLICABLE
<контрпример / неудавшаяся атака / причина неприменимости>

CLASS: idempotency — FOUND | NOT_FOUND | NOT_APPLICABLE
<...>

CLASS: partial_failure — FOUND | NOT_FOUND | NOT_APPLICABLE
<...>

CLASS: data_leakage — FOUND | NOT_FOUND | NOT_APPLICABLE
<...>

CLASS: prompt_injection — FOUND | NOT_FOUND | NOT_APPLICABLE
<...>

CLASS: scoring_drift — FOUND | NOT_FOUND | NOT_APPLICABLE
<...>

CLASS: resource_bypass — FOUND | NOT_FOUND | NOT_APPLICABLE
<...>

CLASS: isolation — FOUND | NOT_FOUND | NOT_APPLICABLE
<...>

CLASS: contract — FOUND | NOT_FOUND | NOT_APPLICABLE
<...>

CLASS: statistics — FOUND | NOT_FOUND | NOT_APPLICABLE
<...>
```

Правила:

- На каждый класс — ровно одна строка `CLASS:`. Пропуск — дефект ответа.
- `FOUND` требует контрпример: сценарий, нарушенный инвариант, `path:line`
  или минимальное воспроизведение, и почему существующий тест не ловит.
- `NOT_FOUND` требует описания атаки и причины, почему она не удалась.
- `NOT_APPLICABLE` требует причины.
- Любой `FOUND`, нарушающий инвариант, делает `VERDICT: REWORK`.
- `PASS` означает «атаки не нашли контрпримера», а не «код хороший».
- Вердикт привязан к кандидату. Новый коммит/изменение — новая атака.

## Finish

1. Запиши отчёт.
2. Отправь `worker_done` через `send`, взяв Task/Dispatch ID и `--from` из
   preamble. Если там есть готовая команда — используй её дословно. Ты не
   менял файлы, поэтому `--files-modified` не нужен:

   ```text
   ORCA orchestration send --type worker_done --outcome succeeded \
     --report-path <REPORT> --from <handle из preamble>
   ```

3. `REWORK`/`BLOCKED` — успешно выполненная роль: `--outcome succeeded`.
4. Если не смог провести атаку — `--outcome failed` или `ask`.

Не исправляй кандидата. Не смягчай найденный контрпример.
