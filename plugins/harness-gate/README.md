# Одобрение командной публикации в Orca

Worker для Orca 1.4.272, host API 1.10, единственная capability `workspace:read`. Работает локально без сети и пакетов. Действующий Git pre-push варианта A остаётся первым слоем и проверяет refs, которые Git действительно отправляет.

| Точка | Покрытие |
| --- | --- |
| `terminal.send` | Основная точка проверки для программной отправки Orca, CLI или плагина в терминал Codex или OpenCode. Событие содержит terminalId, text, enter и inputKind. Одно событие может содержать несколько строк. `terminal.sendText` — метод отправки. |
| `agent.tool.before` | В локальном Orca-терминале Claude Code ждёт решения для `Bash` с объектом `input.command: string`. Для остальных агентов при доставке события журналируется observe. Поддерживаются также форма Bash-инструмента `bash` и схема Codex `exec_command` с `input.cmd: string`. SSH/WSL не доставляют эти агентные события. |

Ручной ввод и команды, разбитые между отправками, вне покрытия. Внутренние shell-инструменты Codex и OpenCode проходят вне `terminal.send`. Структурированный промпт Orca передаёт через `agent.prompt.before`. Проверки `agent.tool.before` для Codex и OpenCode подтверждают отсутствие вмешательства при доставке события.

Worker находит локальный путь по ID workspace или членству terminalId в `terminal.list` локальных рабочих пространств из `workspace.list`. При наличии обоих проверяет их соответствие. Требуется точное совпадение с корнем Git. Orca сообщает workspace, а не текущий каталог shell. Правила рассчитаны на команды из этого worktree. Ранее выполненные cd, изменение окружения и состояние ввода терминала недоступны. Журнал плагина содержит только allow, deny или observe.

### Распознаваемые команды

Разбираются буквальные слова, одинарные и двойные кавычки, комментарии с `#` в начале слова, разделители команд (перевод строки, `;`, `&&`, `||`, `|`, `&`), склейка строк через обратную косую черту или обратный апостроф. Команды вложенных интерпретаторов, heredoc, подстановка переменных, алиасы, скрипты, интерактивные редакторы, произвольный синтаксис shell и глобальные опции Git вне грамматики. Плагин никогда не запускает анализируемый текст.

- `git push [-u|-f] URL|remote refspec ...`. Прямой HTTP(S), SSH (включая порт и scp-форму), Git URL должен буквально указывать на github.com/data-satanism/repo. Для простого имени remote запрашивается `git remote get-url --push --all`. Несколько push URL при наличии командного блокируются. Неопределённое имя remote само по себе не устанавливает командный скоуп. Перенаправления транспорта и URL rewriting прямого адреса вне модели.
- Для каждого ref требуется собственный разрешённый полный ID. Поддерживаются HEAD, полный ID, refs/heads, refs/tags, однозначные короткие имена, явный source:destination и префикс force. Удаление, wildcard, неявный ref, --all, неоднозначный ref или расширение множества refs через конфигурацию followTags/mirror требуют отказа для установленного командного назначения. Удалённая старая вершина при delete без связи неизвестна.
- `gh pr create -R data-satanism/repo` проверяет вершину текущей локальной ветки. Detached HEAD и любой явный --head отклоняются: одноимённая удалённая ветка может указывать на другой commit. `gh pr merge` распознаёт -R, --repo и URL вида https://github.com/data-satanism/repo/pull/123. Для допуска нужен полный --match-head-commit и его маркер. Одна ссылка или номер SHA не подтверждают. Без явного командного адресата gh проходит.
- Поддерживаются раздельные значения и длинные опции с `=`, в том числе repo, head, base, title, body, match-head-commit, а также --fill, --draft, --merge, --squash, --rebase, --delete-branch. Значения title/body остаются данными. Для распознанного командного назначения неподдерживаемые модификаторы блокируют допуск.

Git вызывается отдельными argv через execFile с таймаутом 350 мс, ограничением вывода 64 КиБ, запретом транспорта и lazy fetch. Бюджет асинхронного решения 1200 мс. Ошибка проверки установленного командного назначения означает deny. Общий сбой worker или истечение внешнего дедлайна Orca имеет политику pass. Это ограничение действует также при остановленном плагине.

Маркер варианта A читается в каноническом корне worktree из `.harness-orca/approvals/push-<repo>-<sha>.granted`. Проверяются полный ненулевой SHA, точное имя, путь без перенаправлений, регулярный файл, UTF-8, календарное UTC-время и одна печатная причина длиной 1–160 символов без крайних пробелов. Локальный маркер не удостоверяет автора. Между решением и исполнением состояние worktree может измениться.

