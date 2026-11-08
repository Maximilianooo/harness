# Gate report: T-NNN @ <sha12>

- task_id: `T-NNN`
- base_sha: `<full sha>`
- candidate_sha: `<full sha>`
- spec_revision: `<revision — date>`
- model: `gpt-6-luna`
- reasoning_effort: `high`
- actual_model_version: `<если провайдер сообщает; иначе unknown>`

GATE_RESULT: PASS | REWORK | BLOCKED

| Проверка | Результат | Evidence |
|---|---|---|
| Сборка | PASS / FAIL / BLOCKED / N/A | команда, exit-код, лог; для N/A — причина |
| Тесты | PASS / FAIL / BLOCKED / N/A | команда, exit-код, лог, сравнение с baseline |
| Write boundary / forbidden paths | PASS / FAIL / BLOCKED | полный diff base..candidate, список путей |
| Scope задачи | PASS / FAIL / BLOCKED | карточка, governing-требования, конкретные изменения |

## Находки

- scenario: <сценарий>
  invariant: <нарушенная граница или требование>
  proof: <команда / лог / path:line>
  route: <implementation-worker / test-worker / brief / owner>

## Правила

- Ничего не исправлять в коде, тестах, конфигурации или карточке.
- Команды выполнять в отдельном проверочном workspace на candidate SHA;
  разрешены только временные результаты сборки/тестов вне tracked-файлов.
- Писать только собственный отчёт, не перезаписывать другие отчёты.
- Ошибка кандидата — REWORK; невозможность проверки или неразрешённый
  baseline failure — BLOCKED. PASS требует всех обязательных проверок.
- Выводы и логи привязаны к указанному SHA; новый кандидат требует
  новой проверки. Полный stdout/stderr хранить в evidence, здесь — ссылки.
- Отчёт не заменяет семантический вердикт Verifier и не разрешает merge.
