"""Внутренняя запись. Backend получает только поля своей модели CatalogRecord."""

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["role", "article", "course", "test", "internship", "vacancy", "event", "other"]


class Item(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    title: str = Field(min_length=1)
    type: Kind
    description: str = Field(min_length=1)
    source: str = Field(min_length=1)
    format_name: str = ""
    hard: str = ""
    soft: str = ""

    @property
    def id(self) -> str:
        # Перестановка строк и правки описания не ломают ссылки на карточки.
        key = " ".join(f"{self.format_name} {self.title}".casefold().split())
        return f"{self.type}-{hashlib.sha256(key.encode()).hexdigest()[:24]}"

    def card(self) -> dict:
        return {
            **self.model_dump(include={"title", "type", "description", "source"}),
            "id": self.id, "url": f"/catalog/{self.id}", "link_kind": "prototype",
        }
