# Сервер для демонстрации

Подходит виртуальная машина с Ubuntu 24.04, Docker Engine и Docker Compose 2.30+.
Для первой сборки предлагается 2 vCPU, 4 ГБ RAM, 30 ГБ SSD. Настройте DNS A
на публичный IPv4 машины. Откройте TCP 80 и 443, SSH разрешите только команде.
FastAPI не публикует порт хоста. Caddy обслуживает UI и API с одного домена.

## Подготовка

Из корня проекта на сервере выполните следующие команды. Введите новый пароль
демонстрации в интерактивном запросе Caddy. Понадобится только его хеш.

```bash
sudo install -d -m 0700 /etc/puls
docker run --rm -it caddy:2-alpine caddy hash-password
sudoedit /etc/puls/site.env
```

Файл site.env должен содержать две строки. Замените примеры, сохраните
одинарные кавычки вокруг bcrypt-хеша, чтобы Compose не подставлял переменные.

```dotenv
SITE_HOST=pulse.example.org
TEAM_HASH='замените на хеш'
```

## Запуск

Для проверки сайта без секретов и материалов партнёра используйте
синтетический каталог. Генерация в этом режиме недоступна.

```bash
sudo docker compose --env-file /etc/puls/site.env -f deploy/compose.yaml up --build --wait
```

Для реальной демонстрации нужны разрешение на размещение материалов,
проверенная база SQLite и доверенный сертификат. Загрузите их по SSH как
`/etc/puls/catalog.sqlite3` и `/etc/puls/gigachat.pem`. Процесс в контейнере
использует UID 10001, ему нужен доступ на чтение к обоим файлам.
В `/etc/puls/backend.env` задайте GIGACHAT_CREDENTIALS, GIGACHAT_SCOPE,
GIGACHAT_MODEL и GIGACHAT_REVIEW_MODEL по одному на строку без кавычек.
Не используйте ключ в командах, Dockerfile или Git.

```bash
sudo chmod 600 /etc/puls/{site,backend}.env
sudo chown 10001:10001 /etc/puls/{catalog.sqlite3,gigachat.pem}
sudo chmod 400 /etc/puls/{catalog.sqlite3,gigachat.pem}
sudo docker compose --env-file /etc/puls/site.env -f deploy/compose.yaml -f deploy/live.yaml up --build --wait
```

Сайт, чат и /health/ready доступны без пароля. Для /operator, /operator/* и /admin/* Caddy проверяет логин team по TEAM_HASH. В /etc/puls/backend.env задайте разные пароли CAREER_ADMIN_PASSWORD для отчётов /admin/analytics и CAREER_OPERATOR_PASSWORD для переписки /operator. При отсутствии отдельного пароля оператора или совпадении паролей приём обращений отключён. Вход и выход действуют отдельно для каждой панели.
Смена домена требует пересборки UI. Для остановки повторите команду запуска
с теми же файлами, заменив `up --build --wait` на `down`. Сертификаты остаются
в томе Docker. Сессии чата хранятся в памяти и сбрасываются при перезапуске.

## Голосовой ввод

Для будущей диктовки прокси разрешает микрофон своему домену. Лимит тела
запроса составляет 2 МБ. Для короткой записи подойдёт моно PCM 16 кГц, 16 бит
длительностью до 30 секунд. Отдельный обработчик распознавания пока не реализован.
Распознанный текст стоит показывать пользователю для редактирования до отправки
в чат. Перед передачей аудио внешнему сервису нужно уведомить пользователя.
