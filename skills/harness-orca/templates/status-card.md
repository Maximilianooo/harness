# Статус-карточка владельца

> Один экран. Владелец управляет продуктом, а не зоопарком агентов.
> Для каждой запущенной роли указывай Task ID и Session ID или Dispatch ID из Orca.

```text
Outcome:   <что меняется для пользователя, одной фразой>
State:     <planned|running|gate|verify|owner|blocked|done>
Progress:  <n/m acceptance proven>
Candidate: <sha8 | diff:...>
Roles:     <роль — Task ID и Session/Dispatch ID из квитанции запуска>
Rework:    0/3
Evidence:  <последний отчёт/команда и где он лежит>
Needs you: <no | один точный вопрос с вариантами>
Next:      <следующий безопасный шаг>
Resume:    <automatic and safe | нужен человек>
Handoff:   <ответственный адресат и ID квитанции | конкретный блокер>
```

## Правила

- `Outcome` — язык пользователя, не внутренние имена.
- `State` — одно из фиксированных значений; не «почти готово».
- `Progress` — сколько acceptance доказано, а не сколько ролей запущено.
- `Candidate` — SHA или fingerprint; без него evidence не привязано.
- `Evidence` — факт: команда, exit-код, отчёт. Не «всё идёт хорошо».
- `Needs you` — один вопрос с вариантами и рекомендацией, а не список проблем.
- `Resume` — можно ли продолжать без человека.
- При готовом переходе после staging, допуска или REWORK заполни `Handoff`
  после проверки квитанции Orca. Для активной роли достаточно её квитанции
  запуска. При блокере укажи ответственного и что требуется для продолжения.
- Если владелец нужен — карточка и есть запрос; не прячь решение в глубине
  отчёта.
- Не показывай секреты, токены, приватные пути и полные логи.

## Пример

```text
Outcome:   Возвраты не меняют баланс повторно
State:     verify
Progress:  4/5 acceptance proven
Candidate: abc12345
Rework:    1/3
Evidence:  gate PASS, focused tests green; .harness-orca/reports/T-014-gate-1.md
Needs you: no
Next:      independent verify, then owner gate
Resume:    automatic and safe
```

