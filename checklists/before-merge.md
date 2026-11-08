# Чек-лист: перед merge

- [ ] Candidate SHA совпадает с одобренным SHA.
- [ ] CI и обязательные гейты относятся к этому SHA.
- [ ] Все acceptance criteria имеют evidence.
- [ ] Diff не вышел за `allowed_write_paths` и не тронул
      `forbidden_paths`.
- [ ] Нет неразрешённых blocking-находок.
- [ ] Для T3: обычный и adversarial вердикты, чтение владельца.
- [ ] Secret scan пройден.
- [ ] Миграции и откат проверены, если применимо.
- [ ] Временные артефакты не закоммичены.
- [ ] Merge-команда подготовлена **после** чтения вердикта.
- [ ] Merge выполняет единственный владелец.
- [ ] Известен путь отката.
- [ ] Если нужен server run — evidence владельца записан в журнал.

После merge:

- [ ] Задача закрыта по фактам git, а не по словам агента.
- [ ] Lease снят, worktree/ветка зачищены по policy.
- [ ] Merge SHA и delivery evidence записаны.
- [ ] Наблюдения вынесены отдельно, транскрипт не копируется в память.

См. [`06-verification.md`](../skills/06-verification.md),
[`10-parallelism-git.md`](../skills/10-parallelism-git.md).
