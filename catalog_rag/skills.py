"""Canonical skill names and evidence derived from the public catalog only."""
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass

from .records import Item

# Stable keys are independent of locale and source-specific labels.
TERMS = {
    "control-systems": ("engineering", "Управление в технических системах"),
    "ai": ("data", "Искусственный интеллект", "искусственного интеллекта", "искусственным интеллектом", "ИИ", "artificial intelligence"),
    "ml": ("data", "Машинное обучение", "машинного обучения", "machine learning", "ML"),
    "big-data": ("data", "Большие данные", "больших данных", "big data"),
    "analytics": ("data", "Анализ данных", "анализа данных", "аналитика данных", "data analysis", "data analyst"),
    "data-science": ("data", "Data Science", "наука о данных"),
    "visualization": ("data", "Визуализация данных", "визуализации данных"),
    "db": ("data", "Базы данных", "баз данных", "БД", "СУБД"),
    "spark": ("data", "Spark", "PySpark"),
    "hadoop": ("data", "Hadoop"),
    "etl": ("data", "ETL"),
    "data-engineering": ("data", "Data Engineering", "инженерия данных"),
    "algorithms": ("development", "Алгоритмы", "алгоритмов", "алгоритмами"),
    "software": ("development", "Программная инженерия", "разработка программного обеспечения", "разработка ПО"),
    "coding": ("development", "Программирование", "программирования", "программированием"),
    "robotics": ("engineering", "Робототехника", "робототехники", "робототехнику", "робототехнике", "робототехникой", "роботы"),
    "electronics": ("engineering", "Электроника", "электроники"),
    "automation": ("engineering", "Автоматизация", "автоматизации"),
    "iot": ("engineering", "Интернет вещей", "интернета вещей", "IoT"),
    "networks": ("engineering", "Компьютерные сети", "компьютерных сетей", "TCP/IP"),
    "systems": ("development", "Информационные системы", "информационных систем", "информационных системах"),
    "systems-analysis": ("development", "Системный анализ", "системного анализа"),
    "infosec": ("security", "Информационная безопасность", "информационной безопасности", "кибербезопасность", "кибербезопасности", "компьютерная безопасность", "защита информации", "защиты информации"),
    "devops": ("operations", "DevOps"),
    "kubernetes": ("operations", "Kubernetes", "k8s"),
    "swift": ("development", "Swift"),
    "android": ("development", "Android"),
    "ios": ("development", "iOS"),
    "typescript": ("development", "TypeScript"),
    "qa": ("development", "Тестирование ПО", "QA", "тестирования ПО", "тестирование программного обеспечения"),
    "ux": ("design", "UX", "пользовательский опыт", "пользовательского опыта"),
    "ui": ("design", "UI", "дизайн интерфейсов"),
    "design": ("design", "Графический дизайн", "графического дизайна"),
    "photoshop": ("design", "Photoshop"),
    "advertising": ("business", "Реклама", "рекламы", "рекламой"),
    "pr": ("business", "Связи с общественностью", "связей с общественностью", "PR"),
    "copywriting": ("business", "Копирайтинг", "копирайтер", "копирайтинга"),
    "management": ("business", "Менеджмент", "менеджмента", "management"),
    "quality": ("business", "Управление качеством", "управления качеством"),
    "projects": ("business", "Управление проектами", "управления проектами", "project management"),
    "business": ("business", "Бизнес-анализ", "бизнес-анализа", "бизнес анализ"),
    "finance": ("business", "Финансы", "финансов", "финансовый анализ", "финансового анализа",
                "финансовых рынков", "финансовые рынки", "трейдинг", "trader"),
    "economics": ("business", "Экономика", "экономики"),
    "hr": ("business", "Управление персоналом", "HR", "подбор персонала"),
    "law": ("business", "Право", "юриспруденция", "правовых норм"),
    "communication": ("soft", "Коммуникация", "коммуникации", "коммуникаций", "коммуникабельность"),
    "teamwork": ("soft", "Командная работа", "работа в команде", "работать в команде"),
    "sales": ("business", "Продажи", "продаж", "продажам"),
    "innovation": ("business", "Инноватика", "управление инновациями"),
    "linguistics": ("humanities", "Лингвистика", "лингвистики"),
    "electronics-design": ("engineering", "Проектирование электронных средств", "конструирование и технология электронных средств"),
    "radio": ("engineering", "Радиотехника", "радиотехники"),
    "power": ("engineering", "Электроэнергетика", "электроэнергетики"),
    "instrumentation": ("engineering", "Приборостроение", "приборостроения"),
    "telecom": ("engineering", "Системы связи", "систем связи"),
    "nano": ("engineering", "Нанотехнологии", "нанотехнологий"),
    "safety": ("engineering", "Техносферная безопасность"),
    "biotech": ("engineering", "Биотехнические системы"),
    "radio-systems": ("engineering", "Радиоэлектронные системы"),
    "informatics": ("data", "Информатика", "информатики", "информатику"),
    "math": ("data", "Математика", "математики", "математику"),
    "sql": ("data", "SQL", "эс кью эль", "язык структурированных запросов"),
    "excel": ("data", "Excel", "эксель", "экселя"),
    "statistics": ("data", "Статистика", "статистики", "статистику", "statistics"),
    "power-bi": ("data", "Power BI", "powerbi"),
    "tableau": ("data", "Tableau"),
    "python": ("development", "Python", "питон", "пайтон", "питона"),
    "pandas": ("data", "pandas"),
    "numpy": ("data", "NumPy"),
    "vba": ("development", "VBA", "visual basic for applications"),
    "java": ("development", "Java"),
    "javascript": ("development", "JavaScript", "JS"),
    "kotlin": ("development", "Kotlin"),
    "cpp": ("development", "C++"),
    "git": ("development", "Git"),
    "rest": ("development", "REST API", "RESTful API"),
    "postgres": ("data", "PostgreSQL", "Postgres"),
    "docker": ("operations", "Docker"),
    "linux": ("operations", "Linux"),
    "figma": ("design", "Figma"),
    "marketing": ("business", "Маркетинг", "маркетинга", "marketing"),
    "negotiation": ("soft", "Переговоры", "переговоров"),
    "presentation": ("soft", "Презентация", "презентации", "презентаций"),
}
# Editorial learning order, not mandatory employer requirements.
PREREQUISITES = {"pandas": "python", "numpy": "python", "postgres": "sql"}


