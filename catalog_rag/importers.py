"""Читаем только два согласованных файла каталога. Выгрузки попыток не нужны."""

import re
from pathlib import Path

from docx import Document
from openpyxl import load_workbook

from .records import Item

FORMATS = {"Статья": "article", "Видео": "other", "Аудио": "other"}
HEADERS = ("name", "type", "description", "shortDescription")


def read_roles(path: Path):
    text = "\n".join(p.text.strip() for p in Document(path).paragraphs)
    sections = list(re.finditer(r"(?m)^(\d+):[ \t]*(.+)$", text))
    if not sections:
        raise ValueError(f"{path.name} — нет нумерованных разделов")

    for index, heading in enumerate(sections):
        end = sections[index + 1].start() if index + 1 < len(sections) else len(text)
        body = text[heading.end():end].strip()
        source = f"{path.name} / раздел {heading[1]}"
        # В части разделов Hard и Soft находятся внутри одного абзаца.
        match = re.search(r"Hard:\s*(.*?)\s+Soft:\s*(.*?)\s+Знание языков\s*:", body, re.S)
        if not match:
            raise ValueError(f"{source} — не удалось выделить навыки")
        hard, soft = match.groups()
        # Backend передаёт модели первые 680 символов. Выносим навыки вперёд.
        rest = re.sub(r"Знания и навыки:\s*$", "", body[:match.start()]).strip()
        description = f"Hard: {hard}\nSoft: {soft}\n{rest}\nЗнание языков: {body[match.end():].strip()}"
        yield Item(title=heading[2], type="role", description=description,
                   hard=hard, soft=soft, source=source)


def read_materials(path: Path):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book.worksheets[0]
        rows = sheet.iter_rows(min_row=3, max_col=4, values_only=True)
        if next(rows, None) != HEADERS:
            raise ValueError(f"{path.name} — проверьте заголовки строки 3")
        for number, row in enumerate(rows, 4):
            if not any(row):
                continue
            name, fmt, full, short = (str(x or "").strip() for x in row)
            source = f"{path.name} / {sheet.title} / строка {number}"
            if fmt not in FORMATS or not name or not (full or short):
                raise ValueError(f"{source} — неполная запись или неизвестный формат")
            content = "\n".join(dict.fromkeys(x for x in (short, full) if x))
            yield Item(title=name, type=FORMATS[fmt], format_name=fmt,
                       description=f"{fmt}. {content}", source=source)
    finally:
        book.close()


def load_sources(folder: Path) -> list[Item]:
    return [
        *read_roles(folder / "Должностные.docx"),
        *read_materials(folder / "Контент_раздел_Развитие.xlsx"),
    ]
