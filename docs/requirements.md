# Каталог проверок

Контракты harness-orca 0.9.1 и commit-messages 1.1.0. Для процедурных требований указаны источники и порядок ручной проверки.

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

<a id="R-21"></a>
## R-21. Rule #9 — допуск к приёмке

Перед открытием owner gate и повторно перед записью решения из чата требуются
два завершённых Task текущей попытки в одном Run. Отчёт gate-checker должен
содержать GATE_RESULT: PASS, отчёт независимого verifier — VERDICT: PASS.
Оба отчёта должны указывать свои нативные Task ID, Run и точный текущий
кандидат. До открытия gate owner Task должен иметь статус ready или pending и не иметь gate.
Для решения из чата требуется owner Task в статусе blocked и единственный pending gate
с ожидаемым ID для этого Task в том же Run.
При раннем accept, отсутствии данных, расхождении, REWORK или BLOCKED
координатор эскалирует: owner gate остаётся в прежнем состоянии, квитанция
ACCEPTED не создаётся, публикация не запускается. Запроси новое решение
владельца после выполнения условий.

Из корня checkout, Python 3.11+ с requirements.txt:

```sh
python -B scripts/test_acceptance_preflight.py
```

Ожидаются exit 0 и PASS для каждой строки ниже. Проверки используют временный
локальный клон и подменяют Orca CLI. В раннем сценарии сравниваются состояние
gate до и после chat accept и список фактически вызванных команд.

| Наблюдаемое поведение | Проверка |
| --- | --- |
| До открытия gate обе проверки прошли. | `open-after-both-pass` |
| Статус blocked до открытия gate отклонён. | `blocked-owner-before-open` |
| Chat accept для blocked owner Task без gate отклонён. | `blocked-owner-without-gate` |
| Chat accept для ready owner Task с pending gate отклонён. | `ready-owner-before-accept` |
| Chat accept без отчёта verifier эскалирован, gate прежний, мутаций нет. | `early-chat-accept` |
| Завершённый gate-checker сообщил REWORK. | `missing-gate-pass` |
| Завершённый verifier сообщил BLOCKED. | `blocked-verifier` |
| Отчёт из другого Run отклонён. | `wrong-report-run` |
| Отчёт предыдущего verifier Task отклонён. | `wrong-verifier-task` |
| Незавершённый verifier с PASS отклонён. | `incomplete-verifier` |
| Gate другого owner Task отклонён. | `wrong-owner-gate` |
| Два PASS и ожидающий owner gate допускают решение. | `pending-gate-both-pass` |
| Текущий fingerprint проходит проверку. | `current-fingerprint` |
| Spec с CRLF, заголовком и вложенными карточками принимается. | `native-crlf-embedded-cards` |
| Повтор ROLE в основном блоке отклонён. | `duplicate-header-role` |
| Кандидат указан только во вложенном отчёте writer. | `candidate-only-in-writer-report` |
| PASS только в цитате предыдущего отчёта отклонён. | `embedded-verdict-only` |
| Изменение содержимого untracked-файла аннулирует допуск. | `stale-untracked-content` |

## Выдача задач по плану

