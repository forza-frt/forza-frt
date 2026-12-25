"""Разбор строк отчётов, чеков и сообщений: название, количество, цена, дата.

Это эвристика, а не источник истины: результат всегда проходит ручное подтверждение.
"""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.services.numbers import to_decimal

_NUM = r"\d{1,7}(?:[.,]\d{1,3})?"
_UNIT = r"(?:штук[аи]?|шт|упаковок|упак|уп|бутылок|бут|пачек|пач|pcs)\.?"
_CURRENCY = r"(?:₽|руб(?:лей|ля|ль)?\.?|р\.?|rub|eur|€)"
_TOKEN = re.compile(
    rf"(?P<num>{_NUM})(?P<unit>{_UNIT})?(?P<cur>{_CURRENCY})?"
    rf"|(?P<onlyunit>{_UNIT})|(?P<onlycur>{_CURRENCY})|(?P<mul>[xх*×])|(?P<by>по|за|=|[-—–:|,;.]+)",
    re.IGNORECASE)
_VOLUME_UNIT = re.compile(r"(?:мл|л|кг|гр|г|ml|l|kg|g|%)\.?", re.IGNORECASE)
_SKIP = re.compile(
    r"\b(итог\w*|всего|сумма|ндс|касс\w*|инн|чек|смена|сдача|налич\w*|безнал\w*|карт\w|оплат\w*|спасибо|"
    r"адрес|телефон|терминал|наименование|название|кол-во|количество|отч[её]т|остатк\w*|фн|фд|фп|ккт)\b",
    re.IGNORECASE)
_DATE = re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?!\d)")

HINTS = {
    "receipt": re.compile(r"\b(приход\w*|поступ\w+|привез\w*|принял\w*|приня\w+|закуп\w*|завоз\w*)", re.IGNORECASE),
    "writeoff": re.compile(r"\b(спис\w+|просроч\w+|разбил\w*|испор\w+|брак\w*|истек\w*)", re.IGNORECASE),
    "sale": re.compile(r"\b(продаж\w*|продан\w*|реализац\w+)", re.IGNORECASE),
    "balance": re.compile(r"\b(остат\w+)", re.IGNORECASE),
}


@dataclass
class ParsedRow:
    raw: str
    name: str
    quantity: Decimal | None = None
    price: Decimal | None = None


def find_date(text: str) -> date | None:
    for day, month, year in _DATE.findall(text):
        try:
            return date(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day))
        except ValueError:
            continue
    return None


def detect_operation(text: str) -> str | None:
    found = [(match.start(), key) for key, rx in HINTS.items() if (match := rx.search(text))]
    return min(found)[1] if found else None


def _is_whole(value: Decimal) -> bool:
    return value == value.to_integral_value()


def _has_name(text: str) -> bool:
    return len(re.findall(r"[a-zа-яё]", text, re.IGNORECASE)) >= 3


def _close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= Decimal("0.05")


def parse_line(line: str) -> ParsedRow | None:
    """«Coca-Cola 0.5 л  24 шт x 45,00 = 1080,00» → название, 24, 45.00."""
    raw = " ".join(line.replace("\u00a0", " ").split())
    text = re.sub(r"^\s*\d{1,3}[.)]\s+", "", raw)
    text = _DATE.sub(" ", text)
    text = re.sub(r"(?<=\d)\s*([xх*×=])\s*(?=\d)", r" \1 ", text, flags=re.IGNORECASE)
    tokens = text.replace("|", " ").replace("\t", " ").split()
    tail: list[re.Match] = []
    while tokens:
        match = _TOKEN.fullmatch(tokens[-1])
        if match is None:
            break
        tail.insert(0, match)
        tokens.pop()
    # Начало «хвоста» могло принадлежать названию: «... 7 -» и т.п. без чисел.
    name = " ".join(tokens)
    nums = [(to_decimal(m["num"]), m) for m in tail if m["num"]]
    qty = price = None

    def explicit(index: int, group: str) -> bool:
        position = tail.index(nums[index][1])
        following = tail[position + 1] if position + 1 < len(tail) else None
        return bool(nums[index][1][group] or (following and following["only" + group]))

    if not nums:
        lead = re.match(rf"({_NUM})\s*(?:{_UNIT}|[xх×])?\s+(\D.*)", name, re.IGNORECASE)
        if lead and _has_name(lead[2]) and not _VOLUME_UNIT.fullmatch(lead[2].split()[0]):
            return ParsedRow(raw, lead[2].strip(" .,:;-—"), to_decimal(lead[1]))
        return ParsedRow(raw, name.strip(" .,:;-—")) if _has_name(name) else None

    values = [value for value, _ in nums]
    units = [i for i in range(len(nums)) if explicit(i, "unit")]
    extra = 0  # сколько первых чисел относится к названию
    if units:
        index = units[0]
        qty, extra = values[index], index
        rest = [i for i in range(index + 1, len(nums))]
        if rest:
            price = values[rest[0]]
        elif index and explicit(index - 1, "cur"):
            price, extra = values[index - 1], index - 1
    elif len(values) >= 3:
        for a, b, total in ((-3, -2, -1),):
            extra = len(values) - 3
            if not _close(values[a] * values[b], values[total]):
                extra, a, b = len(values) - 2, -2, -1
            qty, price = values[a], values[b]
    elif len(values) == 2:
        multiplied = any(m["mul"] or (m["by"] or "").lower() == "по" for m in tail)
        if not multiplied and not _is_whole(values[0]) and _is_whole(values[1]) and values[0] < 5:
            qty, extra = values[1], 1  # «Напиток 0.5  24»
        else:
            qty, price = values
    elif explicit(0, "cur") or not _is_whole(values[0]):
        price = values[0]
    else:
        qty = values[0]
    if len(values) == 2 and not units and not extra and re.search(r"[.,]\d\d$", nums[0][1]["num"]) \
            and re.fullmatch(r"\d+", nums[1][1]["num"]):
        qty, price = price, qty  # «45.00 x 2»
    if extra:
        name = " ".join([name, *(m.group(0) for _, m in nums[:extra])])
    name = name.strip(" .,:;-—|")
    if not _has_name(name):
        name = ""
    return ParsedRow(raw, name, qty, price)


def parse_lines(lines: list[str], *, skip_service: bool = True) -> list[ParsedRow]:
    rows: list[ParsedRow] = []
    for line in lines:
        if not line.strip() or (skip_service and _SKIP.search(line)):
            continue
        row = parse_line(line)
        if row is None:
            continue
        if not row.name:
            # Чеки: название на одной строке, «2 x 45.00 = 90.00» — на следующей.
            if rows and rows[-1].quantity is None and row.quantity is not None:
                rows[-1].quantity, rows[-1].price = row.quantity, row.price or rows[-1].price
                rows[-1].raw += " / " + row.raw
            continue
        rows.append(row)
    return [row for row in rows if row.quantity is not None or row.price is not None]


def parse_message(text: str) -> list[ParsedRow]:
    """Сообщение в свободной форме: «Привезли: кола 0,5 — 24, сникерс 10 шт»."""
    for rx in HINTS.values():
        text = rx.sub("\n", text)
    parts = re.split(r"\n|;|,(?!\d)|\s+и\s+|:(?!\d)|\.(?=\s+[A-ZА-ЯЁ])", text)
    return [row for row in parse_lines(parts, skip_service=False) if row.quantity is not None]
