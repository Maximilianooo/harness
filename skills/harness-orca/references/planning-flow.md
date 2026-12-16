# Planning flow · от текста владельца до запуска пункта

## 1. Зафиксировать задачу и Run

Согласуй результат, границы доступа, исходный SHA и проверку результата по [контрактам продукта](../../../SPEC.md). Разложи текст на пункты с устойчивыми ID, наблюдаемым критерием, риском и локальными зависимостями. Для внешнего критерия укажи источник, фиксированную версию и место проверки. При нехватке доступа или версии запроси сведения у владельца.

Команды ниже рассчитаны на PowerShell из корня доверенного checkout. В новом прогоне координатор выполняет первую команду создания один раз. При продолжении возьми сохранённый ID из `.harness-orca/status.md`.

```powershell
$orca = (Get-Command orca.exe).Source
& $orca skills get orchestration
& $orca orchestration run-create --environment local --objective 'Рецензия плана' --json
& $orca orchestration run-current --environment local --json
```

Сохрани выданный ID как `$run`, вместе с рабочим каталогом и привязкой координатора. При каждом пробуждении, перед open, при передаче вопроса владельцу и после его решения сравни run-current с записью. При потере привязки **исходный координатор** сначала читает состояние, затем восстанавливает нужный Run и проверяет его снова:

```powershell
& $orca orchestration run-show --environment local --id $run --json --full
& $orca orchestration run-use --environment local --id $run --json
& $orca orchestration run-current --environment local --json
```

Если привязка неожиданно сменилась или восстановление отклонено, остановись и передай владельцу ID и ответ CLI. Для решения владельца согласуй временную передачу привязки только при нативном отказе `run_required` (шаг 5).

## 2. Снимок и локальная проверка

Сохрани редакцию в отдельном файле по [шаблону плана](../templates/plan.md). Минимальный пример ниже содержит один пункт. В примерах JSON далее примерные значения plan_sha256 и report_sha256 (UTF-8, LF, конечный LF) замени нижнерегистровыми SHA-256 **реальных байтов** соответствующего файла, а примерные нативные ID — значениями квитанций.

```markdown
# T-001 · Черновик плана

Задача владельца: описать локальную проверку. Область — docs/check.md. Редакция 1, статус draft. Решение владельца ожидается.

| ID пункта | Результат | Критерий приёмки | Зависит от | Риск | Статус | Вердикт |
| --- | --- | --- | --- | --- | --- | --- |
| A | Инструкция | В docs/check.md есть команда git status. | — | Опечатка в команде. | draft | — |
```

Сохраняй JSON как UTF-8 без BOM. Сначала создай каталоги plans, specs и reports внутри `.harness-orca`. Для каждой редакции выбери новые имена, старые материалы сохраняй. Подготовь манифест перед рассылкой:

```powershell
$plan = '.harness-orca/plans/T-001.r1.md'
$manifest = '.harness-orca/plans/T-001.r1.json'
$sha = (Get-FileHash -LiteralPath $plan -Algorithm SHA256).Hash.ToLowerInvariant()
$binding = @{plan_id='T-001'; revision=1; plan_sha256=$sha}
[IO.File]::WriteAllText((Join-Path $PWD $manifest), ($binding | ConvertTo-Json))
$argsPlan = @('--orca',$orca,'--run',$run,'--plan',$plan,'--manifest',$manifest)
py -3 -B scripts/planning_transition.py review @argsPlan
if ($LASTEXITCODE -ne 0) { throw 'Исправь вход по reason до рассылки' }
```

review проверяет привязку, строки таблицы, непустые поля, уникальность ID, разрешимость зависимостей и отсутствие циклов. Состояние меняй в отдельной сводке по ключу (план, редакция, SHA-256, пункт). Смена BOM, окончаний строк или последнего перевода строки меняет снимок.

## 3. Одна нативная рецензия на пункт

Для примера запиши в `.harness-orca/specs/T-001.r1.A.json` следующий объект. Подставь согласованный base SHA. Поля item дословно соответствуют строке, пустой слот вердикта парсер представляет как null. Поля card определяют границы будущего исполнения по [шаблону карточки](../../../templates/task-card.yaml).

