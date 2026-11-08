# Чек-лист: после инцидента

Не «извиниться и попросить больше так не делать». Инцидент должен
изменить систему.

## Разбор

- [ ] Что именно произошло (действие, время, участник)?
- [ ] Какой инвариант нарушен?
- [ ] Ошибка случайная или систематическая?
- [ ] Какие роли разделяли слепую зону?
- [ ] Почему sandbox / hook / gate не остановил действие?
- [ ] Каков реальный blast radius?
- [ ] Факты сохранены (SHA, логи, evidence)?

## Классификация

- [ ] `BOUNDARY_VIOLATION`?
- [ ] `SPEC_GAP`?
- [ ] `CONTEXT_INSUFFICIENT`?
- [ ] `IMPLEMENTATION_FAILURE` / `TEST_FAILURE`?
- [ ] `BASELINE_FAILURE`?
- [ ] `ENVIRONMENT_FAILURE`?
- [ ] `OWNER_DECISION_REQUIRED`?

## Исправление системы

- [ ] Можно ли запретить **весь класс** действий?
- [ ] Какой детерминированный сигнал существовал?
- [ ] Какой хук / permission / схема / fixture предотвратит повтор?
- [ ] Какая метрика покажет повторение?
- [ ] Нужен ли regression fixture?
- [ ] Не стала ли процедура тяжелее риска?
- [ ] Обновлён `AGENTS.md` / `SPEC.md`, bump ревизии?
- [ ] Зависимые approvals инвалидированы?
- [ ] Запись в `docs/RUNS.md` с уроком?
- [ ] Наблюдение вне scope — в journal, не в текущую задачу?

См. [`09-failures-escalation.md`](../skills/09-failures-escalation.md),
[`05-boundaries-hooks.md`](../skills/05-boundaries-hooks.md),
[`13-observability-evolution.md`](../skills/13-observability-evolution.md).
