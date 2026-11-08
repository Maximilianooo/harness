# Harness: локальный запуск ролей

Методика — в [main.md](main.md). Исполняемый первый адаптер —
[scripts/harness.py](scripts/harness.py). Python 3.11+, Git, Codex CLI;
зависимости: `python -m pip install -r requirements.txt`.

## Что реализовано

- `plan`: проверяет карточку, ревизию спеки, Git-состояние и показывает
  аргументы Codex. Не обращается к моделям и не создаёт run.
- `run`: отдельный `codex exec` на выбранной модели; контекст из tracked
  файлов на зафиксированных SHA, sandbox read-only, shell/apps/plugins/
  дочерние агенты отключены. Ответ — JSON, не свободный текст.
- `apply`: отдельно применяет предложенные implementation/test-worker
  изменения. Проверяет SHA, чистоту дерева, роль, allow/deny, обход путей,
  symlinks, дубликаты имён. Проверяет патч целиком до применения. Не
  коммитит, не мержит и не объявляет задачу принятой.
- `gates`: запускает **заданные оператором** сборку/тесты на временных
  копиях baseline и кандидата, проверяет полный diff на boundary, сохраняет
  логи и evidence для Luna. Команды не генерируются моделью.
- Уникальные каталоги результатов, process timeout/cancel, SHA/hashes,
  лимит параллельных процессов через leases; lock для применения патча.

Модели берутся из [model-routing.yaml](templates/model-routing.yaml).
Все роли возвращают результат через stdout/JSON. В этой версии у них нет
прямой записи в продуктовый checkout: это более узкий режим, чем целевая
матрица в [capabilities.yaml](templates/capabilities.yaml).

## Подготовка проекта

Нужен отдельный Git-проект с закоммиченными `SPEC.md`, `AGENTS.md` и чистым
деревом. В SPEC должна быть строка `**Revision:** ...`. Карточки, каталог
запусков и логи храните **вне** проверяемого репозитория. Перед запуском
создайте карточку по [шаблону](templates/task-card.yaml), задайте точные
`base_sha`, `spec_revision`, границы и `context_paths` для роли.

Test Worker получает только явно перечисленные `tests/`, `interfaces/`,
`contracts/`, `packages/contracts/`; реализацию и diff он не получает.
Спека и trusted AGENTS читаются с base SHA, остальные файлы — с candidate.
Большой контекст отклоняется; автоматического обрезания нет.

Пример команды PowerShell (замените пути своим проектом и карточкой):

```powershell
python D:\Repo\Harness\scripts\harness.py plan --repo D:\Repo\MyProject --task D:\Tasks\T-001.yaml --role orchestrator
```

Для фактического вызова смените `plan` на `run`. Команда `run` обращается
к провайдеру и расходует его квоту. OpenAI использует существующую
авторизацию Codex; пользовательский config не загружается и не меняется.
Системные managed policies продолжают действовать.