def normalize(value):
    text = unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")
    return " ".join(text.split())


ALIASES = {normalize(alias): key for key, (_, *names) in TERMS.items() for alias in names}
MATCH = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(ALIASES, key=len, reverse=True))) + r")(?!\w)")


def skills(text):
    return {ALIASES[m.group()] for m in MATCH.finditer(normalize(text))}


@dataclass(frozen=True)
class Edge:
    skill: str
    field: str
    confidence: float
    required: bool | None = None
    level: str | None = None


class SkillGraph:
    def __init__(self, items: list[Item]):
        self.edges = {}
        self.by_skill = defaultdict(set)
        for item in items:
            found = {}
            for field, confidence in (("description", .45), ("title", .8), ("soft", .9), ("hard", .95)):
                for key in skills(getattr(item, field)):
                    found[key] = Edge(key, field, confidence)
                    self.by_skill[key].add(item.id)
            self.edges[item.id] = found

    def evidence(self, role_id, known=()):
        """Return evidenced candidates, never infer a mandatory requirement from a mention."""
        known_ids = set().union(*(skills(k) for k in known))
        return {key: edge for key, edge in sorted(self.edges[role_id].items())
                if key not in known_ids and edge.field in ("hard", "soft")}

    def related(self, key):
        return sorted(self.by_skill.get(key, ()))

    def boost(self, query, scores, items, types):
        # Only explicit skill matches may introduce candidates. Keep the vector gate.
        for skill in sorted(skills(query)):
            for ref in self.by_skill.get(skill, ()):
                if items[ref].type in types:
                    scores[ref] += 2 * self.edges[ref][skill].confidence

    @staticmethod
    def learning_order(keys, known):
        result = []
        for key in keys:
            chain = []
            while key and key not in known and key not in result:
                if key in chain:
                    raise ValueError("Cyclic skill dependencies")
                chain.append(key)
                key = PREREQUISITES.get(key)
            result.extend(reversed(chain))
        return result
