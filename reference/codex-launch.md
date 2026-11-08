# Запуск ролей в Codex: аудит 2026-11-08

> Ниже — исторический снимок до реализации. После аудита исправлены хуки
> и добавлен первый frozen-context launcher `scripts/harness.py`.
> Текущий интерфейс, проверки и ограничения — в [README.md](../README.md).
> Автоматический controller по-прежнему не реализован.

## Текущее состояние

Проверен локальный `codex-cli 0.167.0-alpha.3.2`.
`codex exec --help` подтверждает `--model`, `--config`, `--sandbox`,
`--cd`, `--json`, `--output-last-message`, `--output-schema`, `--profile`.
`codex debug models --bundled` содержит GPT-6 Sol, GPT-6 Luna,
GPT-6.1 Sol и GPT-6 Astra с reasoning high. Это проверка каталога клиента,
не доказательство доступа аккаунта к API.

В каталоге есть два исполняемых шаблона: `templates/hooks/pre-commit`
и `templates/hooks/pre-push`. Launcher, controller, компилятор карточек,
применение capabilities и конфигурация custom agents отсутствуют.
Упоминания `--rework-of`, `--finding-file`, `--task --sha --base` в
документах описывают будущий интерфейс; таких программ здесь нет.
`model-routing.yaml` и `capabilities.yaml` Codex автоматически не читает.

## Проверка хуков

Оба хука прошли `sh -n`. Поведенческие проверки выполнялись во временных
Git-репозиториях, без установки хуков в пользовательские проекты.

| Сценарий | Фактический exit | Оценка |
|---|---|---|
| Добавить `import torch` в `src/app.py` | 0 | Ошибка: запрет не срабатывает |
| Изменить контракт и AGENTS, без SPEC | 0 | Ошибка: SPEC обязателен |
| Опасный staged-конфиг, безопасная рабочая копия | 0 | Ошибка: читается рабочее дерево |
| Безопасный staged-конфиг, опасная рабочая копия | 1 | Ошибка: ложный запрет |
| Опасный `configs/a b.yaml` | 0 | Ошибка: xargs разбивает имя |
| Добавить `app/.env` | 0 | Ошибка: вложенный .env пропущен |
| Добавить корневой `.env` | 1 | Контроль пройден |
| Изменить контракт без SPEC и AGENTS | 1 | Контроль пройден |
| Обычная правка `src/app.py` | 0 | Контроль пройден |
| `sessions/` только в другой локальной ветке | 1 | Соответствует нынешнему правилу git log --all; блокирует и чистый push |

Итого: 10 сценариев, 6 несоответствий ожидаемому поведению. Smoke pytest
в pre-push не запускался: выбранный сценарий остановлен предыдущим гейтом.
Кроме того, ранее воспроизведён fail-open pre-commit при отсутствующем grep:
ошибка команды маскируется `|| true`, хук возвращает 0.
Сканер проверяет имена, а не секреты внутри произвольных исходников.
В этом аудите хуки не исправлялись.

## Как вызывать роли

Рекомендуемый первый адаптер — отдельный процесс `codex exec` на роль.
Он позволяет выбрать провайдера и sandbox для каждого запуска, передать
только нужный контекст и сохранить stdout JSONL и финальный артефакт.

| Роль | Provider / model | Effort | Рабочая область |
|---|---|---|---|
| Orchestrator | openai / gpt-6-sol | high | управление задачами; без продуктового кода |
| Brief | deepseek / deepseek-flash | high | подготовленный контекст; карточку сохраняет controller |
| Explorer | deepseek / deepseek-flash | low | подготовленное дерево для чтения |
| Implementation Worker | deepseek / deepseek-v4-pro | high | изолированный workspace задачи |
| Test Worker | openai / gpt-6.1-sol | medium; T3 high | интерфейсы и тесты без реализации |
| Gate Checker | openai / gpt-6-luna | high | кандидат и логи для чтения; без исправлений |
| Verifier | openai / gpt-6.1-sol | high | trusted-спека, полный diff, тесты, evidence для чтения |
| Adversarial Verifier | openai / gpt-6-astra | high | отдельная read-only проверка T3 |

Схема аргументов, которую должен собирать launcher (не готовый launcher):

