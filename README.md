# CrowdWisdom

Минимальный веб-сервис для запуска нескольких независимых OpenCode-агентов, сбора их ответов и построения распределения голосов.

В архиве уже есть пример:

```text
Когда появится AGI?

1) 2027-2029
2) 2030-2035
3) 2035-2040
```

По умолчанию запускается 10 агентов на модели:

```text
llmproxy/minimax-m27
```

Каждый агент получает разную тональность:

1. Acceleration optimist
2. Deployment realist
3. Safety and regulation skeptic
4. Historical base-rate analyst
5. Hardware and compute bottleneck analyst
6. Agentic systems engineer
7. Economic and market-pressure analyst
8. Scientific breakthrough hunter
9. Benchmark skeptic
10. Contrarian median forecaster

## Важное изменение в 0.1.4

Раньше backend запускал агентов через `opencode run`. На некоторых версиях OpenCode это ломается ошибкой:

```text
Error: Session not found
```

В 0.1.4 режим по умолчанию изменен на:

```env
OPENCODE_RUNNER=server_api
```

Теперь backend обращается к OpenCode Web/Server API напрямую:

1. `POST /session` — создает отдельную OpenCode-сессию для агента.
2. `POST /session/:id/message` — отправляет prompt в эту сессию.
3. Сессии видны в OpenCode UI на `http://127.0.0.1:4096`.
4. В таблице результатов добавлен столбец `OpenCode session`.

Официальная документация OpenCode описывает `opencode serve`/`opencode web` как HTTP server с OpenAPI API, а также endpoints `/session` и `/session/:id/message`.

## Структура

```text
crowd-wisdom/
├── backend/                  # FastAPI backend
├── static/                   # Простая веб-страница
├── .opencode/agents/          # OpenCode agent markdown
├── examples/                 # Готовые payload-примеры
├── scripts/                  # Скрипты запуска
├── tests/                    # Минимальные тесты парсинга/агрегации
├── workspace/                # Временные директории агентов для legacy CLI mode
├── results/                  # JSON-экспорт запусков
├── opencode.json             # Конфиг OpenCode с llmproxy
├── .env.example              # Env с локальным gateway
└── requirements.txt
```

## Быстрый запуск на Windows

```bat
cd C:\crowd-wisdom
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Проверь `.env`:

```env
OPENCODE_RUNNER=server_api
OPENCODE_SERVER_MODE=web
OPENCODE_ATTACH_URL=http://127.0.0.1:4096
OPENCODE_LLM_PROXY_BASE_URL=http://192.168.0.15:4000/v1
OPENCODE_LLM_PROXY_API_KEY=sk-...
OPENCODE_MODEL=llmproxy/minimax-m27
OPENCODE_SMALL_MODEL=llmproxy/local-35b
```

Запусти OpenCode Web с правильным env:

```bat
scripts\start_opencode_web.bat
```

Вторым терминалом запусти CrowdWisdom:

```bat
scripts\run_app.bat
```

Открой:

```text
http://127.0.0.1:8088
```

OpenCode UI будет здесь:

```text
http://127.0.0.1:4096
```

## Быстрый запуск на Linux

```bash
cd crowd-wisdom
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
./scripts/start_opencode_web.sh
```

Во втором терминале:

```bash
./scripts/run_app.sh
```

Открой:

```text
http://127.0.0.1:8088
```

## Проверка gateway

Linux:

```bash
./scripts/test_gateway.sh
```

Windows PowerShell:

```powershell
$env:OPENCODE_LLM_PROXY_BASE_URL="http://192.168.0.15:4000/v1"
$env:OPENCODE_LLM_PROXY_API_KEY="sk-..."
curl.exe -s "$env:OPENCODE_LLM_PROXY_BASE_URL/models" -H "Authorization: Bearer $env:OPENCODE_LLM_PROXY_API_KEY"
```

## Если снова видно `/chat/completions cannot be parsed as a URL`

Это значит, что OpenCode Web/Server запущен без переменных:

```env
OPENCODE_LLM_PROXY_BASE_URL
OPENCODE_LLM_PROXY_API_KEY
OPENCODE_MODEL
OPENCODE_SMALL_MODEL
```

Останови старый OpenCode:

```bat
taskkill /F /IM opencode.exe
taskkill /F /IM node.exe
```

И запускай только так:

```bat
scripts\start_opencode_web.bat
```

В консоли должно быть видно:

```text
Starting OpenCode web
baseURL:  http://192.168.0.15:4000/v1
model:    llmproxy/minimax-m27
small:    llmproxy/local-35b
```

## Если видно `Session not found`

Проверь, что в `.env` стоит:

```env
OPENCODE_RUNNER=server_api
```

Не ставь `OPENCODE_RUNNER=cli`, пока не нужен legacy-режим. Ошибка `Session not found` относится именно к `opencode run`/lookup sessions в некоторых версиях OpenCode. Режим `server_api` обходит эту проблему и создает сессии через HTTP API.

## Проверка без OpenCode

Если нужно проверить только UI и backend:

```env
CROWD_USE_MOCK=true
```

Или включи `Mock-режим без OpenCode` в веб-форме.

## Запуск AGI-примера через API

С реальным OpenCode:

```bash
./scripts/run_agi_example.sh
```

С mock-режимом:

```bash
./scripts/run_mock_agi_example.sh
```

## Как работает запуск агента в server_api mode

Backend для каждого агента:

1. Генерирует уникальный prompt.
2. Создает OpenCode-сессию через `POST /session`.
3. Отправляет prompt через `POST /session/:id/message`.
4. Передает модель явно:

```json
{
  "model": {
    "providerID": "llmproxy",
    "modelID": "minimax-m27"
  }
}
```

5. Собирает текст ответа.
6. Ищет в ответе JSON агента.
7. Нормализует голос обратно к исходному варианту.

Ожидаемый JSON от агента:

```json
{
  "choice": "A",
  "confidence": 0.68,
  "reasoning": "Short explanation",
  "key_factors": ["factor 1", "factor 2", "factor 3"]
}
```

## Legacy CLI mode

Если очень нужно снова использовать `opencode run`, можно поставить:

```env
OPENCODE_RUNNER=cli
```

Но на Windows и некоторых версиях OpenCode этот режим может падать с:

```text
Error: Session not found
```

Поэтому для нормальной работы оставляй:

```env
OPENCODE_RUNNER=server_api
```

## Fix for `"/chat/completions" cannot be parsed as a URL`

This error means OpenCode started with an empty or unresolved provider `baseURL`. OpenCode then tries to call the relative path `/chat/completions` instead of the full gateway URL such as `http://192.168.0.15:4000/v1/chat/completions`.

