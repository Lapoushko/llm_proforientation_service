# Каталог в Pangolin DB

Требуется PostgreSQL-совместимый стенд с расширением [vector](https://platformv.sbertech.ru/docs/public/PSQ/8.3.0/common/documents/about/ai-functions.html)
в пути поиска и выделенной схемой career_rag. Администратор заранее создаёт схему
и подключает расширение. Публикующей роли нужны CREATE в схеме и права на изменение
таблицы. Для backend достаточно USAGE на схему и SELECT на career_rag.catalog.

Передайте CAREER_PANGOLIN_DSN через окружение процесса. Используйте выданные
администратором параметры PostgreSQL, включая sslmode=verify-full и sslrootcert.
Ключи и строки подключения не размещайте в репозитории.

1. Установите зависимости `python -m pip install -r catalog_rag/requirements-pangolin.txt`.
2. Подготовьте локальную базу и индекс по [инструкции GigaChat](GIGACHAT.md).
   Проверьте CAREER_CATALOG_DB и GIGACHAT_EMBEDDING_MODEL. Для демо используйте отдельный стенд.
3. Запустите `python -m catalog_rag.pangolin --publish`. Команда заменяет все строки
   career_rag.catalog одной транзакцией. Она использует готовые векторы без вызовов API.
4. Задайте параметры backend и запустите его с доступом на чтение.

```powershell
$env:CAREER_CATALOG_MODULE = 'catalog_rag'
$env:CAREER_CATALOG_STORAGE = 'pangolin'
python -m uvicorn backend.main:app --port 8000
```

В режиме pangolin используется GigaChat Embeddings. При старте поиска карточки читаются
из PostgreSQL в память, локальные SQLite и NPZ для backend не нужны. Поиск отбирает
текстовых кандидатов и вычисляет косинусную близость в БД оператором <=> для всего
снимка. Это точный перебор для небольшого каталога. После публикации перезапустите
backend. Несовпадение версии прерывает ранжирование. Для локального режима задайте
CAREER_CATALOG_STORAGE=sqlite и перезапустите процесс.

Проверка на стенде после публикации выполняется из того же окружения командой
`python -c "import catalog_rag as c; print(c.search_catalog('SQL', ['role'], 2))"`.
Запрос использует тарифицируемый API. Для локальных тестов достаточно
`python -m pytest -q catalog_rag/tests`.
