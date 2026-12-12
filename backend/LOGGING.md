# Диагностика API

Приложение пишет по одному JSON-объекту в stdout на событие. Сообщения запуска Uvicorn идут отдельно в stderr. Для ручного запуска Uvicorn используйте --no-access-log, иначе сервер дополнительно напечатает IP и URL. backend.local уже отключает этот журнал.

## Просмотр на сервере

После входа по SSH выполните в Bash

```bash
container="puls-dev-$(sudo cat /var/lib/puls-cd/current)"
sudo docker logs --tail 50 --follow "$container"
```

Скопируйте X-Request-ID из заголовков ответа API и подставьте его вместо REQUEST_ID для просмотра одного запроса.

```bash
sudo docker logs --since 1h "$container" 2>&1 | grep -F 'REQUEST_ID'
sudo docker logs --since 1h "$container" 2>&1 | grep -E '"level":"(WARNING|ERROR)"'
```

Локальный запуск через Compose из корня проекта

```bash
docker compose -f backend/compose.yaml logs -f --tail 50 backend
```

## Что означают записи

- http.request — итоговый HTTP-код, метод, шаблон маршрута и длительность до завершения отправки в мс. Успешные проверки /health/ready видны только на DEBUG. 499 обозначает отмену обработки.
- chat.turn — результат и время хода, включая ожидание очереди. chat.failure — причина сбоя и при наличии этап. chat.retry — повтор после неверного формата решения.
- rag.search — число найденных ролей и материалов, время поиска. catalog.failure — ошибки чтения или проверки карточек.
- gigachat.response — этап decision или review, номер попытки, код провайдера и время HTTP-запроса. gigachat.retry и gigachat.failure — повтор авторизации и ошибки.
- metrics.write_failed, calendar.feed_unavailable — ошибки хранилища и расписания.
- http.exception — класс исключения и модуль со строкой без текста исключения и локальных переменных. Время в UTC. Для событий вне запроса request_id равен null.

Уровень CAREER_LOG_LEVEL задаётся при запуске. Поддерживаются DEBUG, INFO по умолчанию, WARNING и ERROR. Приложение генерирует случайный request_id заново для каждого HTTP-запроса. Это не идентификатор пользователя или беседы. Не передавайте в event произвольные пользовательские строки. В журнал API не нужно записывать тело, заголовки, query, реальные пути, ключи, IP, содержимое каталога или модели.

Ротация Docker для контейнера API — три файла по 10 МБ. Для docker run задайте --log-driver=json-file --log-opt max-size=10m --log-opt max-file=3. Журнал удаляется вместе с контейнером при смене релиза. Голосовой сервис, Caddy, квоты и Cloudflare ведут свои журналы. Запросы, остановленные до FastAPI, в журнал API не попадут.