```json
{
  "role":"planning-verifier","plan_id":"T-001","revision":1,"plan_sha256":"44ea034b7299fce0af3300847bfa2bce711f8bd51d8274c460d218b3561a0e13",
  "plan_path":".harness-orca/plans/T-001.r1.md","item_id":"A",
  "item":{"outcome":"Инструкция","criterion":"В docs/check.md есть команда git status.","dependencies":[],"risk":"Опечатка в команде.","status":"draft","verdict":null},
  "report_path":".harness-orca/reports/T-001.r1.A.json",
  "card":{"base_sha":"028a2dc62211da9071071fe1ca981a589e076532","spec_revision":"0.1.0","risk_tier":"T2","rework_limit":3,"allowed_write_paths":["docs/check.md"],"forbidden_paths":["SPEC.md"],"governing_requirements":["Текст задачи владельца, пункт A"],"verification":[{"command":"rg -F 'git status' docs/check.md","expect":"exit 0"}]},
  "instructions":"Прочитай весь снимок и проверь стыки. Запиши только свой JSON по skills/harness-orca/templates/planning-verdict.schema.json. Отправь worker_done с report-path и SHA-256 файла отдельной строкой body."
}
```

Для одного пункта создай Task командой из цикла ниже и после проверки его ID выполни один worker-start. Для параллельной рецензии подготовь две спецификации A и B одного снимка. Из терминала координатора с проверенным `$run` и выбранным локальным `$agent` выполни весь блок один раз. Запиши путь `$dir` в status.md. Нативный пример запуска доступен через `orca skills get orchestration --reference references/parallel-start.md`.

```powershell
if ($run -notmatch '^run_[a-zA-Z0-9]+$' -or $agent -notmatch '^[a-zA-Z0-9_-]+$') { throw 'Проверь Run и агента' }
$specs = [ordered]@{ A = '.harness-orca/specs/T-001.r1.A.json'; B = '.harness-orca/specs/T-001.r1.B.json' }
foreach ($path in $specs.Values) {
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Нет спецификации $path" }
}
$dir = (New-Item -ItemType Directory -Path ".harness-orca/reports/start-$([guid]::NewGuid())" -ErrorAction Stop).FullName
$tasks = [ordered]@{}
foreach ($item in $specs.Keys) {
    $file = Join-Path $dir "$item.create"
    & $orca orchestration task-create --environment local --run $run --spec-file $specs[$item] --task-title "T-001 r1 $item planning review" --json > "$file.out" 2> "$file.err"
    $code = $LASTEXITCODE
    Set-Content "$file.exit" $code
    $receipt = Get-Content "$file.out" -Raw | ConvertFrom-Json -ErrorAction Stop
    $id = $receipt.result.taskId
    if ($code -ne 0 -or $receipt.ok -isnot [bool] -or !$receipt.ok -or $receipt.result.status -cne 'ready' -or
        $id -isnot [string] -or $id -cnotmatch '^task_[a-zA-Z0-9]+$' -or $tasks.Values -contains $id) { throw "Сверь task-create $item в $dir" }
    $tasks[$item] = $id
}
# Краткая квитанция task-create не содержит Run.
& $orca orchestration task-list --environment local --run $run --json --full > "$dir/tasks.json" 2> "$dir/tasks.err"
if ($LASTEXITCODE -ne 0) { throw "Сверь task-list в $dir" }
$list = Get-Content "$dir/tasks.json" -Raw | ConvertFrom-Json -ErrorAction Stop
if ($list.ok -isnot [bool] -or !$list.ok -or $list.result.runId -cne $run) { throw 'Проверь Run в task-list' }
foreach ($item in $tasks.Keys) {
    $rows = @($list.result.tasks | Where-Object { $_.task_title -ceq "T-001 r1 $item planning review" })
    if ($rows.Count -ne 1 -or $rows[0].id -cne $tasks[$item] -or $rows[0].run_id -cne $run -or
        $rows[0].status -cne 'ready') { throw "Сверь назначение $item в $dir" }
}
$starts = foreach ($item in $tasks.Keys) {
    $task = $tasks[$item]
    $p = Start-Process -FilePath $orca -WindowStyle Hidden -PassThru -WorkingDirectory $PWD.Path `
        -ArgumentList "orchestration worker-start --environment local --run $run --task $task --worktree current --agent $agent --json --full" `
        -RedirectStandardOutput "$dir/$item.out" -RedirectStandardError "$dir/$item.err" -ErrorAction Stop
    $null = $p.Handle
    [pscustomobject]@{ Item=$item; Task=$task; Process=$p }
}
$uncertain = @()
$bindings = foreach ($s in $starts) {
    $file = Join-Path $dir $s.Item
    try {
        $s.Process.WaitForExit()
        $code = $s.Process.ExitCode
        Set-Content "$file.exit" $code
        $receipt = Get-Content "$file.out" -Raw -Encoding UTF8 | ConvertFrom-Json -ErrorAction Stop
        if ($code -ne 0 -or $receipt.ok -ne $true -or !$receipt.result) { throw 'worker-start' }
        $raw = & $orca orchestration dispatch-show --environment local --task $s.Task --preamble --json --full
        $code = $LASTEXITCODE
        $raw | Set-Content "$file.dispatch.json" -Encoding UTF8
        $reply = $raw | ConvertFrom-Json -ErrorAction Stop
        $d = $reply.result.dispatch
        $session = "orca_session_id:$($d.assignee_orca_session_id)"
        if ($code -ne 0 -or !$reply.ok -or $d.task_id -ne $s.Task -or $d.run_id -ne $run -or
            !$d.id -or !$d.assignee_orca_session_id -or !$d.assignee_handle -or
            ($reply.result.preamble -split '\r?\n') -cnotcontains "Your Orca session ID is: $session") { throw 'dispatch-show' }
        [pscustomobject]@{ item=$s.Item; task_id=$d.task_id; dispatch_id=$d.id; session_id=$session; sender=$d.assignee_handle }
    } catch { $uncertain += $s.Item; Write-Warning "$($s.Item) $($_.Exception.Message)" }
}
if ($uncertain.Count -or @($bindings.session_id | Sort-Object -Unique).Count -ne 2 -or
    @($bindings.dispatch_id | Sort-Object -Unique).Count -ne 2) { throw "Проверь обе попытки в $dir" }
$bindings | ConvertTo-Json | Set-Content "$dir/bindings.json" -Encoding UTF8
```

