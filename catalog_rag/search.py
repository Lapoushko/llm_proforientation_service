"""Поиск по каталогу в памяти. Один экземпляр обслуживает параллельные чтения."""

import math
import re
from collections import Counter, defaultdict
from typing import Protocol

from .records import Item
from .skills import SkillGraph

_STOP = set("""
я мне мы вы на и или о об от к в из по с у что как для это но есть не хочу
нравится люблю умею знаю интересует интересуют интересны интересно интересный
работать работа работы найти стать могу где можно меня бы подбери покажи
ищу про со какие какой какая подходит чем заниматься моя мой учиться
стажер стажировка стажировки студент нужно изучить занимаюсь материал материалы
курс курсы изучать статью учусь интересуюсь очень больше под писать приложения через над между при после перед без для с помощью
""".split())


# Русские формулировки для англоязычных названий в справочнике.
# Это расширение поискового запроса. Текст карточки остаётся исходным.
_ALIASES = {
    **dict.fromkeys(("трейдер", "трейдера", "трейдером", "трейдеру", "трейдинг", "трейдингом", "трейдинга"), "trader"),
    "аналитик данных": "data analyst",
    "аналитиком данных": "data analyst",
    "анализировать данные": "data analyst",
    "анализ данных": "data analyst",
    "инженер данных": "data engineering",
    "машинное обучение": "data science ml",
    "рисовать интерфейсы": "ui ux дизайн",
    "дизайн интерфейсов": "ui ux",
    "тестировщик": "qa",
    "питон": "python",
    "пайтон": "python",
    "эксель": "excel",
    "математику": "математика",
    "математикой": "математика",
    "математике": "математика",
    "андроид": "android",
    "девопс": "devops",
    "тестирование по": "qa",
    "дата сайенс": "data science",
    "фронтенд": "javascript",
    "джаву": "java",
    "джаве": "java",
    "джаваскрипт": "javascript",
}


def query_tokens(text: str) -> set[str]:
    normalized = " ".join(text.casefold().split())
    words = tokens(normalized)
    for phrase, extra in _ALIASES.items():
        if re.search(r"\b" + re.escape(phrase) + r"\b", normalized):
            words.update(tokens(extra))
    return words


def tokens(text: str) -> set[str]:
    words = re.findall(r"[a-zа-я0-9]+(?:\+\+|#)?", text.casefold().replace("ё", "е"))
    return {w for w in words if w not in _STOP and not w.isdigit()
            and (len(w) > 1 or w in {"c", "r"})}


class Reranker(Protocol):
    def scores(self, query: str) -> dict[str, float]: ...


class Catalog:
    def __init__(self, items: list[Item], reranker: Reranker | None = None):
        self.items = {item.id: item for item in items}
        if len(self.items) != len(items):
            raise ValueError("Повторный ID карточки")
        self.reranker = reranker
        self.graph = SkillGraph(items)
        self.postings = defaultdict(dict)
        for key, item in self.items.items():
            # Специфичный навык в названии весит больше упоминания в описании.
            for field, weight in [(item.description, 1), (item.soft, 1.5), (item.hard, 2),
                                  (item.format_name, 2), (item.type, 2), (item.title, 4)]:
                for word in tokens(field):
                    self.postings[word][key] = weight

    def get_catalog_item(self, id: str) -> dict | None:
        if id.startswith(("stepik-", "openedu-")):
            from .learning import course_card
            return course_card(id)
        item = self.items.get(id)
        return item.card() if item else None

    def search_catalog(self, query: str, types: list[str], limit: int) -> list[dict]:
        if limit <= 0 or not types:
            return []
        scores = Counter()
        for word in sorted(query_tokens(query)):
            matches = self.postings.get(word)
            if not matches:
                continue
            rarity = math.log1p(len(self.items) / len(matches))
            for key, weight in matches.items():
                if self.items[key].type in types:
                    scores[key] += rarity * weight

        self.graph.boost(query, scores, self.items, types)
        if not scores:
            return []
        # Убираем слабые упоминания из длинных описаний, даже если limit велик.
        threshold = max(scores.values()) * 0.20
        scores = {key: score for key, score in scores.items() if score >= threshold}

        # Векторный сосед сам по себе не доказывает релевантность.
        # Переранжируем только найденные совпадения разрешённых типов.
        if self.reranker:
            semantic = self.reranker.scores(query)
            peak = max(scores.values())
            for key in scores:
                scores[key] = 0.55 * scores[key] / peak + 0.45 * semantic[key]
        ordered = sorted(scores, key=lambda key: (-scores[key], key))
        return [self.items[key].card() for key in ordered[:limit]]
