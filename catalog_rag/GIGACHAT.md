# GigaChat Embeddings для каталога

Локальный режим остаётся стандартным. Внешний режим включается явно.
Для разбора диалога backend использует свою модель GigaChat, а для векторов
каталога и запросов используется отдельная модель `Embeddings-2` или `Embeddings`.

## Запуск в PowerShell из корня проекта

Задайте `GIGACHAT_CREDENTIALS` через окружение процесса и укажите
`GIGACHAT_SCOPE` своего проекта (по умолчанию GIGACHAT_API_PERS).
Если требуется, задайте путь к доверенному CA bundle через `GIGACHAT_CA_BUNDLE`.
Проверка TLS включена. Не записывайте ключи в репозиторий.

```powershell
python -m pip install -r catalog_rag/requirements-gigachat.txt
$env:CAREER_CATALOG_DB = 'catalog_rag/.local/demo.sqlite3'
python -m catalog_rag --demo --db $env:CAREER_CATALOG_DB
$env:GIGACHAT_EMBEDDING_MODEL = 'Embeddings-2'
python -m catalog_rag.embedding_index --build
$env:CAREER_EMBEDDINGS_PROVIDER = 'gigachat'
$env:CAREER_CATALOG_MODULE = 'catalog_rag'
python -c "import catalog_rag as c; print(c.search_catalog('SQL', ['role'], 2))"
```

Команда --build отправляет названия, типы и описания карточек в тарифицируемый API.
Пример использует синтетические данные. Для рабочих данных предварительно
согласуйте передачу каталога и обезличенного текста диалога. В режиме gigachat
каждый поиск с текстовыми совпадениями отправляет запрос для вычисления вектора.
Backend отдельно ищет роли и материалы, поэтому возможны два вызова на реплику.

Индекс хранится рядом с SQLite в файле с суффиксом `.gigachat.npz`.
При смене модели или текстов повторите --build и перезапустите backend.
Повторная сборка неизменённого индекса пропускает вызовы API. Для принудительного
обновления переместите старый файл индекса. При отсутствии индекса, ошибке API или
несовпадении модели поиск сообщает об ошибке. Возврат к локальному режиму
выполняется через `$env:CAREER_EMBEDDINGS_PROVIDER = 'local'` и перезапуск.

## Граница интеграции с Pangolin

Интерфейс Embeddings предоставляет embed_documents и embed_query.
Текущий EmbeddingRanker использует точное косинусное сходство в NumPy на малом каталоге.
Для Pangolin потребуется реализация поиска по стабильным ID с той же моделью
и размерностью. Размерность определяется по ответу провайдера. Параметры БД
пока не заданы. В обоих режимах ранжируются только текстовые кандидаты.

Проверка без сети после установки pytest и зависимостей модуля выполняется командой
`python -m pytest -q catalog_rag/tests/test_embeddings.py`.

Официальная документация описывает [OAuth](https://developers.sber.ru/docs/ru/gigachat/api/reference/rest/post-token)
и [получение векторов](https://developers.sber.ru/docs/ru/gigachat/api/reference/rest/post-embeddings).