Since v0.1.5 the start script creates a rendered runtime OpenCode project here:

```text
runtime/opencode-project/opencode.json
```

That file contains a literal `llmproxy.options.baseURL` and `apiKey`, not `{env:...}` placeholders. Start OpenCode only through:

```bat
scripts\start_opencode_web.bat
```

or on Linux:

```bash
./scripts/start_opencode_web.sh
```

The terminal must print:

```text
cwd:      ...\runtime\opencode-project
config:   ...\runtime\opencode-project\opencode.json
baseURL:  http://192.168.0.15:4000/v1
model:    llmproxy/minimax-m27
```

If the old error remains, fully stop the old OpenCode/Node process and start it again:

```bat
taskkill /F /IM opencode.exe
taskkill /F /IM node.exe
scripts\start_opencode_web.bat
```

## Quick diagnostics

Check the generated OpenCode config:

```bat
type runtime\opencode-project\opencode.json
```

The value must be literal:

```json
"baseURL": "http://192.168.0.15:4000/v1"
```

It must not be:

```json
"baseURL": "{env:OPENCODE_LLM_PROXY_BASE_URL}"
```

## Что добавлено в 0.1.6

Версия 0.1.6 рассчитана на запуск 10 или 100 агентов без ручной правки JSON:

- кнопка `10 агентов` — распределяет 10 агентов по 10 тональностям;
- кнопка `100 агентов` — распределяет 100 агентов по 10 тональностям;
- горячие клавиши в веб-интерфейсе:
  - `Alt+1` — пресет на 10 агентов;
  - `Alt+0` — пресет на 100 агентов;
- таблица параметров запуска для каждой тональности:
  - включена/выключена;
  - количество агентов;
  - `temperature`;
  - `top_p`;
  - текст тональности;
  - инструкция перспективы;
- для каждого агента создается отдельный динамический OpenCode-agent в `runtime/opencode-project/runs/...`;
- `temperature` и `top_p` записываются в frontmatter конкретного агента;
- JSON-экспорт теперь содержит параметры каждого агента: `temperature`, `top_p`, `seed`, `tone`, `instruction`.

Для 100 агентов рекомендуется начинать с:

```env
CROWD_MAX_AGENTS_COUNT=120
CROWD_AGENT_PARALLEL_LIMIT=6
CROWD_AGENT_TIMEOUT_SECONDS=1200
```

Если gateway держит нагрузку спокойно, можно поднять параллельность до 8–10:

```env
CROWD_AGENT_PARALLEL_LIMIT=10
```

Если появляются таймауты или ошибки провайдера, снизь:

```env
CROWD_AGENT_PARALLEL_LIMIT=3
```

Важно: `100 агентов` не означает 100 одновременных запросов. Backend запускает только `CROWD_AGENT_PARALLEL_LIMIT` агентов параллельно, остальные ждут в очереди.
