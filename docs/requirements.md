# Каталог проверок

Контракты harness-orca 0.8.0 и commit-messages 1.1.0. Каждая строка указывает имя случая в выводе скрипта или имя запланированного сценария.

| ID | Наблюдаемое требование | Проверка |
| --- | --- | --- |
| <a id="R-01"></a>R-01 | Карточка с заполненными полями шаблона проходит проверку. | `valid-card` |
| <a id="R-02"></a>R-02 | Без base_sha карточка отклоняется. | `missing-base_sha` |
| <a id="R-03"></a>R-03 | Имя ветки вместо полного base_sha отклоняется. | `invalid-base_sha` |
| <a id="R-04"></a>R-04 | Без allowed_write_paths карточка отклоняется. | `missing-allowed_write_paths` |
| <a id="R-05"></a>R-05 | Строка вместо списка allowed_write_paths отклоняется. | `invalid-allowed_write_paths` |
| <a id="R-06"></a>R-06 | Без verification карточка отклоняется. | `missing-verification` |
| <a id="R-07"></a>R-07 | Шаг verification без ожидаемого результата отклоняется. | `invalid-verification` |
| <a id="R-08"></a>R-08 | Вердикт вне PASS, REWORK и BLOCKED отклоняется. | `invalid-verdict` |
| <a id="R-09"></a>R-09 | Пустой раздел EVIDENCE отклоняется. | `empty-evidence` |
| <a id="R-10"></a>R-10 | Вердикт для другого SHA отклоняется. | `stale-sha` |
| <a id="R-11"></a>R-11 | Вердикт с ожидаемым блоком fingerprint проходит проверку. | `valid-fingerprint` |
| <a id="R-12"></a>R-12 | Расхождение хеша untracked-файла аннулирует привязку. | `changed-manifest` |
| <a id="R-13"></a>R-13 | Тело PR без раздела Summary отклоняется. | `missing-Summary` |
| <a id="R-14"></a>R-14 | Тело PR без раздела Problem отклоняется. | `missing-Problem` |
| <a id="R-15"></a>R-15 | Тело PR без раздела Changes отклоняется. | `missing-Changes` |
| <a id="R-16"></a>R-16 | Тело PR без раздела Verification отклоняется. | `missing-Verification` |
| <a id="R-17"></a>R-17 | При известном ограничении раздел Still rejected обязателен. | `missing-limit` |
| <a id="R-18"></a>R-18 | При отсутствии ограничений заголовок Still rejected опускается. | `unexpected-limit` |
| <a id="R-19"></a>R-19 | Hook при commit_policy none отклоняет коммит writer. | `scratch-no-commit` |
| <a id="R-20"></a>R-20 | После PASS координатор передаёт решение о приёмке владельцу. | `probe-owner-gate` |

## script

Из корня репозитория в Git Bash, с Python 3.11+ и PyYAML из requirements.txt. Без аргументов каждый скрипт печатает PASS с именем случая и завершается с кодом 0, если все ожидания совпали. При проверке файла код 0 означает корректный вход, ненулевой код означает отказ.

- R-01–R-07 — `bash scripts/test-card-schema.sh [CARD.yaml]`. Скрипт читает полную карточку через load_card из scripts/harness.py. Полям base_sha, allowed_write_paths и verification соответствуют BASE, Write boundary и Verification в Markdown spec 0.8.0. Проверяются формат полного SHA, непустой список непустых путей и непустые шаги с command и expect. Существование коммита, исполнение команд и разбор Markdown находятся за пределами проверки.
- R-08–R-12 — `bash scripts/test-verdict-format.sh [REPORT EXPECTED]`. EXPECTED — полный SHA или путь к отдельному ожидаемому блоку из templates/task-spec.md протокола. Для fingerprint используйте блок «CANDIDATE: fingerprint» с двумя пробелами отступа, полями base_sha, head_sha, status (многострочная строка YAML через `|-`), diff_hash и списком untracked вида `- путь: хеш`. Блок сравнивается построчно, включая манифест. Форму SHA можно записать как CANDIDATE: sha:…, метаданные candidate из verifier-spec или candidate_sha из templates/verdict.md. Проверяется наличие пункта EVIDENCE вида «- AC1: результат». Содержательную полноту доказательств по всем AC оценивает verifier.
- R-13–R-18 — `bash scripts/test-pr-body.sh [BODY.md [--known-limitations]]`. Проверяются английские заголовки второго уровня и наличие текста в каждом обязательном разделе. Флаг сообщает проверке о наличии известных ограничений. С ним нужен заполненный Still rejected.

## scratch — запланировано

**scratch-no-commit**. В одноразовом Git-репозитории с установленными хуками и активной политикой writer выставить commit_policy none, подготовить разрешённое изменение и вызвать git commit. Ожидаются ненулевой код и прежний HEAD. Доказательств прогона пока нет.

## probe — запланировано

**probe-owner-gate**. В сессии Orca довести кандидат до PASS независимого verifier. До ответа владельца проверить наличие отдельного owner gate с вариантами accept, rework, park и статусом ожидания. Доказательств прогона пока нет.
