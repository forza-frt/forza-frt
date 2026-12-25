"""Нормализация названий и нечёткое сопоставление с каталогом."""
import re
from decimal import Decimal

from rapidfuzz import fuzz


def name_key(name: str) -> str:
    """Ключ уникальности и поиска: регистр, пробелы, ё/е, запятая в объёме не важны."""
    text = " ".join(name.casefold().replace("ё", "е").split())
    return re.sub(r"(?<=\d),(?=\d)", ".", text)


# Буквы, которые OCR путает между кириллицей и латиницей.
_LOOKALIKE = str.maketrans("асеорхукмтнв", "aceopxykmthb")
_TRANSLIT = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z", "и": "i", "й": "i",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e",
    "ю": "u", "я": "a",
})
_VOLUME = re.compile(r"(\d+(?:[.,]\d+)?)\s*(мл|ml|кг|kg|гр|л|l|г|g)(?![a-zа-я])")


def _volumes(key: str) -> set[tuple[str, Decimal]]:
    result = set()
    for number, unit in _VOLUME.findall(key):
        value = Decimal(number.replace(",", "."))
        if unit in ("л", "l", "кг", "kg"):
            value *= 1000
        result.add(("ml" if unit in ("л", "l", "мл", "ml") else "g", value.normalize()))
    return result


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-zа-я0-9]+", text))


def _phonetic(text: str) -> str:
    text = text.translate(_TRANSLIT)
    for old, new in (("ph", "f"), ("ck", "k"), ("c", "k"), ("w", "v"), ("y", "i"), ("x", "ks"), ("q", "k")):
        text = text.replace(old, new)
    return re.sub(r"(.)\1", r"\1", text)


def similarity(raw: str, candidate: str) -> float:
    a, b = name_key(raw), name_key(candidate)
    if a == b:
        return 100.0
    vol_a, vol_b = _volumes(a), _volumes(b)
    a, b = _words(_VOLUME.sub(" ", a)), _words(_VOLUME.sub(" ", b))
    if not a or not b:
        return 0.0
    best = 0.0
    for form in (lambda s: s.translate(_LOOKALIKE), _phonetic):
        x, y = form(a), form(b)
        best = max(best, 0.6 * fuzz.token_set_ratio(x, y) + 0.4 * fuzz.token_sort_ratio(x, y))
    if vol_a and vol_b and vol_a != vol_b:
        best -= 30
    elif vol_a != vol_b:
        best -= 2
    return max(best, 0.0)


MATCH_THRESHOLD = 75.0


def best_match(raw: str, catalog: list[tuple[int, str]]) -> tuple[int | None, bool]:
    """(id товара или None, уверенное ли совпадение). Близкие кандидаты → «неуверенно»."""
    scored = sorted(((similarity(raw, name), pid) for pid, name in catalog), reverse=True)
    if not scored or scored[0][0] < MATCH_THRESHOLD:
        return None, False
    confident = scored[0][0] >= 88 and (len(scored) < 2 or scored[0][0] - scored[1][0] >= 4)
    return scored[0][1], confident