DeepSeek требует `DEEPSEEK_API_KEY` в окружении и `--deepseek-catalog`
с проверенным JSON-каталогом по
[инструкции провайдера](https://api-docs.deepseek.com/quick_start/agent_integrations/codex/).
Launcher проверяет наличие нужной модели и effort в каталоге. Ключ не
пишется в argv или metadata. Сам каталог и ключ эта версия не устанавливает.
Отдельная утилита установки профилей и готового каталога:
[`config/deepseek/README.md`](config/deepseek/README.md).

```powershell
python D:\Repo\Harness\scripts\harness.py run --repo D:\Repo\MyProject --task D:\Tasks\T-001.yaml --role implementation-worker --deepseek-catalog D:\Config\deepseek-models.json
```

По завершении выводится путь запуска. В нём `run.json`, `schema.json`,
`events.jsonl`, `stderr.log`, `response.json`. Exit-коды: `0 PASS`,
`1 REWORK`, `2 BLOCKED`, `3 OWNER_DECISION`, `4 ошибка запуска/формата`,
`124 timeout`, `130 отмена`. PASS воркера означает только предложение
изменений; это не acceptance и не разрешение merge.

Применение проверенного ответа — отдельный шаг:

```powershell
python D:\Repo\Harness\scripts\harness.py apply --repo D:\Repo\MyProject --task D:\Tasks\T-001.yaml --role implementation-worker --result D:\Runs\response.json
```

После применения нужно проверить diff и закоммитить кандидата через
владельца задачи; Git-коммиты launcher сам не делает. Новый SHA требует
новых гейтов и вердиктов. MVP поддерживает текстовые изменения с LF в конце
непустого файла, пустые файлы и удаления, но не rename/binary/mode changes.

## Сборка, тесты и Luna

Создайте JSON по [gate-commands.json](templates/gate-commands.json).
Каждая команда — массив argv; shell-строки не принимаются. Проверьте
команды перед запуском: тестируемый код исполняется на локальной машине.

```powershell
python D:\Repo\Harness\scripts\harness.py gates --repo D:\Repo\MyProject --task D:\Tasks\T-001.yaml --role gate-checker --checks D:\Tasks\checks.json
```

Полученный путь `evidence.json` передайте Luna:

```powershell
python D:\Repo\Harness\scripts\harness.py run --repo D:\Repo\MyProject --task D:\Tasks\T-001.yaml --role gate-checker --evidence D:\Runs\evidence.json
```

Luna может вернуть REWORK/BLOCKED, но не может повысить неуспешные
детерминированные гейты до PASS. Затем отдельно запускается `verifier`,
для T3 — `adversarial-verifier`, на том же SHA.

Временная копия сборки/тестов изолирует файлы репозитория, **не** сеть,
credentials или ОС. Для недоверенного тестируемого кода требуется внешний
контейнер/VM. Параметры sandbox агента не распространяются на `gates`.
Контекст агента ограничен переданными файлами; это не универсальная
гарантия скрытия файлов ОС от всех возможных managed-инструментов.

## Параллельность и оставшийся controller

Несколько `run` могут выполняться параллельно для независимых задач.
Используйте общий `--runs-dir` и одинаковый `--max-concurrent` (по умолчанию
4) для всех процессов. Зависимости, непересечение задач и отдельные
worktrees пока обеспечивает вызывающий Orchestrator/оператор. Автоматический
планировщик с проверкой зависимостей, recovery и merge ещё не реализован.
Orchestrator в этом адаптере возвращает план; launcher не исполняет его
автоматически. Leases после аварийного kill не удаляются автоматически:
сначала проверьте PID/состояние запуска, затем устраните stale lease.

Не меняйте checkout параллельно с apply. Lock координирует только
экземпляры launcher, а не сторонние Git-процессы.

## Git-хуки

Установите **все три** файла из `templates/hooks/` в один hooks-каталог:
`pre-commit`, `pre-push`, `hook_policy.py`. Если Python не в PATH, задайте
`HARNESS_PYTHON` полным путём. Нужен PyYAML. На Unix дайте shell-файлам
право исполнения.

Pre-commit проверяет staged-содержимое: секретные пути, известные форматы
ключей, несовместимые YAML-флаги, контракт без SPEC, module-level imports.
Это ограниченный сканер, а не полная DLP-проверка. Удаление секретного
файла не блокируется; историческую утечку этим не устранить.
Pre-push проверяет новые коммиты **отправляемых refs**, включая историю
файлов, удалённых позже. Посторонняя локальная ветка push не блокирует.
После проверки выполняет пример smoke `python -m pytest tests/test_smoke.py`:
адаптируйте эту команду под проект и установите его тестовые зависимости.
Отсутствующая зависимость/ошибка Git/парсинга блокирует операцию.

## Локальная проверка реализации

```powershell
python -m unittest discover -s tests -v
```

Тесты создают временные Git-проекты и подставной процесс Codex; API не
вызывают. Фактический доступ к моделям, совместимость DeepSeek response
schema и работа native sandbox требуют отдельного live smoke.
08.11.2026 в этой Windows-среде подтверждены live smoke обоих профилей DeepSeek
и фактические вызовы ролей OpenAI/DeepSeek через bundled Codex CLI. Доступ к
пользовательской авторизации и переменной ключа потребовал запуска контроллера
в пользовательском контексте вне ограниченной среды инструментов.
Настройки домашнего каталога и основную пользовательскую конфигурацию адаптер не меняет.

Первый предметный прогон на исследовании CriticalMAAS завершился успешными
тестами и вердиктами Luna/Verifier на одном SHA. Переходы между стадиями
выполнял внешний контроллер; общий автоматический планировщик не реализован.
Материалы исследования, результаты запусков и временные контроллеры испытания
хранятся локально и в состав переносимого харнесса не входят.