### Именованные проверки

| Наблюдаемое поведение | Проверка |
| --- | --- |
| Маркер допускает HEAD | `valid-marker` |
| Без маркера push отклоняется | `missing-marker` |
| Другой SHA отклоняется | `foreign-sha` |
| Полный refspec разрешается в исходную вершину | `explicit-ref` |
| Неодобренный ref блокирует набор | `multi-ref` |
| Удаление блокируется | `delete` |
| Неявный ref блокируется | `implicit-ref` |
| Неизвестный ref блокируется | `unknown-ref` |
| Одинаковые имена ветки и тега неоднозначны | `ambiguous-ref` |
| Несколько разных push URL блокируются | `mixed-pushurl` |
| Push URL задаёт назначение | `pushurl` |
| Личный origin проходит | `personal-origin` |
| Личный PR проходит | `personal-explicit` |
| Похожий host проходит | `exact-host` |
| Похожий owner проходит | `exact-owner` |
| Цитируемый текст проходит | `quoted-prose` |
| Вторая строка проверяется | `multiline` |
| Продолжение строки и кавычки сохраняют назначение | `continued` |
| Create по текущей ветке с маркером проходит | `create-current` |
| Create без маркера отклоняется | `create-missing` |
| Чужой head отклоняется | `create-foreign` |
| Merge с одобренным ожидаемым SHA проходит | `merge-match` |
| PR URL без SHA блокируется | `merge-url` |
| Сокращённый SHA блокируется | `merge-short` |
| Несуществующая дата блокируется | `bad-date` |
| Пустая причина блокируется | `bad-reason` |
| Связанный worktree имеет отдельный маркер | `foreign-worktree` |
| Неизвестный терминал блокирует явный team URL | `unknown-terminal` |
| Ошибка таймаута host блокирует явное назначение | `team-host-timeout` |
| Неразрешённый origin проходит | `unresolved-remote` |
| Claude получает русскую причину отказа | `claude-deny` |
| Codex продолжает работу с записью observe | `codex-observe` |
| OpenCode продолжает работу с записью observe | `opencode-observe` |
| Решение по маркеру для отправки driving в терминал codex | `terminal-codex-driving` |
| Решение по маркеру для отправки orchestration в терминал codex | `terminal-codex-orchestration` |
| Решение по маркеру для отправки launch в терминал codex | `terminal-codex-launch` |
| Решение по маркеру для отправки driving в терминал opencode | `terminal-opencode-driving` |
| Решение по маркеру для отправки orchestration в терминал opencode | `terminal-opencode-orchestration` |
| Решение по маркеру для отправки launch в терминал opencode | `terminal-opencode-launch` |
| Нестроковая команда игнорируется | `input-type` |
| Инструмент чтения не считается shell | `tool-type` |

### Локальная проверка

Из корня репозитория выполнить `orca plugin validate ./plugins/harness-gate --json` и `orca plugin test ./plugins/harness-gate`. SDK mountWorker запускает оба обработчика с mockHost. Репозитории и содержимое маркеров в тестах синтетические, в OS temp. Не требуется dev load.

После независимого PASS координатор повторяет validate и запрашивает `orca plugin dev load ./plugins/harness-gate` без --approve. Ожидается approval_required. Сохранить путь и выданную CLI команду с fingerprint для владельца. Если подтверждения не потребовалось, остановиться и сообщить владельцу. Загрузку с одобрением, установку и включение выполняет владелец. Решение принять код и PR отдельно от одобрения плагина.

После одобренной dev-загрузки владелец может проверить следующие события из Git Bash. CLI только вычисляет решение, команды из payload не исполняются.

```sh
orca plugin dev hook ./plugins/harness-gate terminal.send --data '{"terminalId":"t1","text":"git push https://github.com/data-satanism/demo HEAD","enter":true,"inputKind":"driving"}'
orca plugin dev hook ./plugins/harness-gate agent.tool.before --data '{"workspaceId":null,"agent":"claude","tool":"Bash","input":{"command":"gh pr merge https://github.com/data-satanism/demo/pull/7"}}'
orca plugin dev hook ./plugins/harness-gate terminal.send --data '{"terminalId":"t1","text":"echo ok","enter":true,"inputKind":"driving"}'
```

Для фиктивного t1 и отсутствующего workspace первые два ответа — deny с причиной «Публикация в командный репо требует одобрения владельца», третий — continue.
