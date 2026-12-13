from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, field_validator, model_validator

StepType = Literal["article", "course", "test", "internship", "vacancy", "event", "other"]
STEP_TYPES = ("article", "course", "test", "internship", "vacancy", "event", "other")


class CatalogRecord(BaseModel):
    id: str
    title: str
    type: Literal["role"] | StepType
    description: str
    source: str
    url: str
    link_kind: Literal["platform", "prototype"]

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        if not value or len(value) > 160 or not all(c.isascii() and (c.isalnum() or c in "-_.") for c in value) or value in {".", ".."}:
            raise ValueError("Invalid catalog ID")
        return value

    @model_validator(mode="after")
    def validate_link(self):
        if self.link_kind == "prototype":
            if self.url != f"/catalog/{self.id}":
                raise ValueError("Invalid prototype URL")
        else:
            url = urlsplit(self.url)
            if url.scheme != "https" or not url.hostname or url.username or url.password or any(c.isspace() for c in self.url):
                raise ValueError("Invalid platform URL")
        return self