Если исход task-create неясен, остановись до worker-start. Сохрани файлы *.create.* и request ID, перечитай task-list --run для исходного Run с --json --full. Сопоставь ID, заголовок, статус и полный spec с файлом каждого пункта. При единственном подтверждённом ready Task используй его ID в сверке и продолжи со стадии запуска. При отсутствии подтверждения проверь request-show по выданному ID и следуй нативной инструкции восстановления исходного запроса. При расхождении или нескольких совпадениях эскалируй; повтор всего блока может создать дубликаты. Новый task-create допустим только после подтверждения, что предыдущий запрос не создал Task и уже не выполняется.

При прерывании цикла стартов, неверном JSON или неполной квитанции сначала выполни `& $orca orchestration worker-list --environment local --json`. Прочти оба stdout/stderr, сопоставь task-list этого Run и dispatch-show по каждому исходному Task, затем request-show по выданному request ID. Следуй только recovery из ответа CLI. До однозначной сверки обоих назначений не повторяй старт и не заполняй манифест догадками.

Все рецензенты читают один снимок независимо от рёбер исполнения. У каждого свой Task, новая Session и текущий Dispatch. Сверь ID Dispatch с его Task и Run, ID Session из строки preamble с assignee_orca_session_id. Запиши также assignee_handle для проверки отправителя. Номер терминала не заменяет session_id. Исполнительному writer запрещено рецензировать тот же пункт. После рассылки заверши ход до пробуждения.

## 4. Сверить дайджест из квитанции рецензента и собрать сводку

Пример файла рецензента по [схеме вердикта](../templates/planning-verdict.schema.json):