```text
codex exec --cd <prepared-workspace> --model <model-id>
  --config model_provider=<provider-id>
  --config model_reasoning_effort=<effort>
  --sandbox <read-only|workspace-write>
  --json --output-last-message <controller-owned-output> -
```

Prompt подаётся через stdin; аргументы передаются списком без shell eval.
В prompt входят роль, карточка, trusted-правила и SHA. `--output-last-message`
сохраняет ответ на стороне CLI: модели не нужен write-инструмент для отчёта.
Controller валидирует формат, SHA и результат; exit 0 процесса Codex сам
по себе не означает PASS задачи. Отчёты разных запусков не перезаписываются.

## Почему одного custom agent TOML недостаточно

Custom agents задаются в `.codex/agents/*.toml` с `name`, `description`,
`developer_instructions`, `model`, `model_reasoning_effort`. Они наследуют
провайдера, sandbox, approvals и MCP родителя. Поля `model_provider` и
`sandbox_mode` в файле роли их не переопределяют.

Поэтому DeepSeek-роли нельзя подключить к OpenAI-родителю одной сменой
`model`. Нужен отдельный процесс с провайдером DeepSeek либо отдельно
реализованный gateway. Для OpenAI-ролей native subagents возможны, но
при workspace-write родителя инструкция «ничего не править» не создаёт
read-only sandbox. Первый адаптер должен использовать отдельные процессы
и для проверяющих.

## DeepSeek

Провайдер настраивается через пользовательский config/profile или
CLI overrides: `base_url = "https://api.deepseek.com/"`,
`wire_api = "responses"`, `env_key = "DEEPSEEK_API_KEY"`.
Ключ не хранится в репозитории и не передаётся как аргумент команды.
Также нужен совместимый custom model catalog по документации DeepSeek;
в bundled-каталоге локального Codex этих двух моделей нет.

Project-local `.codex/config.toml` не может переопределить `model_provider`
и `model_providers`. В текущем Codex профиль — отдельный пользовательский
`<name>.config.toml`, не `[profiles.<name>]`. Автоустановщик DeepSeek меняет
глобальные defaults, поэтому его нельзя считать настройкой только одной роли.
Перед запуском фиксируется фактическая версия модели, если API её сообщает.

## Ограничения прав и параллелизм

`workspace-write` разрешает запись шире `allowed_write_paths` карточки.
YAML deny/allow не исполняется сам. Нужен адаптер с ограниченными
инструментами либо внешняя filesystem-изоляция; diff-проверка после запуска
не заменяет предотвращение запрещённой записи. У Test Worker нужна также
изоляция чтения, иначе он сможет прочитать реализацию.

Gate Checker запускается read-only. Если сборка/тесты пишут файлы, controller
запускает заранее определённые команды в отдельной изолированной копии,
сохраняет логи и передаёт их Luna. Альтернатива — отдельный проверенный
инструмент test runner с временными writable-директориями. Выдача Luna
общего workspace-write не выполняет требование «ничего не правит».
Read-only-файлы не исключают side effects сети и процессов тестируемого кода.

Orchestrator может вести независимые процессы параллельно: отдельные
worktrees, непересекающиеся границы, закрытые зависимости, отсутствие
общих конфликтных контрактов и ресурсов. Лимит native subagents не
ограничивает внешние процессы: launcher/controller обязан учитывать их
отдельным общим семафором. Merge сериализуется.

## Что требуется до рабочего запуска

1. Исправить хуки и закрепить воспроизведённые отказы regression-тестами.
2. Реализовать launcher: выбор модели/провайдера, stdin, timeout, логи,
   схема выхода, отмена, уникальные артефакты, без тихого fallback.
3. Реализовать выдачу прав, подготовку контекста и изоляцию ролей.
4. Добавить controller: зависимости, leases, бюджеты, same-SHA и recovery.
5. Проверить provider/auth/model catalog и выполнить минимальный smoke
   каждой модели в тестовом проекте; затем полный цикл одной задачи.

В рамках аудита выполнены только локальные проверки. API моделей не
вызывались; глобальные настройки Codex и авторизация не менялись.

## Источники

- [OpenAI Docs: Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)
- [OpenAI Docs: Advanced Configuration](https://learn.chatgpt.com/docs/config-file/config-advanced)
- [DeepSeek: Integrate with Codex](https://api-docs.deepseek.com/quick_start/agent_integrations/codex/)
