"""Local study context and questions. Education is independent of age."""
import re

APPLICANT = re.compile(r"\b(?:я\s+абитуриент\w*|поступаю|собираюсь поступать|выбираю,? куда поступать|выбираю вуз|хочу поступить|учусь в \d{1,2} классе)\b", re.I)
STUDENT = re.compile(r"\b(?:я (?:уже )?студент(?:ка)?|я учусь и хочу выбрать профессию|учусь (?:в (?:вузе|университете|колледже|институте)|на \w+ курсе)|я на \w+ курсе)\b", re.I)
TEST = re.compile(r"\bтест(?:а|ы|ом|ирование)?\b", re.I)
INTERESTS = re.compile(
    r"профориентац|(?:профессиональн\w*|мо[ий]|выяв\w*|уточн\w*|определ\w*|карьерн\w*)\s+интерес"
    r"|выбор\w* професс|интерес\w* к професс|тест (?:на |для )?интерес", re.I)


def study(profile, text):
    a, s = bool(APPLICANT.search(text)), bool(STUDENT.search(text))
    stage = "абитуриент" if a else "студент" if s else None
    old = profile.get("education")
    if profile.get("confirm_stage") and not stage:
        if re.fullmatch(r"(?:я )?(?:уже )?учусь[.!]?", text, re.I):
            stage = "студент"
        elif re.fullmatch(r"абитуриент(?:ка)?[.!]?", text, re.I):
            stage, a = "абитуриент", True
    if (a and s) or (stage and old and stage != old and not profile.get("confirm_stage")
                   and not re.search(r"уточняю|теперь|точнее|ошиб", text, re.I)):
        profile["confirm_stage"] = True
        return "Чтобы выбрать подходящие вопросы, уточните, вы сейчас поступаете или уже учитесь в вузе или колледже?"
    if stage:
        profile.pop("confirm_stage", None)
        profile["education"] = stage
        if not re.search(r"предлож|подбер|карту|покаж|тест|умею|люблю|интерес|нрав|проект|опыт|навык", text, re.I):
            if a:
                return "Какие предметы вам интересны и что важно при выборе направления учёбы?"
            return "Какой проект или учебная задача вам запомнились и что в них было важно для вас?"


def instructions(profile):
    shared = (" Не определяй возраст по учёбе. Не спрашивай о том, что уже известно."
              " Учебные баллы не подтверждают навыки. Если данных мало, обозначь сомнение и уточни."
              " Не предлагай тесты или мероприятия в свободном тексте.")
    if profile.get("education") == "абитуриент":
        return shared + " Обсуди интересы, любимые предметы и критерии выбора направления учёбы."
    if profile.get("education") == "студент":
        return shared + " Уточняй опыт проектов, навыки и ценности при выборе работы."
    return shared
