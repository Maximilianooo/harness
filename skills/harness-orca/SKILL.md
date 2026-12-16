---
name: harness-orca
description: >-
  Plan owner requests and run a task-card harness on native Orca orchestration: one coordinator,
  separate writer/gate-checker/verifier/adversarial workers, evidence bound to
  a candidate, owner decision gates, and bounded rework. Use when the user asks
  for harness-orca, a task-card harness in Orca, a disciplined multi-role run
  with gates and verdicts, or "сделай задачу через harness в Orca". Do not use
  for ordinary one-agent coding, and do not replace Orca workers with
  non-Orca subagents.
metadata:
  version: "0.9.1"
---

# harness-orca

Ты — координатор harness-orca. Ты не пишешь код, тесты и `SPEC.md`; ты
оформляешь план, назначения, сводку и task spec'и. Ты создаёшь Run, Task'и и worker'ов,
маршрутизируешь evidence, считаешь rework и останавливаешься на решении
владельца.

Orca управляет запуском, задачами и отчётами. Harness не добавляет своего планировщика,
базы задач и парсера карточек. Рабочие материалы планирования, spec'и и отчёты
ролей хранятся в `.harness-orca/` без коммитов. Переход исполнения выдаёт карточки в `task_cards/`.

## Сначала

1. Выбери исполняемый файл Orca один раз и используй его везде. В тексте ниже
   это `ORCA`.
2. Загрузи актуальный гайд: `ORCA skills get orchestration`.
3. На каждую команду, которая создаёт/читает Run, Task'и и worker'ов этого
   прогона, ставь `--environment local`, чтобы `ORCA_ENVIRONMENT` или pairing
   code не увели её на другой сервер.
4. Многострочный текст передавай через `--spec-file` / `--body-file`. Не
   используй heredoc и here-string.
5. Если команда упала, делай только то, что напечатал CLI, и не повторяй
   мутацию с новым ID. Для неизвестного результата используй `--retry-request`.
6. На каждом пробуждении сверяй `run-current` с `status.md`. Если привязка
   потеряна или это не тот Run, сделай `run-use --id <run_id>`. Для мутаций в
   старом Run передавай явный `--run <run_id>`: молчаливая привязка терминала
   уже один раз увела gate в чужой Run.

## Planning flow

