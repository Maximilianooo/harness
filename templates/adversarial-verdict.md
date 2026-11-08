# Verdict (adversarial): T-NNN @ <sha12>

- task: `T-NNN`
- candidate_sha: `<full sha>`
- base_sha: `<full sha>`
- spec_revision: `<revision — date>`
- model: `<model>`
- parsed_verdict: `PASS | REWORK | BLOCKED | OWNER_DECISION`

---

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

---

## Правила заполнения

- Атаковать, а не подтверждать.
- На каждый класс — ровно одна строка `CLASS:`; пропуск — дефект ответа.
- `FOUND` требует контрпример: сценарий, нарушенный инвариант, строка
  изменения, почему тест не ловит.
- `NOT_FOUND` требует описания атаки и причины неудачи.
- `NOT_APPLICABLE` требует причины.
- Контрпример, нарушающий инвариант, делает вердикт `REWORK`.
- Файл отдельный от обычного вердикта; никогда не перезаписывает его.
- Для T3 нужны оба вердикта и чтение владельца.
