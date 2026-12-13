"""Exact, local replies. No user text is interpolated or cached."""
import re
from unicodedata import normalize

OPENING = (
    "Можно пока не знать, кем хочется стать. Давайте начнём с того, что уже интересно. "
    "Какое занятие в учёбе или вне её вы бы с удовольствием повторили?"
)

# Preserve the original first-turn introduction, including combined greetings.
INTRO = re.compile(
    r"(?:привет[!,]?\s*)?(?:помоги выбрать направление[. ]+)?"
    r"(?:с чего начать|помоги определиться|как выбрать профессию|"
    r"(?:я )?не знаю,? кем (?:хочу )?(?:стать|работать|быть))"
)
PHRASES = {
    "greeting": ("привет", "здравствуйте", "добрый день", "доброе утро", "добрый вечер",
                 "привет еще раз", "снова привет", "здравствуйте снова", "здравствуйте еще раз"),
    "abilities": ("что ты умеешь", "что вы умеете", "чем ты можешь помочь", "чем вы можете помочь"),
    "interests": ("зачем тебе мои интересы", "зачем вам мои интересы",
                  "почему ты спрашиваешь о моих увлечениях", "почему вы спрашиваете о моих увлечениях"),
    "map": ("что такое карта траектории", "как работает карта развития",
            "что такое карта развития", "как работает карта траектории"),
    "thanks": ("спасибо", "большое спасибо", "спасибо большое", "благодарю"),
    "restart": ("начать сначала", "давай сначала", "давайте сначала", "начнем сначала", "давай начнем заново",
                "давайте начнем заново", "давай заново"),
    "goodbye": ("пока", "до свидания", "до встречи"),
}
TEXT = {
    "greeting": "Привет! Я Пульс, ваш карьерный помощник. Чем вам нравится заниматься в свободное время?",
    "return": "С возвращением! Продолжим с того места, где остановились?",
    "abilities": "Я помогу выбрать карьерные направления, найти подходящие курсы и составить карту развития.",
    "interests": "По вашим интересам я подбираю профессии и занятия, которые стоит попробовать.",
    "map": "Карта траектории — это ваш план развития. В нём собраны подходящие профессии, навыки "
           "и шаги, с которых можно начать.",
    "thanks": "Рад помочь! Если появятся вопросы, я рядом.",
    "restart": "Что вы хотите изменить или обсудить заново?",
    "restart_map": "Что вы хотите пересмотреть — свои интересы или предложенные направления?",
    "goodbye": "До встречи! Удачи в выборе своего пути!",
    "opening": OPENING,
}
LOOKUP = {phrase: category for category, phrases in PHRASES.items() for phrase in phrases}


def key(text):
    value = normalize("NFKC", text).casefold().replace("ё", "е")
    return " ".join(value.split()).rstrip(" .!?,;:…")


STARTERS = [
    "Я пока не знаю, кем хочу стать. С чего начать?",
    "Как подобрать профессию по моим увлечениям?",
    "Как понять, в чём мои сильные стороны?",
    "Как сравнить два направления, если мне нравятся оба?"
]
FIRST_STEPS = [
    "Вспомните занятие, за которым вы недавно потеряли счёт времени. Что именно было интересно делать?",
    "Назовите одно увлечение. Какая часть этого занятия нравится вам больше всего?",
    "Расскажите об одной задаче, которая у вас хорошо получилась. Что вы сделали сами?",
    "Назовите два направления, которые хотите сравнить. Что привлекает в каждом из них?",
]


def choose(message, *, previous=None, has_map=False):
    """Use only the preceding turn and confirmed map state, before this turn."""
    if message in STARTERS:
        return "starter", FIRST_STEPS[STARTERS.index(message)]
    phrase = key(message)
    active = previous is not None or has_map
    if not active and INTRO.fullmatch(phrase):
        return "opening", OPENING
    category = LOOKUP.get(phrase)
    if category is None:
        return None
    # A literal option in a preceding question can be a meaningful answer.
    if previous and "?" in previous:
        options = re.findall(r'[«"]([^»"]+)[»"]', previous)
        if any(key(option) == phrase for option in options):
            return None
    if category == "greeting" and active:
        category = "return"
    if category == "restart" and has_map:
        category = "restart_map"
    return category, TEXT[category]