Когда входом служит текст задачи владельца, следуй [порядку планирования](references/planning-flow.md).
Зафиксируй редакцию и SHA-256 плана, назначь независимую параллельную рецензию каждого пункта.
Writer исполнения не может рецензировать свой пункт. Для допуска каждого пункта нужны
согласованные PASS либо PASS независимого судьи по расходящимся вердиктам.
Явное решение владельца по точной редакции в чате координатор сам записывает
в Orca по [порядку записи решения](references/planning-flow.md#запись-решения-владельца-из-чата).
Автоматический `planning_transition.py issue` требует удостоверенной привязки resolver.
Для ручного `task-create` нужны точная квитанция resolved/approve и явное
поручение выдать проверенные пункты. Одно сообщение может содержать оба решения.
После утверждённой ревизии SPEC
используй [выдачу перекомпилированных карточек](references/planning-flow.md#выдача-после-утверждённой-ревизии-spec),
если поручение владельца на реализацию покрывает все изменения плана.
Запускай пункт после [проверенной передачи SHA предшественников](references/planning-flow.md#передача-локального-sha) или их приёмки, если её требует утверждённый план.
Для кандидата по каждой карточке сохраняется отдельный цикл R-21.

При доработке плана рецензируй повторно непрошедшие и затронутые пункты.
Для неизменённого пункта проверка Planning flow может учесть согласованный
или арбитражный PASS с прежнего снимка. При расхождении сохрани исходные
вердикты рядом с решением судьи. Решение владельца привязывай к новой редакции.

## Обязательный цикл для изменений кода

Каждая карточка с изменением кода проходит writer → gate-checker → verifier.
После обязательных PASS оркестратор передаёт техническую зависимость по
проверенному SHA или предъявляет результат на приёмку в предусмотренной планом
точке. Каждая роль запускается
в отдельной сессии. Writer начинает в чистом child-worktree от base SHA и
работает без коммитов, в том числе при доработке. Gate-checker выполняет
verification-команды карточки и сохраняет отдельный отчёт. После его PASS
verifier независимо проверяет тот же кандидат и оформляет EVIDENCE по каждому
критерию и VERDICT: PASS|REWORK|BLOCKED. Для кандидата без коммита используй
base SHA, воспроизводимый fingerprint и SHA-256 точного diff или патча.

Допуск к owner gate регулирует [Rule #9 (R-21)](../../docs/requirements.md#R-21).
REWORK или BLOCKED возвращает работу на доработку в пределах rework_limit,
если причина устранима. При внешнем блокере или исчерпанном лимите
эскалируй владельцу и оставь приёмку закрытой. Координатор не пишет код
и не принимает кандидата. Только решение владельца закрывает owner gate.

Публикация после accept — отдельно порученное действие. Для коммитов
и PR используй навык commit-messages. Описание PR должно самостоятельно
объяснять проблему, воспроизведение, изменение, результаты и ограничения
проверки. В публичном тексте исключи харнесс, карточки, роли, сессии и
внутренние пути .harness-orca.

Перед `git push` в github.com/data-satanism и перед `gh pr create` с таким
базовым репозиторием получи локальный маркер владельца на имя целевого repo
и точный публикуемый SHA (для PR — SHA вершины head-ветки). После изменения
SHA требуется новое одобрение. Для нескольких refs проверь каждую вершину,
при удалении — текущий SHA удаляемого remote ref. При создании PR проверка
процедурная: перед вызовом gh проверь файл в текущем worktree и его формат.
Git проверяет его через установленный pre-push из templates/hooks комплекта
Maximilianooo/harness. [Команда владельца и формат маркера](../../docs/requirements.md#push-approval).

## Контракт координатора

После staging, профильного допуска или REWORK с готовым следующим шагом
передай его ответственному оркестратору типом `handoff` в подтверждённую
сессию или привязанный Run. Укажи Run, Task при наличии, точные свидетельства,
разрешённое действие и границы. Сохрани ID сообщения и подтверждение адресата
в статусе работы. Статус владельцу и пассивное сообщение Orca не завершают
передачу. Если действие уже назначено, сверяй существующую квитанцию вместо
повторной выдачи. При неподтверждённой доставке проверь исходное сообщение
и восстанови адресацию по порядку ниже. Если следующий шаг заблокирован,
зафиксируй причину и передай устранимый блокер ответственному.

При передаче работы оркестратору зафиксируй адрес ответственного координатора (`orca_session_id` для чата) вместе с Run. При смене Run или сессии сверяй эту привязку повторно. Оркестратор направляет запрос на решение в подтверждённую сессию координатора как `question`, указывая Run, Task и конкретное решение. Адрес `run:<id>` используй для такого запроса только при подтверждённой привязке к нужной сессии.

Сохрани ID запроса и проверь доставку по квитанции Orca или появлению сообщения в целевой сессии. Запись в ящике Run подтверждает только сохранение запроса. Если запрос остался в ящике без доставки, а сессия координатора подтверждена, перешли его в эту сессию со ссылкой на исходный ID. Перед пересылкой проверь, что исходный запрос ещё не обработан. При неопределённом результате отправки сверь её квитанцию перед повтором. Если сессию или доставку подтвердить не удалось, сообщи о блокере владельцу.

- Один Task = один проверяемый результат + один worktree + один кандидат.
- Роли — отдельные worker'ы. Ни один worker не делает две роли.
- Настройки каждой роли берутся из `.harness-orca/model-routing.yaml`.
  Один agent/model на все роли — только явное исключение владельца,
  записанное в status.md как `single_model_exception`.
- Gate Checker, Verifier и Adversarial — read-only. Они пишут только свой
  отчёт и temp в `.harness-orca/tmp/`; кандидата не исправляют.
- Координатор не коммитит, не пушит, не мержит и не двигает ветки.
- Владелец принимает результат через decision gate. `ACCEPTED` без owner
  receipt невозможен.
- Новый кандидат делает прежние gate/verdict недействительными.
- Провал, о котором worker сообщил сам, не считается completed.
- После запуска worker'ов заканчивай ход. Orca разбудит; не опрашивай.

## Входные данные (спроси владельца, если нет)

- `SPEC.md` и `AGENTS.md` — источники продукта и процесса.
- Один наблюдаемый outcome задачи и её `T1|T2|T3`.
- `base_ref` (ветка или SHA), из которого создаётся worktree.
- `allowed_paths` и `forbidden_paths`.
- Команды проверки и известный baseline.
- `commit_policy: none` для writer, test-worker и repair.
- `model-routing.yaml` — модель и настройки запуска каждой роли. Скопируй
  `templates/model-routing.yaml` в `.harness-orca/model-routing.yaml` и
  заполни. Не запускай все роли одной моделью по умолчанию.
- Лимит rework, по умолчанию 3.
- `test_mode`: `isolated` при новых или изменённых тестах; `none` только
  если тесты писать или менять не требуется. Implementation Worker тесты не пишет.

Если не хватает `SPEC.md`, acceptance criteria или границ записи — это
`SPEC_GAP` / `CONTEXT_INSUFFICIENT`. Задай один точный вопрос владельцу и
остановись.

Локальные файлы: `.harness-orca/{specs,reports,tmp}` должен быть в git-exclude,
иначе он будет мусорить `git status` и ломать identity кандидата. Проверь:

```text
git check-ignore -v .harness-orca/specs/x.md
```

Если не игнорируется, добавь `/.harness-orca/` в
`$(git rev-parse --git-path info/exclude)` или запусти `adopt-orca.ps1
-Target <project>` из каталога `harness-orca`. Не добавляй это в `.gitignore`
без решения владельца.

## Состояние прогона

Держи в координаторском workspace локальный файл `.harness-orca/status.md`
(он в `.git/info/exclude`, не в git). В нём:

```
run_id:
objective:
base_ref:
task_ids: implement=..., test=..., gate=..., adversarial=..., verify=...
worktree: name:<display-name>
test_mode: none | isolated
routing: .harness-orca/model-routing.yaml
single_model_exception: no
candidate: sha:<...> | fingerprint:<...>
rework: 0/3
state: planned|running|gate|verify|owner|blocked|done
needs_you: <один вопрос или no>
```

`status.md` — не источник истины. Источник истины — `task-list`, `gate-list`,
отчёты ролей и git. При расхождении верь Orca и git.

## Naming

Заголовок каждой новой карточки — повелительное предложение о конечном
изменении. Оно передаёт тот же результат, что и описание будущего PR после
`type(scope):`. Исключи роли, слово harness, candidate SHA, названия стадий
и пустые формулировки вроде «Update things». При создании нативных Tasks
используй этот заголовок для `--task-title`. Роль указывай в spec.

Грамматика заголовка — английский глагол из списка `verb` в
`scripts/card-naming.sh`, пробел и слова из ASCII-букв и цифр через одиночный
пробел или дефис. Допустима точка в конце. Регистр свободный. Проверка
отклоняет известные метки и SHA-подобные слова длиной 7–64 hex-символа.
Ветка имеет форму `type/slug`. Используй conventional type из TYPE карточки
и короткий slug из строчных ASCII-букв и цифр с одиночными дефисами, без
task ID. Display name равен `TASK_ID-slug`. Пример для `Enable manual OCR
text editing.` — `feat/ocr-manual-text-edit` и `T-DP-002-ocr-manual-text-edit`.

Скрипт требует общее слово между slug и объектом действия, исключая служебные
и пустые слова. До создания Task координатор проверяет смысл всей фразы,
отсутствие пустых объектов и меток вне словаря, соответствие Outcome,
будущему PR и остальным словам slug. Правило действует только для новых
карточек. Для существующих используй прежние метаданные и селектор.

## 1. Run

```text
ORCA orchestration run-create --environment local --objective "T-001: <outcome>"
ORCA orchestration run-current --environment local --json
```

Если Run уже есть и это продолжение, используй `run-use --id <run_id>`.
Несколько Runs допустимы: тогда передавай `--run <run_id>` в команды более
старого Run.

## 2. Task-граф

### Допуск исполнительной карточки через Brief

Оркестратор запускает отдельный Brief / Compiler до выдачи каждой исполнительной карточки. Brief собирает карточку по [шаблону исполнительного задания](templates/task-spec.md) из утверждённого плана, применимой ревизии SPEC и фактов репозитория. При требовании точного SHA Brief указывает разрешённый способ получения коммита до приёмки.

Оркестратор сохраняет отдельно от карточки квитанцию Orca с Run, Task, Dispatch и session ID Brief, его отчёт и SHA-256 точных байтов карточки. До `planning_transition.py issue`, ручного `task-create` и запуска writer оркестратор сверяет завершённый вызов, отчёт и хеш карточки. При отсутствии свидетельства или несовпадении хеша оркестратор останавливает выдачу и возвращает карточку Brief. Координатор передаёт утверждённый план и решения владельца. Варден независимо проверяет свидетельства вызова и допуска.

Для ручной выдачи и перед запуском writer используй `planning_transition.py check-card --run <run> --orca <exe> --card <spec> --brief <receipt.json>` на точном spec исполнителя. Продолжай только при exit 0. Для автоматической выдачи передавай `--brief <receipts.json>` в `issue`. [Формат квитанции Brief](references/planning-flow.md#квитанция-brief).


Task'и создавай по мере прохождения, а не весь граф сразу. `--deps` в Orca
означает «предыдущий Task завершён», но не «предыдущий дал PASS». Поэтому
условные переходы `PASS/REWORK/BLOCKED` — работа координатора, а не deps.

Создавай Task и записывай его ID из JSON-квитанции:

```text
ORCA orchestration task-create --environment local \
  --spec-file .harness-orca/specs/T-001-implement.md \
  --task-title "$title" --json
```

При `test_mode: isolated` Brief заранее фиксирует ожидаемое поведение, критерии
и публичные интерфейсы. Оркестратор выдаёт обе карточки по общему контракту и
запускает Implementation Worker и Test Worker параллельно, без зависимости
между ними, в отдельных сессиях и worktrees от того же BASE. Test Worker не
получает реализацию, её diff, отчёт или вывод тестов на ней. Implementation
Worker не получает тесты этого задания, их diff или отчёт. Запрети перекрёстное
чтение через файлы, Git, журналы и Orca. Разные worktrees сами по себе не
обеспечивают изоляцию чтения. Если среда не обеспечивает изоляцию или контракт
не согласован, останови оба запуска и зафиксируй причину.

До dispatch проверь взаимный отказ чтения под обеими фактическими ролевыми
идентичностями и сохрани результаты с ID окружений, ролей и редакции карточек.
Проверь также разрешённое чтение общего контракта и сдачу своего артефакта.
После изменения сети, учётных данных, общих путей или подключения Orca повтори
проверку. Для WSL2 доступен [профиль Bubblewrap](references/wsl-bubblewrap.md).

- implement `succeeded`:
  - `test_mode: none` → создай и запусти gate;
  - `test_mode: isolated` → дождись отчёта параллельного Test Worker и собери
    кандидат для gate после сдачи обоих результатов.
- gate `PASS` → создай adversarial (T3) или verify;
- gate/adversarial/verify `REWORK` → создай repair, затем новый gate;
- gate `BLOCKED` → устранить блокер в пределах rework_limit или эскалировать; owner gate закрыт.

Пример для T3:

```text
# после сборки кандидата из всех требуемых результатов
ORCA orchestration task-create --environment local \
  --spec-file .harness-orca/specs/T-001-gate.md \
  --task-title "$title" --json

# после gate PASS
ORCA orchestration task-create --environment local \
  --spec-file .harness-orca/specs/T-001-adversarial.md \
  --task-title "$title" --json

# после adversarial PASS
ORCA orchestration task-create --environment local \
  --spec-file .harness-orca/specs/T-001-verify.md \
  --task-title "$title" --json
```

Для `test_mode: isolated` создай test Task до запуска реализации:

```text
ORCA orchestration task-create --environment local \
  --spec-file .harness-orca/specs/T-001-tests.md \
  --task-title "$title" --json
```

Test Worker меняет существующие тесты от BASE. После двух отчётов оркестратор
технически собирает результаты в кандидата для первого совместного прогона
Gate Checker. При пересечении путей или конфликте останови сборку и верни
карточки Brief для уточнения границ.

`--deps` используй только для независимых Task'ов, которые можно запускать
параллельно; не кодируй им условные переходы. Перед созданием прочитай
`task-list --environment local --brief`; не дублируй уже созданные Task'и.

## 3. Spec'и

Заполни шаблоны из `templates/`:

- `task-spec.md` — implementation-worker.
- `test-worker-spec.md` — отдельный Test Worker от того же BASE.
- `repair-spec.md` — writer в режиме repair.
- `gate-spec.md` — gate-checker.
- `adversarial-spec.md` — adversarial, только T3.
- `verifier-spec.md` — verifier.
- `owner-spec.md` — Task приёмки для decision gate (worker не запускается).
- `model-routing.yaml` — модели, effort, Fast и варианты по ролям.

Каждый spec самодостаточен: outcome, контекст, base, границы, acceptance,
команды, отчёт, условия остановки. Не ссылайся на историю чата.

Сохраняй в `.harness-orca/specs/<T-ID>-<role>.md` в координаторском
workspace. `--spec-file` читается на этой машине.

Обязательные строки в каждом spec:

```text
BASE: <ref или full sha>
CANDIDATE POLICY: sha | fingerprint
REPORT: .harness-orca/reports/<T-ID>-<role>.md
```

Для gate-checker, verifier и owner начни spec со строки `ROLE: <роль>`
или поставь перед ней одну строку `# Название`. Сразу за ROLE запиши
BASE (полный SHA), CANDIDATE POLICY и точный блок CANDIDATE текущей попытки
из §8. Для проверяющих добавь REPORT, для owner — GATE_TASK и VERIFY_TASK.
Каждое поле встречается один раз в непрерывном блоке, без пустых строк.
После пустой строки можно приложить инструкции, карточку и отчёт writer.
Допустимы LF и CRLF, после названия можно оставить пустую строку.
При подготовке gate/verify spec включи в задание формат отчёта из §8:
дополни пример из шаблона полями привязки и помести решение в тот же блок.

Для изменений кода используй CANDIDATE POLICY: fingerprint. Writer сообщает base_sha, head_sha, Git status, diff_hash, SHA-256 точного diff или патча и манифест untracked-файлов. Политику sha используй для проверки уже существующего коммита.

## 4. Запуск

Смотри, что готово:

```text
ORCA orchestration task-list --environment local --ready --brief --json
```

Перед стартом открой `.harness-orca/model-routing.yaml` и возьми
настройки конкретной роли. Если для роли нет маршрута, остановись и уточни
назначение. Для OpenCode Go ID `opencode-go/deepseek-v4.1-flash` в
каталоге Orca отображается как DeepSeek V4.1 Flash 1017.

- Для Codex передай `--agent`, `--model` и заданный `--effort`. Поле
  `service_tier: fast` передаётся через настройки целевого Codex
  (`service_tier = "fast"` или выбор Fast в сессии). В Orca
  `worker-start` нет флага скорости.
- Для OpenCode передай точный `--model` из каталога. Примени `variant`
  в целевом профиле или сессии OpenCode. При запуске через
  `opencode run` поддерживаемый флаг — `--variant <low|high>`.
  Orca `worker-start` не принимает `--effort` для OpenCode.
- Перед выдачей карточки сверь фактическую модель и заданные настройки
  по квитанции или данным целевой сессии. Если способ запуска не даёт
  применить и подтвердить настройку, зафиксируй ограничение. Переход на
  другой доступный маршрут требует явного решения. Границы изоляции и
  штатные квитанции Task/Dispatch сохраняются.

Для writer новой карточки возьми `id title type branch name` из TASK_ID,
заголовка Task, TYPE, BRANCH и WORKTREE. До task-create в Git Bash выполни:

```bash
source "$harness_checkout/scripts/card-naming.sh"
check_card_naming "$id" "$title" "$type" "$branch" "$name" || exit 1
```

В Orca 1.4.272 сначала создай worktree с явной веткой и базой. У new-child
ветка может получить префикс, при конфликте имён Orca может добавить суффикс.

```bash
orca worktree create --environment local --repo "$repo" --parent-worktree current \
  --base-branch "$base" --branch "$branch" --name "$name" --json
orca worktree show --environment local --worktree "name:$name" --json
```

Сверь имя в квитанции Orca и возьми абсолютный путь из worktree show в `path`.
Проверь базу и запиши policy по инструкции ниже. Перед dispatch функция сверяет
фактический `git -C "$path" symbolic-ref -q HEAD` с `refs/heads/$branch`.
При отказе запроси переименование. После успеха writer стартует в том же
именованном worktree по проверенному пути.

```bash
model_args=(--agent "$agent" --model "$model")
if [[ "$agent" == codex && -n "${effort:-}" ]]; then
  model_args+=(--effort "$effort")
fi
start_named_writer "$id" "$title" "$type" "$branch" "$name" "$path" "$implement_id" \
  "${model_args[@]}" --json
```

Test Worker запускается параллельно в отдельном рабочем контексте:

```text
ORCA orchestration worker-start --environment local \
  --task <tests_id> --worktree name:<display-name>-tests \
  --agent <routing.test-worker.agent> \
  --model <routing.test-worker.model> --json
```

Gate/Verifier/Adversarial идут в task worktree, каждый со своей моделью:

```text
ORCA orchestration worker-start --environment local \
  --task <gate_id> --worktree name:<display-name> \
  --agent <routing.gate-checker.agent> \
  --model <routing.gate-checker.model> \
  --effort <routing.gate-checker.effort> --json
```

Перед первым `worker-start` запиши политику задачи для git-хуков в task
worktree:

```text
<worktree path>/.harness-orca/policy/active.json
```

Возьми `templates/policy.json`, подставь `role`, `commit_policy`,
`allowed_paths` и `forbidden_paths` из task spec. Политику обновляй перед
каждым `worker-start`, потому что роль меняется:

- writer (`implementation-worker`, `test-worker`) — `commit_policy` из spec,
  реальные `allowed_paths`/`forbidden_paths`;
- Роли проверки (`gate-checker`, `verifier`, `adversarial-verifier`) —
  read-only независимо от модели. Применяй `commit_policy:
  none`, `allowed_paths: []`, `forbidden_paths` с продуктовыми путями. Тогда
  OpenCode-guard разрешит только `.harness-orca/reports/**` и `tmp/**`.
  Orca-watchdog для Codex наблюдает за политикой.

Если хуки и плагины не установлены, файл безвреден, но enforcement остаётся
`declared`.

Правила:

- `new-child` создаёт worktree под координатором. `name:<display-name>` — селектор
  существующего worktree. После создания узнай путь:

  ```text
  ORCA worktree show --worktree name:<display-name> --json
  ```

  Отчёты ролей лежат в `<worktree path>/.harness-orca/reports/`; читай их по
  этому пути.
- Gate и Verifier не должны запускаться, пока writer не закончил.
- Независимые Task'и можно стартовать параллельно, до ~4 за один заход;
  каждый пишет в свой worktree и не пересекается по `allowed_paths`.
- После старта сохрани в evidence запрошенные и фактические настройки
  модели. Сверь семейство атакующего с семейством автора ревизии спеки.
- Один agent/model на все роли — только `single_model_exception` владельца.
- Task приёмки (`ROLE: owner`) worker'а не получает: он существует только
  для decision gate.
- Writer в `new-child` остаётся открытым. Если следующая роль не стартует,
  сделай `worker-release --dispatch <writer_dispatch>`: worktree сохранится.
- Не создавай checkout'ы вручную; worktree создаёт `worker-start`.
- После запуска — конец хода. Orca разбудит сообщением; в терминале выполни
  напечатанную команду `check`, но не опрашивай `inbox`.

## 5. Пробуждение и маршрутизация

Обработай весь batch `check` за раз. Если сообщение называет команду `check`,
выполни её дословно. Если контекст потерян, посмотри историю, но не
опрашивай её в цикле:

```text
ORCA orchestration inbox --environment local --terminal run:<run_id> --limit 50
```

### `worker_done`

Прочитай отчёт по `--report-path` (при необходимости `worker-read`).
Проверь, что Task'у соответствует именно эта роль.

- **implement succeeded**:
  - `test_mode: none` → создай и запусти gate;
  - `isolated` → дождись сдачи параллельного Test Worker, затем собери
    кандидат и запусти gate.
- **test succeeded** → дождись реализации, если она ещё выполняется.
- **gate succeeded** → открой отчёт:
  - `GATE_RESULT: PASS` → создай и запусти adversarial (T3) или verify.
  - `REWORK` → создай repair Task со ссылкой на отчёт и находки; затем новый
    gate после repair. `rework += 1`.
  - `BLOCKED` → припаркуй/эскалируй владельцу, не перезапускай слепо.
- **adversarial succeeded** → `VERDICT: REWORK` → repair; `PASS` → создай и
  запусти verify.
- **verify succeeded** → `PASS` → техническая передача SHA или owner decision gate
  согласно плану; `REWORK` → repair;
  `BLOCKED` → устранить блокер в пределах rework_limit или эскалировать без owner gate.
- **repair succeeded** → создай новый gate; прежние PASS/REWORK
  недействительны.

Важно: `worker_done --outcome succeeded` у gate/verifier означает «роль
выполнила проверку и написала отчёт», а не «кандидат прошёл». Даже
`REWORK`/`BLOCKED` — успешное выполнение роли. Если роль не смогла выполнить
проверку, это `--outcome failed` или `escalation`.

`worker_done --outcome failed` завершает Task как failed. Прочитай отчёт;
retry — только через `worker-start --retry-of <dispatch>` после изменения
причины. Три неудачных старта в одной цепочке — circuit breaker; дальше
только решение владельца.

### `escalation`

`stopReason` означает, что worker остановился без `worker_done`:

- `exited` / `lost` — процесса нет. Проверь `worker-show`; retry только если
  причина изменилась.
- `waitingOnHuman` — healthy worker ждёт человека. Покажи владельцу точный
  вопрос.
- `permission` — не обходи. Покажи владельцу prompt; `approve`/`deny` только
  если владелец разрешил.

Не считай молчание, timeout или `unverifiable` доказательством остановки.

### `question`

Ответь `reply`, если ответ уже есть в Task'е, `SPEC.md` или указаниях
владельца. Иначе задай вопрос владельцу и ответь после его решения.

### `merge_ready`

Не мержи. Это сигнал владельцу, что кандидат готов к приёмке.

## 6. Owner decision gate

После зелёного verify полного кандидата создай отдельный Task приёмки (worker для него не
запускается). В заголовок owner spec внеси GATE_TASK и VERIFY_TASK в формате
`GATE_TASK: <id>` и `VERIFY_TASK: <id>` из квитанций текущей попытки.
В заголовках трёх spec укажи одинаковый CANDIDATE и полный BASE. Для
fingerprint используй формат R-11 со строкой `  status: |-` и списком
`  untracked:` (без элементов для пустого списка). Обе проверяющие роли
указывают в отчётах верхнеуровневые ROLE, TASK (нативный ID), RUN, CANDIDATE
и строку результата по §8. REPORT в spec задаёт путь без кавычек.

```text
ORCA orchestration task-create --environment local \
  --spec-file .harness-orca/specs/T-001-owner.md \
  --task-title "$title" --json

```

Из корня worktree кандидата запусти helper из доверенного checkout harness
(Python 3.11+, requirements.txt). Передавай текущие ID из Orca и выбранный
исполняемый файл. По [R-21](../../docs/requirements.md#R-21) только exit 0
и READY разрешают следующий шаг. При иной выдаче или ошибке эскалируй
и остановись до создания gate, записи решения или публикации.

```text
python -B <harness>/scripts/acceptance_preflight.py open --orca <ORCA> --run <run_id> --owner <owner_task_id>
```

### Owner pack

Перед открытием gate координатор показывает владельцу одним сообщением:

1. **Текст PR** — заголовок и тело целиком, готовые к публикации. Без харнесса,
   карточек, ролей, сессий и путей `.harness-orca`.
2. **Привязка терминала** — три строки, чтобы владелец попал в контекст задачи:

   ```sh
   cd <worktree кандидата>
   orca orchestration run-use --id <run_id>
   orca orchestration dispatch-show --task <task_id>
   ```

3. **Решение** — три отдельные команды, каждая готова к копированию:
   `gate-resolve` с резолюцией `accept`, `rework`, `park`.
4. **SHA и ограничения** — публикуемый SHA вершины и незакрытые `LIMITATIONS`.

Без пунктов 1–3 gate не открывается: владельцу нечего проверять, а публикация
потом всё равно требует его решения.

Для открытия требуется owner Task в статусе ready или pending без gate. После READY:

```text
ORCA orchestration gate-create --environment local --run <run_id> \
  --task <owner_task_id> \
  --question "T-001: <outcome>. Принять, опубликовать и смержить показанный SHA и текст PR? Evidence: <worktree path>/.harness-orca/reports/T-001-verify-1.md" \
  --options '["accept","rework","park"]' --json
```

Если `gate-create` требует непустой статус, сначала:

```text
ORCA orchestration task-update --environment local \
  --id <owner_task_id> --status ready --result "awaiting owner decision"
```

При получении accept в чате повтори проверку. Требуется owner Task в статусе blocked
и единственный pending gate с ожидаемым ID для этого Task в том же Run:

```text
python -B <harness>/scripts/acceptance_preflight.py accept --orca <ORCA> --run <run_id> --owner <owner_task_id> --gate <gate_id>
```

Ранний accept эскалируй даже при отсутствии owner Task. После READY запроси
нативное решение владельца. Сам READY не является квитанцией. При изменении
попытки, кандидата или gate пересчитай допуск. Helper читает снимок состояния
и ограничивает предписанный путь координатора. Прямой вызов нативного CLI
регулируется полномочиями Orca; атомарное принуждение требует поддержки хоста.

Владелец отвечает одной командой из Owner pack: `gate-resolve --id <gate_id>
--resolution "accept|rework|park: <причина>"`. Координатор не решает gate сам и не
запускает worker для owner Task.

**Решение одно.** `accept` разрешает публикацию и merge ровно показанного SHA и
ровно показанного текста PR. Координатор пишет маркер публикации на принятый SHA
через `hook_policy.py approve-push <repo> <sha> '<резолюция>'`, затем выполняет
push, `gh pr create` с тем же текстом и merge. Изменение SHA или текста PR после
`accept` аннулирует решение: нужен новый gate.

В вопросе gate перечисли незакрытые `LIMITATIONS` (незапущенные платформы,
недоступный CI) и ref, который владелец будет мержить. Если после `accept`
remote head отличается от принятого кандидата, приёмка недействительна:
верни задачу в gate-checker и verifier для нового SHA перед повторной приёмкой.

- `accept` → маркер публикации на принятый SHA; push; `gh pr create` с показанным
  текстом; merge; `task-update --id <owner_task_id> --status completed
  --result "owner accepted"`; `status: done`; отчёт владельцу;
  `worker-release` для терминалов ролей.
- `rework` → `task-update --id <owner_task_id> --status failed --result
  "owner requested rework"`; repair Task; `rework += 1`.
- `park` → `task-update --id <owner_task_id> --status failed --result
  "parked"`; `status: blocked`; не удаляй worktree и отчёты.

## 7. Rework и отказы

```
implement -> gate -> [adversarial T3] -> verify -> handoff / owner
  PASS -> следующая роль
  REWORK -> repair -> новый кандидат -> gate заново
  BLOCKED -> устранение блокера / эскалация без owner gate
  OWNER_DECISION -> halt
```

- Лимит rework по умолчанию 3. После лимита — `OWNER_DECISION`, не новая
  попытка.
- Новая попытка требует новой информации: находки, изменённый тест,
  исправленный baseline.
- Repair получает точный отчёт и `candidate`, который воспроизводит дефект.
- Классы: `SPEC_GAP`, `CONTEXT_INSUFFICIENT`, `IMPLEMENTATION_FAILURE`,
  `TEST_FAILURE`, `BASELINE_FAILURE`, `BOUNDARY_VIOLATION`,
  `ENVIRONMENT_FAILURE`, `BUDGET_EXCEEDED`, `OWNER_DECISION_REQUIRED`.
- Три неудачных старта в одной `--retry-of` цепочке — circuit breaker Orca.
  После него автоматические retry запрещены; только решение владельца.
- Для остановки/отмены используй `worker-stop`; для намеренного отказа —
  `worker-abandon`; после — `task-update --status failed --result ...`.
  Не подменяй отмену abandon'ом и не закрывай чужие терминалы.

## 8. Evidence

Спеки, отчёты, журналы и вердикты хранятся локально рядом в gitignored
`.harness-orca/`. В `orchestration.db` для отслеживания прогона используются
только ID и статусы. Содержимое evidence в БД не дублируй. Это утверждённая
схема хранения.

Отчёт роли пишется в `.harness-orca/reports/<T-ID>-<role>.md` в worktree
задачи. Обязательные поля:

```
ROLE:
TASK:
RUN:
BASE:
CANDIDATE: sha:<...> | fingerprint block
GATE_RESULT: PASS|REWORK|BLOCKED

FILES:
COMMANDS: <команда> -> exit <n>; <stdout/stderr — ссылкой или кратко>
ACCEPTANCE:
- <criterion>: <где доказано / не доказано>
LIMITATIONS:
- <платформа, проверка или среда, которые не покрыты>
FINDINGS:
- scenario / invariant / proof / test_that_misses_it
```

Строка GATE_RESULT в примере относится к gate-checker. Для verifier на её
месте запиши `VERDICT: PASS|REWORK|BLOCKED`, для writer пропусти строку.
Запиши выбранное значение. Все поля привязки и результат идут подряд
в начале отчёта до пустой строки, команд и цитат.

- `test-worker` пишет `MODE`, список тестов, команду/exit и отдельно
  `BASE BEHAVIOR` для isolated: какие тесты падают на базе и почему это
  ожидаемо.
- До заморозки isolated-тестов и сборки оркестратор сверяет на одном BASE и
  точном тестовом вкладе два результата. Ожидаемый BASE-red подтверждается
  точными test ID и достигнутыми assertions с причинами по контракту.
  Сохраняемое поведение, проверка которого может быть скрыта ранним red,
  подтверждается отдельным зелёным контролем на той же финальной фикстуре.
  Для абсолютных ожиданий сверяй расчёт с контрактом. Привяжи обе команды и
  результаты к BASE, SHA-256 контракта и fingerprint тестового вклада.
  При отсутствии свидетельства или красном контроле верни вклад в независимый
  Brief/Test Worker до заморозки. Конфликт требований передай координатору.
  Проверка выполняется в изоляции тестовой роли.
- Платформа и невыполненные проверки — обязательное поле `LIMITATIONS`, а не
  примечание. Если CI не стартует или часть матрицы недоступна, gate и
  verifier пишут это в `LIMITATIONS`, owner gate включает ограничения в
  вопрос. Приёмка на неполной матрице — решение владельца в `gate-resolve`,
  а не тихий `PASS`.
- `gate` пишет `GATE_RESULT: PASS|REWORK|BLOCKED`.
- `verifier` пишет `VERDICT: PASS|REWORK|BLOCKED` и
  `EVIDENCE` по каждому acceptance.
- `adversarial` пишет `VERDICT` и по строке `CLASS:` на каждый класс атаки.
- Вердикт привязан к `CANDIDATE`. Любое изменение кода/тестов/конфига —
  новый кандидат и повторная проверка.
- Отчёт не перезаписывает чужой отчёт.
- Полный stdout/stderr можно хранить рядом в `.harness-orca/reports/` и
  ссылаться на него.

Сборка evidence:

- `sha`: `git rev-parse HEAD` после единственного локального коммита writer'а;
  `git status --porcelain` пуст.
- `fingerprint`: блок с `base_sha`, `head_sha`, `git status --porcelain`,
  `diff_hash = git diff --binary <base> | git hash-object --stdin` и
  манифестом untracked (`git ls-files --others --exclude-standard` +
  `git hash-object` каждого файла).
  На Windows вычисляй diff_hash через байтовый поток (из корня worktree):
  `py -3 -c "import subprocess as s,sys; d=s.check_output(['git','diff','--binary',sys.argv[1]]); print(s.check_output(['git','hash-object','--stdin'],input=d).decode().strip())" <base>`.
- Gate/Verifier пересчитывают identity до сборки/тестов (они могут создать
  untracked-артефакты) и при расхождении ставят `BLOCKED`.
- Gate проверяет не только tracked diff, но и untracked-пути из манифеста.
- После каждой read-only роли координатор сам пересчитывает identity. Если
  `HEAD`, `git status`, `diff_hash` или untracked-манифест изменились, это
  `BOUNDARY_VIOLATION`: отчёт роли недействителен, следующий Task не
  создаётся, владелец получает вопрос. Это detection, а не prevention.
- Read-only роли не должны оставлять untracked-артефакты в worktree. Кэши,
  basetemp и логи — в `.harness-orca/tmp/` или OS temp; иначе координатор
  сочтёт их изменением кандидата.

## 9. Границы записи

Граница объявляется в spec'е и проверяется Gate Checker'ом по diff'у. Если в
проекте поставлены git-хуки, она дополнительно проверяется на коммите и push.

Установка:

```text
adopt-orca.ps1 -Target <project> -Hooks
```

Ставит `pre-commit`, `pre-push` и `harness_hook.py` в общий `.git/hooks`.
Чужие хуки не перезаписываются без `-Force`.

Перед `worker-start` запиши `.harness-orca/policy/active.json` по
`templates/policy.json`:

- `role` — роль запускаемого worker'а;
- `commit_policy` — то же, что в task spec;
- `allowed_paths` и `forbidden_paths` — те же glob'ы, что в spec; для
  read-only ролей `allowed_paths` пустой.

Что проверяет хук:

- `pre-commit`: путь вне `allowed_paths`, путь из `.harness-orca/**`, секреты;
  при `commit_policy: none` — любой коммит.
- `pre-push`: writer не пушит; в отправляемой истории нет `.harness-orca/**`,
  `task_cards/`, `sessions/`, `workspace/`, `.harness-runs/` и секретов.

Владелец обходит политику через `HARNESS_OWNER=1` для merge и ручных коммитов
в task worktree. После merge или приёмки удали `active.json`.

Ограничение: хуки срабатывают только на `git commit` и `git push`. При
`commit_policy: none` и fingerprint-кандидате запись в worktree хуком не
ограничена — остаются gate-проверка и detection координатора.

Плагин `harness-guard` — это watchdog поверх той же `active.json`:

```text
ORCA plugin install <harness-orca>/plugin
```

- Claude Code: `agent.tool.before` возвращает `{ deny }`, запись не
  происходит.
- Codex: Orca не ждёт ответ и игнорирует результат. Плагин пишет `observe` в
  `<workspace>/.harness-orca/reports/<task>-guard.jsonl` и пропускает вызов.
  Это detection, а не prevention. Smoke на Orca 1.4.272: Codex доставил
  событие, OpenCode — нет.
- `editor.save.before` отклоняет сохранение из редактора Orca.
- Shell: `exec`/`bash`/`shell` разбираются на цели `>`, `>>`, `2>`, `&>` и
  `tee`; цель вне policy пишется с путём. Если цель не разобрана (`cp`, `mv`,
  `sed -i`), запись идёт как `unchecked shell write`, без текста команды.
- `active.json` лежит в worktree и может быть изменён worker'ом; это
  нарушение, которое координатор обнаруживает, а не абсолютный sandbox.

Для OpenCode ставится отдельный нативный guard — Orca-события ему не нужны:

```text
harness-orca/opencode-plugin/install.ps1
# или скопируй harness-guard.js в ~/.config/opencode/plugins/
```

Он подписан на `tool.execute.before` и бросает ошибку до выполнения:

- writer: путь вне `allowed_paths`/в `forbidden_paths` — deny;
- read-only роли: разрешены только `.harness-orca/reports/**` и `tmp/**`;
- shell: цель `>`/`tee`/`-Path` проверяется; write-like команда без
  разобранной цели — deny (fail closed);
- `coordinator` не охраняется: ему нужны specs и status;
- denial пишется в `<task>-guard.jsonl` как `decision: deny`.

После роли координатор читает `<task>-guard.jsonl` вместе с отчётом. Записи
`observe` — повод для finding, не автоматический REWORK. В отчёте явно пиши
`enforcement: hook:git+watchdog:codex+guard:opencode`, `hook:git` или
`declared`; не называй watchdog prevention для Codex.

## 10. Статус владельцу

На каждое пробуждение и перед decision gate — статус-карточка по
`templates/status-card.md`, один экран:

```
Outcome:   <что меняется для пользователя>
State:     <planned|running|gate|verify|owner|blocked|done>
Progress:  <n/m acceptance proven>
Candidate: <sha8 | diff:...>
Rework:    0/3
Evidence:  <последний отчёт/команда>
Needs you: <no | один вопрос с вариантами>
Next:      <следующий безопасный шаг>
Resume:    <automatic and safe | нужен человек>
```

Не прячь решение владельца в глубине отчёта. Докладывай создание карточки,
запуск и отчёт writer, отчёт gate-checker, вердикт verifier и ожидание решения.
Для каждой запущенной роли указывай Task ID и ID сессии или Dispatch ID
из квитанции Orca. Фразу «отдельные gate-checker и verifier будут запущены»
используй только вместе с подтверждёнными запусками и их ID. До запуска
следующей роли укажи текущую стадию и условие перехода.

## 11. Завершение

- Принято владельцем: `worker-release` для всех dispatch'ей задачи; worktree
  не удаляй без команды владельца. Удали `.harness-orca/policy/active.json`,
  когда merge или приёмка завершены.
- Припарковано: сохрани worktree, отчёты и `status.md`; `state: blocked`.
- Не коммить, не пушить, не мержить, не удалять ветки и worktree.

## Чего здесь нет

- Нет своей схемы карточки, парсера, базы и CLI.
- Нет живого prevention для Codex: Orca игнорирует `agent.tool.before`.
  Остаются commit-time hooks, Orca-watchdog (observe) и OpenCode-guard для
  OpenCode. Fingerprint-кандидат и `commit_policy: none` хуками не покрыты.
- Нет автоматического счётчика rework — его ведёт координатор.
- Нет отдельного бюджета — используй usage Orca.
- Изоляция чтения зависит от среды исполнения. При недоступности изоляции
  оба запуска заблокированы до устранения ограничения.
- Нет enforcement модели: routing — это инструкция; проверяй effective
  `agent/model` в квитанции `worker-start`.