```json
{
  "plan_id":"T-001","revision":1,"plan_sha256":"44ea034b7299fce0af3300847bfa2bce711f8bd51d8274c460d218b3561a0e13","item_id":"A",
  "run_id":"run_example","task_id":"task_A","session_id":"orca_session_id:exampleA","dispatch_id":"ctx_A",
  "verdict":"PASS","justification":"Критерий проверяется локальным поиском; предшественников нет.",
  "evidence":"Строка A называет docs/check.md и литерал git status; verification ищет этот литерал в том же файле."
}
```

Рецензент берёт собственные ID из preamble; после последней записи вычисляет хеш и добавляет отдельной строкой к трём предложениям итогового сообщения. Пример вызова из его сессии (значения переменных — из назначения):

```powershell
$digest = (Get-FileHash -LiteralPath $report -Algorithm SHA256).Hash.ToLowerInvariant()
$body = "Проверил пункт A. Сохранил вывод в отчёте. Ожидается сводка координатора." + [Environment]::NewLine + $digest
& $orca orchestration send --environment local --from $session --type worker_done --subject 'Рецензия A' --body $body --task-id $task --dispatch-id $dispatch --outcome succeeded --report-path $report
```

succeeded означает доставленную рецензию, включая обоснованный FORK. По пробуждении координатор сверяет назначения и квитанции:

```powershell
& $orca orchestration task-list --environment local --run $run --json --full
& $orca orchestration inbox --environment local --run $run --json --full
& $orca orchestration dispatch-show --environment local --task $task --preamble --json --full
```

В completed Task требуется результат worker_report/succeeded, reportedBy равен assignee_handle. По messageId найди worker_done текущего Dispatch этому Run от того же handle. Сверь body, reportPath, outcome и Task ID с квитанцией. Возьми report_sha256 из отдельной строки body и независимо пересчитай хеш доставленного файла. Только после совпадения дополни манифест. Полный пример перед open:

```json
{
  "plan_id":"T-001","revision":1,"plan_sha256":"44ea034b7299fce0af3300847bfa2bce711f8bd51d8274c460d218b3561a0e13",
  "assignments":{"A":{"task_id":"task_A","dispatch_id":"ctx_A","session_id":"orca_session_id:exampleA","report_path":".harness-orca/reports/T-001.r1.A.json","report_sha256":"3f8971d74571a515e2c9eedf13d5a57d66b11a11fb055f83ef7e10c38cd4928d"}}
}
```

Проверь содержательность evidence и совместимость всех выводов до open. В сводке покажи владельцу по каждому пункту зависимости, решение, обоснование, evidence и путь отчёта. draft → reviewing → reviewed только при действительном PASS; иначе оставь blocked с причиной.

- При FORK justification содержит минимум две разные альтернативы на отдельных строках и завершающий вопрос со знаком «?». Передай владельцу варианты, вопрос и последствия для зависимостей; владелец выбирает либо паркует.
- При NEED_INFO запроси конкретный недостающий факт у указанного источника. При BLOCKED сообщи препятствие и условие возобновления.
- Идентичный повтор доставки учитывай один раз. Устаревший Dispatch, неверный JSON, подмена файла или пропуск оставляют допуск закрытым. Допускается одна коррекция недействительного отчёта на пункт и редакцию; сохраняй историю. При разных вердиктах назначь независимого судью. При конфликте назначений или невозможности однозначно восстановить квитанцию остановись и сообщи владельцу.
- Любое изменение байтов требует новой редакции, файла, манифеста, хеша и решения владельца. Повторно рецензируй непрошедшие и затронутые пункты. Для неизменённого пункта учитывай два согласованных `PASS` либо арбитражный `PASS` одной прежней редакции в этом Run. Сохрани исходные квитанции и gate. Если меняется цель, критерий, область или зависимость, приостанови выдачу и сообщи влияние на начатые пункты до возобновления.

Для двух рецензий одного пункта задай в `assignments` объект `{"reviews":[<квитанция 1>,<квитанция 2>]}`. При переносе добавь `"source_plan":".harness-orca/plans/T-001.r1.md"` с путём к неизменённому исходному снимку. Переход проверяет обе исходные квитанции Orca и независимость сессий, совпадение карточек, отсутствие более поздней конфликтующей рецензии, а также неизменность шапки задачи, общего текста, строки пункта и транзитивных зависимостей. При переносе в плане должна сохраняться общая база исполнения.

