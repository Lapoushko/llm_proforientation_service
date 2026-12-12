# Запуск backend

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

## Локальный запуск

Из корня репозитория установите зависимости:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
```

Установите GIGACHAT_CREDENTIALS в локальном окружении из ключа авторизации GigaChat API. Не добавляйте ключ в историю команд, Git или чат. По умолчанию используются GIGACHAT_SCOPE=GIGACHAT_API_PERS и GIGACHAT_MODEL=GigaChat. При необходимости задайте GIGACHAT_CA_BUNDLE с путём к доверенному CA bundle. Проверка TLS включена.

```powershell
$env:CAREER_DEMO_MODE = '1'
.venv/Scripts/python -m uvicorn backend.main:app --port 8000
```

Документация FastAPI доступна на http://127.0.0.1:8000/docs. Режим CAREER_DEMO_MODE=1 включает синтетический профиль partial-data-profile и временный каталог, если CAREER_CATALOG_MODULE отсутствует. Запрос к модели в этом режиме выполняется через GigaChat. Тестовые материалы открываются как локальные карточки прототипа.

- RAG реализует синхронные функции search_catalog(query, types, limit) и get_catalog_item(id). Задайте CAREER_CATALOG_MODULE именем импортируемого Python-модуля. Возвращайте словари или CatalogRecord из backend.catalog. Модуль должен поддерживать параллельное чтение. Вне демо при отсутствии модуля API возвращает provider_unavailable.
- Для UI задайте базовый адрес http://127.0.0.1:8000. По умолчанию разрешены localhost:5173 и 127.0.0.1:5173. Для других адресов укажите CAREER_UI_ORIGINS через запятую.
- Запускайте один worker. История последних 12 ходов и демо-профиль хранятся в памяти процесса. Сессии истекают после часа бездействия.
- Вводите обезличенный текст. Сервер убирает типовые контактные данные и помеченные идентификаторы. Эти правила не распознают произвольные имена и все возможные персональные сведения. API не принимает файлы с исходными анкетами или тестами.