| ID | Наблюдаемое требование | Проверка |
| --- | --- | --- |
| <a id="R-22"></a>R-22 | На Orca 1.4.272 production issue при resolved/approve без удостоверенной привязки resolver возвращает denied и пустой cards. | Живой T-005 в [H-11](../findings.md#h-11); положительные сценарии test_planning_transition только на fixtures. |
| <a id="R-23"></a>R-23 | Координатор записывает явное решение владельца из чата в точный нативный гейт плана под своим удостоверением и сверяет резолюцию. Перед ручным task-create он сверяет PASS, Run, owner Task, gate, редакцию, SHA-256, пункты, квитанцию resolved/approve и явное полномочие выдать карточки. Одно сообщение может содержать оба решения. После утверждённой ревизии SPEC он сверяет поручение начать реализацию, одобрение точного дифа SPEC и покрытие всех изменений плана этими решениями. В spec сохраняются доказательства применённого маршрута. | Сверить spec с решениями владельца и свидетельствами по [порядку выдачи](../skills/harness-orca/references/planning-flow.md). |
| <a id="R-24"></a>R-24 | Повтор использует прежний Task, неопределённый запрос требует восстановления. Для технической зависимости внутри утверждённого плана оркестратор допускает writer по проверенному SHA предшественника после обязательных PASS, если план прямо не требует приёмки. Полный кандидат проходит приёмку по R-21. Team push требует отдельного разрешения. | Проверить task-list, квитанции предшественников и `acceptance_preflight.py handoff` для точного SHA. |

<a id="R-25"></a>
## R-25. Имена новых карточек

Заголовок каждой новой карточки — повелительное предложение о конечном
изменении, совпадающее по смыслу с будущим PR. Исключи роли, слово harness,
candidate SHA, названия стадий и пустые формулировки. Ограниченная грамматика
и проверка координатором смысла и лексики описаны в [Naming](../skills/harness-orca/SKILL.md#naming).

Имя файла нового плана или спека включает task-id, короткий смысловой slug из той же терминологии, что и заголовок карточки, и ревизию. Пример: `plans/T-DP-005-ai-summary.r2.md`. По тому же правилу именуй файлы исследовательских отчётов.
Пример ветки и имени worktree — `feat/ocr-manual-text-edit` и
`T-DP-002-ocr-manual-text-edit`. Для прежних задач действует прежний формат.

Запуск из корня в Git Bash — `bash scripts/test-card-naming.sh [имя-случая]`.

| Наблюдаемое поведение | Проверка |
| --- | --- |
| Заголовок начинается с глагола действия и содержит объект. | `imperative-title` |
| Известные служебные метки и SHA отклоняются. | `forbidden-labels` |
| Ветка имеет форму type/slug со строчными словами через дефис. | `branch-pattern` |
| Conventional type ветки совпадает с TYPE карточки. | `branch-type` |
| В slug отсутствует task ID. | `task-id-exclusion` |
| Имя worktree равно TASK_ID-slug. | `worktree-slug` |
| Slug и заголовок содержат общее предметное слово. | `title-vocabulary` |
| При неверной ветке координатор запрашивает переименование до вызова writer. | `scratch-before-dispatch` |

<a id="R-26"></a>
## R-26. Единое решение владельца

Перед открытием owner gate координатор показывает владельцу одним сообщением:

- текст PR целиком — заголовок и тело, готовые к публикации;
- команды привязки терминала к задаче: `cd <worktree>`, `orca orchestration
  run-use --id <run_id>`, `orca orchestration dispatch-show --task <task_id>`;
- три отдельные команды решения: `gate-resolve` с резолюцией `accept`, `rework`,
  `park`;
- публикуемый SHA вершины и незакрытые `LIMITATIONS`.

Без текста PR и команд gate не открывается.

Решение одно. `accept` разрешает публикацию и merge ровно показанного SHA и ровно
показанного текста PR: координатор пишет маркер публикации на принятый SHA,
выполняет push, создаёт PR с тем же текстом и мержит. Изменение SHA или текста PR
после `accept` аннулирует решение и требует нового gate.

Проверка: `owner-pack` — в сообщении есть текст PR, команды привязки и три команды
решения; при `accept` публикуется тот же SHA и тот же текст.

## script

Из корня репозитория в Git Bash, с Python 3.11+ и PyYAML из requirements.txt. Без аргументов каждый скрипт печатает PASS с именем случая и завершается с кодом 0, если все ожидания совпали. При проверке файла код 0 означает корректный вход, ненулевой код означает отказ.

- R-01–R-07 — `bash scripts/test-card-schema.sh [CARD.yaml]`. Скрипт читает полную карточку через load_card из scripts/harness.py. Полям base_sha, allowed_write_paths и verification соответствуют BASE, Write boundary и Verification в Markdown spec 0.8.0. Проверяются формат полного SHA, непустой список непустых путей и непустые шаги с command и expect. Существование коммита, исполнение команд и разбор Markdown находятся за пределами проверки.
- R-08–R-12 — `bash scripts/test-verdict-format.sh [REPORT EXPECTED]`. EXPECTED — полный SHA или путь к отдельному ожидаемому блоку из templates/task-spec.md протокола. Для fingerprint используйте блок «CANDIDATE: fingerprint» с двумя пробелами отступа, полями base_sha, head_sha, status (многострочная строка YAML через `|-`), diff_hash и списком untracked вида `- путь: хеш`. Блок сравнивается построчно, включая манифест. Форму SHA можно записать как CANDIDATE: sha:…, метаданные candidate из verifier-spec или candidate_sha из templates/verdict.md. Проверяется наличие пункта EVIDENCE вида «- AC1: результат». Содержательную полноту доказательств по всем AC оценивает verifier.
- R-13–R-18 — `bash scripts/test-pr-body.sh [BODY.md [--known-limitations]]`. Проверяются английские заголовки второго уровня и наличие текста в каждом обязательном разделе. Флаг сообщает проверке о наличии известных ограничений. С ним нужен заполненный Still rejected.

<a id="push-approval"></a>
## Одобрение публикации

В потоке **harness-orca** маркер пишет координатор из решения владельца об
`accept`: причина — резолюция владельца, SHA — принятая вершина. Отдельный
запуск `approve-push` владельцем для этой задачи не требуется. Вне harness-orca
владелец запускает helper сам, как описано ниже.

Владелец запускает команду в worktree, из которого будет выполнен push.
Пример для PowerShell, где `$policy` — полный путь к поставляемому
`templates/hooks/hook_policy.py` в checkout Maximilianooo/harness:

```powershell
python -B $policy approve-push example (git rev-parse HEAD) 'Проверил изменения для релиза'
```

Передайте имя репозитория назначения без суффикса .git и полный SHA
отправляемой вершины. При force push это новая вершина. При удалении
локальная вершина нулевая, поэтому берётся прежний SHA удаляемой ссылки
из stdin Git. Маркер действует в текущем worktree для той же пары repo/SHA
при повторном push. Путь — `.harness-orca/approvals/push-<repo>-<sha>.granted`
(имя и hex строчными буквами). UTF-8, одна строка вида
`2026-11-25T10:32:00Z Проверил изменения`, причина — 1–160 печатных
символов без крайних пробелов. Для отзыва удалите файл. Локальный
Git-контроль фиксирует наличие записи, личность её создателя файл не удостоверяет.

`bash scripts/test-approval-push.sh` проверяет следующие случаи без сети.

| Наблюдаемое поведение | Проверка |
| --- | --- |
| Team URL на origin требует маркер. | `missing-marker` |
| URL назначения во втором аргументе требует маркер при другом имени remote. | `pushurl-destination` |
| SSH URL с портом учитывается. | `ssh-url` |
| SSH в записи scp учитывается. | `scp-url` |
| Maximilianooo/harness проходит без маркера. | `personal-repo` |
| Домен с похожим префиксом проходит. | `exact-host` |
| Владелец с похожим префиксом проходит. | `exact-owner` |
| Пустой stdin проходит. | `empty-updates` |
| Одобрение другой вершины отклоняется. | `wrong-sha` |
| Одобрение другого repo отклоняется. | `wrong-repo` |
| Один неодобренный ref блокирует набор. | `multi-ref-missing` |
| Для отката ветки маркер старой вершины недостаточен. | `force-new-tip` |
| Удаление без маркера прежней вершины отклоняется. | `delete-old-tip` |
| Пустой файл отклоняется. | `empty-marker` |
| Недействительная дата отклоняется. | `bad-date` |
| Лишняя строка отклоняется. | `multiline-marker` |
| Диагностика скрывает текст причины. | `reason-redacted` |
| Маркер helper разрешает push одной вершины. | `valid-marker` |
| Все одобренные refs проходят вместе. | `multi-ref-approved` |
| Маркер новой вершины разрешает force push. | `force-approved` |
| Одобренный прежний SHA разрешает удаление. | `delete-approved` |
| Маркер в отправляемой истории блокирует push. | `private-history` |
| Helper отклоняет путь вместо имени. | `invalid-repo` |
| Helper отклоняет сокращённый SHA. | `short-sha` |
| Helper отклоняет причину из пробелов. | `empty-reason` |
| Связанный worktree требует собственного маркера. | `separate-worktree` |
| Полный 64-значный ID поддерживается. | `sha256-delete` |
| Новая ветка с одобрением и унаследованным от main файлом .env.example проходит. | `inherited-env-example` |
| Даже пустой диапазон требует маркер для отправляемого SHA. | `stale-marker-empty-range` |
| Безопасное изменение отслеживаемого в main файла .env.example проходит. | `tracked-env-example` |
| Новый secrets/x отклоняется с SECRET_IN_GIT. | `new-secret-path` |
| При отличающемся HEAD проверяется отправляемый SHA из stdin. | `outgoing-ref-with-different-head` |
| Секрет в промежуточной версии отслеживаемого файла отклоняется даже после восстановления. Текст секрета скрыт. | `tracked-secret-restored` |
| При другом URL назначения история новой ветки проверяется целиком. | `different-destination` |
| Секрет, удалённый до точки ветвления в опубликованной main, не блокирует новый коммит. | `published-history-excluded` |
| Некорректная строка stdin блокирует push. | `malformed-row` |
| Отсутствующий объект прежней вершины блокирует push. | `missing-old-object` |
| При отсутствии общего предка с известной main новая ветка отклоняется. | `no-merge-base` |
| Изменение маркера, уже отслеживаемого в main, отклоняется с LAPTOP_ONLY_PATHS_IN_HISTORY. | `tracked-approval` |
| Проверка индекса изолирована от изменений рабочего дерева. | pytest: `test_staged_config_checked_not_worktree`, `test_dirty_config_does_not_block_safe_index` |

Для существующей ссылки hook проверяет диапазон от объявленной старой вершины до отправляемой.
Для новой ветки начало диапазона — общий предок отправляемой вершины и локального снимка
`refs/remotes/origin/main`. Hook фиксирует SHA снимка один раз, если URL назначения точно
совпадает с единственным URL чтения origin. Снимок может устареть. Без него проверяется
вся история новой ветки. Ветка может происходить от другой удалённой ссылки, поэтому
диапазон относительно main может включать уже опубликованные там коммиты. Hook не выполняет fetch.

## scratch — запланировано

**scratch-no-commit**. В одноразовом Git-репозитории с установленными хуками и активной политикой writer выставить commit_policy none, подготовить разрешённое изменение и вызвать git commit. Ожидаются ненулевой код и прежний HEAD. Доказательств прогона пока нет.

## probe — запланировано

**probe-owner-gate**. В сессии Orca довести кандидат до PASS независимого verifier. До ответа владельца проверить наличие отдельного owner gate с вариантами accept, rework, park и статусом ожидания. Доказательств прогона пока нет.

**probe-owner-pack**. В сессии Orca довести кандидат до PASS независимого verifier и проверить сообщение владельцу: есть текст PR целиком, команды привязки терминала и три отдельные команды решения. После accept проверить, что опубликован тот же SHA и тот же текст PR, что показан до решения. Доказательств прогона пока нет.
