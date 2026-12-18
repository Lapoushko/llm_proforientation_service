"""Reviewed role templates derived from job titles, with editorial study topics."""
from .records import Item

SOURCE = "Работа России · учебный профиль по названию вакансии"
# Topics are illustrative learning objectives, not employer requirements.
ROLES = {
    "Администратор баз данных": ("Базы данных, SQL, PostgreSQL", "Настроить доступ и восстановить таблицу из резервной копии."),
    "Разработчик баз данных": ("SQL, PostgreSQL, Базы данных", "Спроектировать таблицы и ускорить запрос к данным."),
    "Разработчик интерфейсов (React)": ("JavaScript, UI, REST API", "Собрать экран приложения и вывести данные сервиса."),
    "Программист Back-end": ("Программирование, REST API, SQL", "Реализовать обработку запроса и сохранение данных."),
    "Системный администратор": ("Linux, Компьютерные сети", "Настроить сетевые службы и разобраться в причинах сбоя."),
    "Маркетолог-аналитик": ("Маркетинг, Статистика, Анализ данных", "Сравнить результаты рекламных кампаний по конверсии."),
    "Специалист по маркетингу и рекламе": ("Маркетинг, Реклама", "Подобрать аудиторию и сравнить каналы продвижения."),
    "Аналитик бизнес-процессов": ("Бизнес-анализ, Управление проектами", "Описать процесс обработки заявки и найти причины задержки."),
    "Инженер-программист ГИС": ("Программирование, Базы данных, Алгоритмы", "Подготовить пространственные данные для интерактивной карты."),
    "Инженер-разработчик RTL": ("Проектирование электронных средств, Алгоритмы", "Описать цифровую схему и проверить её поведение в симуляторе."),
}


def templates():
    return [Item(type="role", title=name, source=SOURCE, hard=topics,
                 description=f"Пример задачи. {task} Темы для изучения — {topics}.")
            for name, (topics, task) in ROLES.items()]


def publish():
    from .programs import connection
    from .knowledge_db import migrate
    with connection() as (db, pg):
        if pg:
            raise ValueError("Include templates() when rebuilding the Pangolin vector snapshot")
        db.execute("BEGIN IMMEDIATE")
        for item in templates():
            old = db.execute("SELECT item FROM catalog WHERE id=?", (item.id,)).fetchone()
            if old and Item.model_validate_json(old[0]).source != SOURCE:
                raise ValueError("Role already owned by another source")
            db.execute("""INSERT INTO catalog VALUES (?,?)
                          ON CONFLICT(id) DO UPDATE SET item=excluded.item""", (item.id, item.model_dump_json()))
        migrate(db)


if __name__ == "__main__":
    publish()
    print("Role templates:", len(ROLES))
