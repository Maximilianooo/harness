# Verdict: T-NNN @ <sha12>

- task: `T-NNN`
- candidate_sha: `<full sha>`
- spec_revision: `<revision — date>`
- model: `<model>`
- parsed_verdict: `PASS | REWORK | BLOCKED | OWNER_DECISION`

---

VERDICT: PASS | REWORK | BLOCKED | OWNER_DECISION

EVIDENCE:
- <acceptance criterion 1>: <где в diff его видно или почему его нет>
- <acceptance criterion 2>: ...

BLOCKING FINDINGS (только если REWORK):
- scenario: <какой сценарий ломается>
  invariant: <какой инвариант SPEC.md или AGENTS.md нарушен>
  proof: <минимальное воспроизведение или конкретная строка diff>
  test_that_misses_it: <почему существующий тест это не поймал>

NOTES (не блокирующие, опционально):
- <если есть>

---

## Правила заполнения

- `VERDICT` — ровно одна строка, одно из четырёх значений, заглавными.
- `EVIDENCE` — по каждому acceptance criterion из карточки; «не
  доказано» — валидный ответ, пустое место — нет.
- `BLOCKING FINDINGS` — только при `REWORK`; каждая находка обязана
  иметь scenario, invariant, proof, test_that_misses_it. Стилистика и
  «можно было бы лучше» блокерами не являются.
- `NOTES` — всё, что не блокирует: сомнения, вопросы, мелкие замечания.
- Вердикт привязан к SHA. Любой новый коммит делает его недействительным.
- Верификатор не исправляет кандидата и не пишет в его ветку.
