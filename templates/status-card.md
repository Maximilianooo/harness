# Статус-карточка владельца

> Один экран. Владелец управляет продуктом, а не зоопарком агентов.
> Внутренние роли, волны и коды хуков — по запросу, не по умолчанию.

```
Outcome:   <что меняется для пользователя, одной фразой>
State:     <planned | ready | in_progress | verification | blocked | done>
Progress:  4/5 acceptance proven
Last proof: <команда/артефакт> на <sha8>
Risk:      <T1 | T2 | T3 — почему>
Budget:    62% used, attempt 1/3
Needs you: <no | один точный вопрос>
Next:      <следующий безопасный шаг>
Resume:    <automatic and safe | нужен человек>
```

## Правила

- `Outcome` — язык пользователя, не внутренние имена.
- `Last proof` — факт, а не «всё идёт хорошо».
- `Needs you` — один вопрос с вариантами и рекомендацией, а не список
  проблем.
- `Budget` — сколько потрачено и сколько попыток осталось.
- `Resume` — можно ли продолжать без человека.
- Если владелец нужен — статус-карточка и есть запрос; не прячьте
  решение в глубине отчёта.

## Пример

```
Outcome:   Возвраты не меняют баланс повторно
State:     verification
Progress:  4/5 acceptance proven
Last proof: focused tests passed on abc123
Risk:      T3 — financial state
Budget:    62% used, attempt 1/3
Needs you: no
Next:      full suite, independent verify, PR
Resume:    automatic and safe
```