При расхождении вердиктов передай судье тот же снимок, карточку и оба отчёта. Используй отдельные Task, Dispatch и сессию. В spec судьи используй те же поля привязки и `card`, что у рецензента, роль `planning-arbiter` и поле `reviews` с двумя объектами `{"task_id": "...", "report_sha256": "..."}` в порядке исходных квитанций манифеста. Судья объясняет решение по спорным замечаниям и доставляет свой JSON по той же схеме и с отдельным хешем в `worker_done`. Добавь его квитанцию в поле `arbiter` рядом с `reviews` в назначении пункта.

Проверенный вердикт судьи определяет допуск спорного пункта. При `PASS` пункт считается прошедшим и исходные оценки сохраняются в сводке вместе с решением судьи. Остальные вердикты судьи оставляют пункт закрытым.

Текст, относящийся только к одному пункту, размещай в разделе второго уровня `## Пункт A` с его фактическим ID. Общий текст и требования к нескольким пунктам размещай под отдельным общим заголовком. Без такой разметки текст вне таблицы учитывается как общий. В сводке нового гейта сохраняются исходные SHA, редакции и отчёты.

## 5. Решение по точной редакции

Для всех маршрутов выдачи, включая ручную выдачу и выдачу после W2, обязателен [допуск исполнительной карточки через Brief](../SKILL.md#допуск-исполнительной-карточки-через-brief). Перед выдачей оркестратор сверяет завершённый вызов и отчёт Brief с точными байтами карточки. При отсутствии подтверждения выдача останавливается до `issue` или `task-create`.

Если применим порядок [выдачи после утверждённой ревизии SPEC](#выдача-после-утверждённой-ревизии-spec), зафиксируй основания выдачи в карточках по этому порядку.
В остальных случаях открой нативный гейт по точной редакции.

Когда каждый пункт получил действительный PASS, вызови переход:

```powershell
py -3 -B scripts/planning_transition.py open @argsPlan
```

Только exit 0 и status ok разрешают продолжить. Переход читает нативные доказательства и создаёт либо восстанавливает planning-owner Task без worker и единственный gate. Он сам дописывает в манифест owner_task_id и gate_id. Сохрани их в status.md с ID Run, ревизией, хешем и состоянием awaiting_owner. Покажи владельцу сводку, оба ID и вопрос, содержащий номер редакции, SHA-256 плана и SHA-256 точного owner spec со сводкой и карточками. Передай ход владельцу.

### Запись решения владельца из чата

Владелец может ответить на показанный вопрос прямо в чате координатора.
Явное решение по точной редакции достаточно для записи гейта. Координатор
сам выполняет техническую запись в Orca под своим удостоверением.

1. Убедись, что решение пришло непосредственно от владельца в чате, где ему показали точный вопрос. Сверь проект, план, редакцию, SHA-256 снимка и owner spec, Run, Task и gate. Сохрани дословный ответ, сессию и ссылку или message ID при наличии. Цитата, сообщение агента и двусмысленный ответ не подтверждают решение.
2. В координаторской сессии сверь `run-current`, при необходимости восстанови привязку по шагу 1. Перечитай `gate-list --environment local --run $run --task $ownerTask --json --full`. При точном совпадении и `pending` выполни `gate-resolve --environment local --id $gate --resolution approve --json` для явного одобрения. Для явных `revise` и `park` передай соответствующее решение.
3. Сохрани результат команды и перечитай гейт. Зафиксируй `resolved`, точную резолюцию и связь с исходным сообщением владельца. Уже записанное совпадающее решение используй повторно. При отказе или неопределённом результате проверь исходную мутацию. Если Orca запрещает запись из роли координатора, передай точный технический блокер, сохрани решение владельца и оставь выдачу закрытой.

Утверждение плана и полномочие выдать карточки фиксируются по смыслу сообщения. Если владелец явно дал оба разрешения в одном ответе, сохрани обе цитаты из него. Поручение проверить готовность T2 допускает подготовку, а право запустить T2 должно следовать из полученного полномочия. `revise` возвращает к черновику, `park` останавливает текущую работу.

Автоматический `issue` по-прежнему требует удостоверенной нативной привязки владельца и resolver. Для решения, технически записанного координатором, используй ручную выдачу с исходным сообщением и квитанцией.

```powershell
py -3 -B scripts/planning_transition.py issue @argsPlan --brief $briefReceipts
```

Переход перепроверяет снимок, отчёты, назначения, owner Task, gate и квитанции Brief перед записью. На Orca 1.4.272 production issue закрыт даже после approve. Сохрани отказ и передай владельцу reason. Тестовый драйвер применяется только в fixtures.

### Квитанция Brief

Создай отдельный Task с JSON spec, где `role` равен `brief-compiler`, а `required_candidate` равен `sha` или `fingerprint` по утверждённому критерию приёмки. Brief повторяет этот формат кандидата в JSON результата при завершении Task через `worker_done`, например:

```json
{"card_sha256":"<sha256 точных байтов>","required_candidate":"sha","commit":{"mode":"separate","actor":"<исполнитель>","authority":"<ссылка или ID разрешения>","scope":"<границы локального коммита>"}}
```

`required_candidate` описывает выход для приёмки. Для `sha` укажи способ получения коммита (`existing`, `writer` или `separate`), исполнителя, основание и границы. Оркестратор сверяет указанное основание с действующим разрешением. Для `fingerprint` без коммита укажи `"commit":{"mode":"none"}`.

Файл квитанции содержит `task_id`, `dispatch_id` и `session_id` с префиксом `orca_session_id:`. Для `issue` передавай объект таких квитанций по ID пунктов плана. Хеш для `issue` вычисляется по каноническому JSON карточки из owner spec с сортировкой ключей, ASCII-экранированием и завершающим LF. Для `check-card` передавай одну квитанцию и хешируй точные байты исполнительного spec.

### Ручная выдача через нативный task-create

1. После отказа из-за отсутствия привязки resolver заново сверь текущий Run, owner Task, точный gate и его вопрос, resolved/approve, редакцию и SHA-256 байтов снимка. Проверь PASS и квитанции всех рецензентов как перед open. При изменении снимка вернись к рецензии и новому gate.
2. Сверь явное поручение владельца выдать конкретные проверенные пункты. Оно может быть в том же сообщении, где утверждена редакция. До создания сохрани в spec каждого пункта квитанцию гейта, исходное решение владельца при записи координатором и дословное поручение о выдаче с указателем на чат. Зафиксируй Run, owner Task, gate, план, редакцию, SHA-256, ID пункта, его PASS и зависимости. При неясности объёма, pending, revise, park или расхождении остановись.
3. Подготовь spec из проверенного item/card без изменения границ, критериев и риска. Перед каждым созданием сверь сохранённые квитанции и полный task-list исходного Run по ключу (Run, план, редакция, SHA-256, пункт). Единственный Task с совпадающим полным spec используй повторно. При конфликте остановись. При отсутствии Task и незавершённых запросов создай одну карточку командой `& $orca orchestration task-create --environment local --run $run --spec-file $specFile --task-title $title --json`, где $specFile и $title относятся к этому пункту. Сохрани stdout, stderr, код выхода и ID. Подтверди Task и spec в task-list. При обрыве сверь исходный запрос через request-show и восстанови его по шагу 3 выше (сверка task-create перед стартом). До устранения неопределённости повтор запрещён.
4. Создание карточки не запускает writer. Перед ручным `task-create` и запуском writer выполни `check-card` для точного spec исполнителя. Для каждого пункта примени условия зависимостей и полный цикл шага 6. Для team push требуется отдельное разрешение владельца на точные repo/SHA.

### Выдача после утверждённой ревизии SPEC

Координатор может выдать перекомпилированные карточки через нативный `task-create` после действительных PASS, если одновременно подтверждены:

- Поручение владельца начать реализацию исходного задания, с цитатой и идентификаторами сообщения и сессии.
- Одобрение владельцем точного дифа SPEC по W2, с хешем дифа и квитанцией решения.
- Сверка исходного и нового плана. Каждое изменение следует из поручения или одобренной SPEC. Цель, границы записи, риск, полномочия и другие материальные условия покрыты решениями владельца.

При новой материальной развилке запроси решение по ней. При отсутствии любого свидетельства применяй обычный допуск по точной редакции. Инвалидируй затронутые старые карточки и их допуски. Запиши в spec каждой новой карточки оба решения, ссылку на сверку планов, SHA-256 нового плана и карточки, квитанции PASS и зависимости. Выполни шаги 3–4 ручной выдачи для сверки существующих Task, безопасного повтора и допуска к запуску.

При выполнении этих условий повторный гейт плана не требуется. Если он уже открыт, сохрани его исходное состояние и зафиксируй переход на этот порядок в журнале. Явное решение владельца `park` или `revise` сохраняет силу. Этот порядок выдачи не подменяет приёмку кандидата и разрешения на публикацию и merge.

При exit 1 изучи reason отказа, при exit 2 — ошибку CLI/чтения/записи. Сохрани JSON и перечень cards: после частичной выдачи там могут быть прежние пути. Для неопределённого старта или мутации прочти worker-list, task-list, dispatch-show и gate-list по исходным ID. По ID исходного запроса используй request-show и только напечатанный CLI способ recovery. Сохрани маркеры намерения `.planning-*` рядом с манифестом. Повторный open сверяет существующий Task и gate; при двусмысленности остановись. Перед повторным issue сверь ключ (Run, план, редакция, хеш, пункт), байты уже выданных файлов и нативные Task. Конфликт эскалируй. Между последней проверкой и записью остаётся гонка, Orca не обеспечивает общей транзакции.

## 6. Передача карточек на исполнение

Если пункт требует новых или изменённых тестов, Brief до выдачи фиксирует
общий публичный контракт. Оркестратор запускает обе роли параллельно с
проверенной взаимной изоляцией чтения и фиксирует две квитанции запуска.
Первый совместный прогон выполняет Gate Checker после сдачи обоих результатов.

На хосте с поддерживаемой проверкой личности только успешный production issue выдаёт пути `task_cards/<ключ набора>/<хеш ID пункта>.yaml`. До запуска каждого writer заново сверь карточку и текущую редакцию. Для технической зависимости внутри одного утверждённого плана используй проверенную передачу локального SHA. Если план отдельно требует приёмку предшественника, нужны завершённый owner Task с результатом `owner accepted` и разрешённый владельцем gate `accept` для того же кандидата.

Для каждого допущенного пункта используй [обязательный цикл исполнения](../SKILL.md). Writer работает в отдельном чистом child-worktree от base SHA. Gate-checker проверяет команды карточки; независимый OpenCode verifier проверяет критерии на том же SHA или fingerprint с untracked-манифестом и хешем точного diff. Для T3 соблюдай также adversarial-проверку. Для полного кандидата и отдельно оговорённых точек приёмки создай owner Task и gate по R-21. До открытия и перед записью решения accept из чата требуются READY и exit 0 соответствующего preflight:

```powershell
py -3 -B scripts/acceptance_preflight.py open --orca $orca --run $run --owner $candidateOwner
py -3 -B scripts/acceptance_preflight.py accept --orca $orca --run $run --owner $candidateOwner --gate $candidateGate
```

Эти команды относятся к разным моментам исполнения. Только владелец принимает кандидат. При REWORK, BLOCKED или изменении кандидата удерживай допуск; новый кандидат проходит обе проверки, после исчерпания rework_limit эскалируй. После приёмки освободи Dispatch, при park сохрани worktree и отчёты. Merge и публикация остаются отдельными действиями владельца с действующим разрешением для точных repo/SHA.

### Передача локального SHA

Оркестратор передаёт SHA предшественника зависимому пункту без промежуточного owner gate, если оба пункта входят в один утверждённый план, зависимость явная и переход укладывается в согласованные требования, границы, риск и полномочия. Дополнительное решение владельца требуется только по материальной развилке или по прямо утверждённому условию приёмки. Не подменяй такой гейт технической передачей.

Оркестратор сверяет обязательные PASS текущей попытки на точном SHA, создаёт отдельное чистое рабочее дерево B от этого SHA и привязывает исполнительную карточку B к нему как `base_sha`. Перед dispatch B выполни из корня worktree A:

```powershell
py -3 -B $preflight handoff --orca $orca --run $run --sha $shaA --next-worktree $worktreeB --gate-task $gateTaskA --verify-task $verifyTaskA --risk $riskA
```

Для T3 добавь `--adversarial-task <task>` с отчётом `ROLE: adversarial-verifier` и `VERDICT: PASS` на том же SHA. Риск возьми из утверждённой карточки A. Сохрани в карточке B или журнале Run редакцию и хеш плана, идентификаторы A и B, SHA, Task и отчёты проверок и выход preflight. Запускай B только при READY и exit 0. Повторно проверь изменившийся SHA и все затронутые свидетельства перед передачей. Приёмку полного кандидата предъяви владельцу после завершения доставки.

## Контрольный сценарий в отдельном scratch Run

Демонстрацию проводи только по отдельному поручению в новом scratch Run и отдельном рабочем каталоге. В журнале зафиксируй пустой перечень файлов task_cards и пройди шаги 1–4 с двумя пунктами, независимыми рецензентами и их квитанциями. Выполни только open из шага 5. После exit 0 возьми owner Task и gate из обновлённого манифеста.

```powershell
$opened = Get-Content -Raw -Encoding UTF8 $manifest | ConvertFrom-Json
$ownerTask = $opened.owner_task_id
$gate = $opened.gate_id
& $orca orchestration task-list --environment local --run $run --json --full
& $orca orchestration gate-list --environment local --run $run --task $ownerTask --json --full
```

1. Сохрани оба ответа в журнале. Сверь Run, Task, ID gate и полный вопрос с редакцией, хешем и owner spec. Продолжай только с единственным совпадающим gate в состоянии pending.
2. До передачи владельцу выполни блок ниже с меткой pending. В журнале нужны exit 1, status denied, точный reason `current gate requires owner approve`, пустой массив cards и пустой список файлов. Проверь отсутствие исполнительных Dispatch по нативному списку задач и назначений. При любом расхождении остановись.

```powershell
$phase = Read-Host 'Метка проверки (pending или approved)'
$json = py -3 -B scripts/planning_transition.py issue @argsPlan --brief $briefReceipts
$exitCode = $LASTEXITCODE
$files = @(if (Test-Path task_cards) { Get-ChildItem task_cards -Recurse -File | Select-Object -ExpandProperty FullName })
[pscustomobject]@{ phase=$phase; exitCode=$exitCode; output=$json; files=$files } |
    ConvertTo-Json -Depth 4 -Compress | Add-Content .harness-orca/reports/scratch-issue.jsonl -Encoding UTF8
```

3. Передай точные ID и вопрос владельцу. После его ответа запиши решение по порядку «Запись решения владельца из чата». При revise или park демонстрация выдачи заканчивается.
4. В исходном терминале координатора сверь run-current, при необходимости выполни run-use и снова проверь run-current. Повтори gate-list из этого раздела, сохрани ответ. Только при прежних ID и вопросе, status resolved и resolution approve выполни тот же блок issue с меткой approved.
5. На этом хосте проверь exit 1, status denied, точный reason `installed Orca exposes no authenticated owner session and gate resolver binding`, cards [] и пустой список файлов. Сохрани повторный список задач и назначений и подтверди отсутствие исполнительных Dispatch на момент отказа. При другом результате зафиксируй расхождение и остановись. Дальше жди явного поручения владельца. При получении поручения примени раздел «Ручная выдача через нативный task-create» и доведи разрешённые пункты до owner gate.

Офлайн из корня checkout: `py -3 -B -m unittest discover -s scripts -p test_planning_transition.py`. Тесты отказа запускают настоящий переход с подставными JSON-ответами Orca. Случаи hypothetical_host подставляют удостоверенную пару только в тестовом драйвере и проверяют выдачу/восстановление в temp. Их PASS не подтверждает живую выдачу.
