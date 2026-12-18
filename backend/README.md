# Запуск backend

[Аудит и приёмка](AUDIT.md) · [50 диалогов и слепая оценка](AUDIT-EVALUATION.md) · [Предложения владельцам](AUDIT-PROPOSALS.md)

[Кэш поиска, контекст, аналитика диалогов и сравнение версий](PIVOT3.md)

Используйте Python 3.11+ (в Docker и CI используется 3.12). Проверенные версии
зависимостей закреплены в `backend/constraints.txt` и применяются при установке
через оба файла requirements. После обновления пакетов повторите тесты и сборку.

## Диагностика

- `GET /health/ready` проверяет в локальном режиме доступность двух карточек
  каталога. В Compose с реальной базой требуется заданный ключ GigaChat.
  В базовом деморежиме без ключа допустимо `chat_configured=false`.
  Проверка не расходует токены и не подтверждает действительность ключа.
- В `/docs` опубликован корневой `API-CONTRACT.json`. Запросы Swagger идут на
  текущий сервер. При переносе backend сохраняйте контракт в корне проекта.
- Один процесс обслуживает до четырёх ходов одновременно. Через 25 секунд
  ожидания очереди и обработки суммарно API возвращает 503. Неудачный ход
  не записывается в историю.
- Для диагностики используйте `docker compose -f backend/compose.yaml logs --tail 100 backend`
  из корня проекта. Если запускали с `-p`, укажите то же имя проекта. Журнал
  приложения содержит длительность в миллисекундах, причины отказа и повторов.
  Не передавайте содержимое .env, сообщения студентов и заголовки авторизации.

## Автоматические проверки

Из корня репозитория в виртуальном окружении запустите

```powershell
python -m pip install -r backend/requirements-test.txt
python -m pytest -q backend/tests catalog_rag/tests/test_backend.py
```

Для интеграционного теста нужен каталог `catalog_rag` из `dev`.
Тест создаёт временную SQLite-базу с вымышленными карточками.
Ответы GigaChat имитируются локально. Ключ, материалы кейса и запущенный сервер не нужны.

GitVerse дополнительно запускает Uvicorn и проверяет карточку через HTTP.
Конфигурация находится в `.gitverse/workflows/backend.yml`. Автоматической публикации приложения нет.

## Локальный запуск с RAG

Выполняйте команды из корня репозитория. После установки тестовых зависимостей
можно запустить API на http://127.0.0.1:8001/docs с временными данными.

```powershell
python -m catalog_rag --demo --db catalog_rag/.local/demo.sqlite3
python -m backend.local --db catalog_rag/.local/demo.sqlite3
```

Для работы с подготовленной базой и GigaChat укажите свои пути.
Ключ лежит в локальном файле в переменной `GIGACHAT_CREDENTIALS`.

```powershell
python -m backend.local --db catalog_rag/.local/catalog.sqlite3 --env-file backend/.env
```

Перед запуском выполняются тесты и загружается SQLite. При ошибке процесс завершится.
Для смены порта используйте `--port`. Остановка — Ctrl+C. Доступны пути
`/api/v1/chat` и `/api/v1/catalog/{item_id}`. Локальный адаптер UI в образ не входит.

## Docker Compose

Нужен запущенный Docker Engine с Linux-контейнерами и Compose v2.
Из корня проекта соберите образ и запустите API на свободном порту 8001.
Сборка запускает тесты. В образ входит только синтетический каталог.
Без ключа доступны документация и карточки. Для генерации требуется GigaChat.

```powershell
docker compose -f backend/compose.yaml up --build --wait
docker compose -f backend/compose.yaml down
```

Чтобы подключить существующие данные, укажите файлы на хосте. Сертификат и SQLite
монтируются только для чтения. Файл окружения передаётся при запуске.
Порт можно изменить через `BACKEND_PORT`. Не публикуйте вывод `docker compose config`
с реальными настройками. Для проверки используйте `config -q`.

```powershell
$env:LOCAL_CATALOG_DB = (Resolve-Path catalog_rag/.local/catalog.sqlite3).Path
$env:LOCAL_CA_FILE = (Resolve-Path backend/gigachat.pem).Path
$env:BACKEND_ENV_FILE = (Resolve-Path backend/.env).Path
docker compose -f backend/compose.yaml -f backend/compose.local.yaml up --build --wait
docker compose -f backend/compose.yaml -f backend/compose.local.yaml down
```

## Запуск Uvicorn напрямую

Из корня репозитория установите зависимости:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
```

Заполните `backend/.env` по образцу `backend/.env.example`. В `GIGACHAT_CREDENTIALS` укажите ключ авторизации без префикса Basic. Переменные процесса имеют приоритет. Не добавляйте ключ в историю команд, Git или чат. По умолчанию используются GIGACHAT_SCOPE=GIGACHAT_API_PERS и GIGACHAT_MODEL=GigaChat-3-Lightning. При необходимости задайте GIGACHAT_CA_BUNDLE с путём к доверенному CA bundle. Проверка TLS включена.

В шаблоне настроек для диалога выбрана Ultra, для модерации — Lightning.
Укажите доступные вашему аккаунту модели. Без `GIGACHAT_REVIEW_MODEL` проверку
выполняет основная модель. После изменения файла пересоздайте контейнер.

Команда `python -m backend.live_check` проверяет диалог с реальным GigaChat на синтетических данных и расходует токены. Она не запускается в CI.

```powershell
$env:CAREER_DEMO_MODE = '1'
.venv/Scripts/python -m uvicorn backend.main:app --port 8000 --no-access-log
```

Документация FastAPI доступна на http://127.0.0.1:8000/docs. Режим CAREER_DEMO_MODE=1 включает синтетический профиль partial-data-profile и временный каталог, если CAREER_CATALOG_MODULE отсутствует. Запрос к модели в этом режиме выполняется через GigaChat. Тестовые материалы открываются как локальные карточки прототипа.

- RAG реализует синхронные функции search_catalog(query, types, limit) и get_catalog_item(id). Задайте CAREER_CATALOG_MODULE именем импортируемого Python-модуля. Возвращайте словари или CatalogRecord из backend.catalog. Модуль должен поддерживать параллельное чтение. Вне демо при отсутствии модуля API возвращает provider_unavailable.
- Для UI задайте базовый адрес http://127.0.0.1:8000. По умолчанию разрешены localhost:5173 и 127.0.0.1:5173. Для других адресов укажите CAREER_UI_ORIGINS через запятую.
- Запускайте один worker. История последних 12 ходов и демо-профиль хранятся в памяти процесса. Сессии истекают после часа бездействия.
- Вводите обезличенный текст. Сервер убирает типовые контактные данные и помеченные идентификаторы. Эти правила не распознают произвольные имена и все возможные персональные сведения. API не принимает файлы с исходными анкетами или тестами.
