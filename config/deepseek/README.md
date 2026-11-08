# DeepSeek в Codex

Отдельные пользовательские профили, без изменения `~/.codex/config.toml`:

- `harness-deepseek-flash`: `deepseek-flash`, reasoning high.
- `harness-deepseek-pro`: `deepseek-v4-pro`, reasoning high.

Каталог моделей адаптирован по [официальной инструкции DeepSeek](https://api-docs.deepseek.com/quick_start/agent_integrations/codex/).
Инструкции моделей собственные, без чужих стартовых промптов. Декларация
модели в каталоге не доказывает, какая версия реально обслуживает запрос.

Посмотреть план установки:

```powershell
python D:\Repo\Harness\scripts\configure_deepseek.py --target "$env:USERPROFILE\.codex"
```

Установить три подготовленных файла:

```powershell
python D:\Repo\Harness\scripts\configure_deepseek.py --target "$env:USERPROFILE\.codex" --install
```

Затем из обычного PowerShell выполните минимальный вызов Flash:

```powershell
& D:\Repo\Harness\scripts\start-deepseek.ps1 -Model flash -Smoke
```

Если переменная `DEEPSEEK_API_KEY` не задана, скрипт запросит ключ скрыто.
Создать ключ можно в [DeepSeek Platform](https://platform.deepseek.com/).
Ключ остаётся в окружении текущего PowerShell и его дочерних процессов,
не записывается в config, проект или историю команд. Не присылайте ключ
в чат. Для роли launcher используйте этот же терминал или отдельно
настройте передачу переменной тому процессу, из которого запускается Codex.

Для Pro замените `-Model flash` на `-Model pro`. Ожидаемый ответ каждого
smoke-вызова: `DEEPSEEK_OK`. Вызовы расходуют квоту DeepSeek.
Для интерактивной сессии уберите `-Smoke`.
Скрипт ищет CLI сначала в PATH, затем в установке Codex Desktop.
Проверка без ключа и API: `start-deepseek.ps1 -CheckInstallation`.
Для нестандартной установки передайте `-CodexPath C:/path/to/codex.exe`.

Эквивалентные команды при уже заданном ключе:

```powershell
codex --profile harness-deepseek-flash
```

```powershell
codex --profile harness-deepseek-pro
```

Launcher ролей получает каталог через:
`--deepseek-catalog "$env:USERPROFILE/.codex/harness-deepseek/models.json"`
(PowerShell).
Полный порядок — в корневом `README.md`.

Установка проверяет JSON и TOML локально и сохраняет резервные копии
заменяемых файлов этих профилей. Подключение к API считается проверенным
только после успешного smoke. `debug models --bundled` всегда показывает
bundled-модели и не проверяет custom catalog.

2026-11-08: установленные Flash и Pro профили успешно прошли
`codex --profile <profile> debug prompt-input` в Codex
`0.167.0-alpha.3.2` (exit 0 у обоих). Добавлено обязательное для этой
версии поле `experimental_supported_tools`. После проверки конфигурации
пользователь подтвердил успешный API smoke обоих профилей; в первом локальном
предметном испытании Flash и Pro также вернули валидные ответы на реальные
вызовы ролей через `codex exec`.
