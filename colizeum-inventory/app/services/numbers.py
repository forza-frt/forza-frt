"""Разбор пользовательских чисел и форматирование."""
import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from app.errors import DomainError

UNITS = ("шт", "упак", "бут", "кг", "л", "порц")
FRACTIONAL_UNITS = {"кг", "л", "г", "мл"}
MAX_QTY = Decimal(100_000)
MAX_PRICE = Decimal(10_000_000)

_NUM = r"\d{1,9}(?:[.,]\d{1,3})?"
_TERM = rf"{_NUM}(?:[*xXхХ×]{_NUM})?"
_EXPR = re.compile(rf"{_TERM}(?:\+{_TERM})*", re.ASCII)


def to_decimal(value: str) -> Decimal:
    return Decimal(value.replace(",", "."))


def parse_quantity(text: str, unit: str = "шт", *, allow_zero: bool = True) -> Decimal:
    """«24», «1,5», а также «2*24+5» — удобно считать упаковками."""
    compact = re.sub(r"\s*([+*xXхХ×])\s*", r"\1", text.strip())
    if compact.startswith("-") or compact.startswith("−"):
        raise DomainError("Количество не может быть отрицательным.")
    if not _EXPR.fullmatch(compact):
        raise DomainError("Нужно число, например 24. Можно считать упаковками: 2*24+5")
    total = Decimal(0)
    for term in compact.split("+"):
        product = Decimal(1)
        for factor in re.split(r"[*xXхХ×]", term):
            product *= to_decimal(factor)
        total += product
    if total > MAX_QTY:
        raise DomainError("Слишком большое количество. Проверьте ввод.")
    if not allow_zero and total == 0:
        raise DomainError("Количество должно быть больше нуля.")
    if unit not in FRACTIONAL_UNITS and total != total.to_integral_value():
        raise DomainError(f"Для единицы «{unit}» нужно целое число.")
    return total.quantize(Decimal("0.001"))


def parse_price(text: str) -> Decimal:
    compact = re.sub(r"[\s\u00a0]|₽|руб\.?|р\.?$", "", text.strip().lower())
    if not re.fullmatch(r"\d{1,9}(?:[.,]\d{1,2})?", compact, re.ASCII):
        raise DomainError("Нужна цена числом, например 45 или 45.50")
    value = to_decimal(compact)
    if value > MAX_PRICE:
        raise DomainError("Слишком большая цена. Проверьте ввод.")
    return value.quantize(Decimal("0.01"))


def parse_qty_price(text: str, unit: str) -> tuple[Decimal, Decimal | None]:
    """«24» или «24 45.50» — количество и новая закупочная цена."""
    compact = re.sub(r"\s*([+*xXхХ×])\s*", r"\1", text.strip())
    parts = compact.split()
    if len(parts) > 2:
        raise DomainError("Введите количество или «количество цена», например: 24 45.50")
    qty = parse_quantity(parts[0] if parts else "", unit, allow_zero=False)
    return qty, parse_price(parts[1]) if len(parts) == 2 else None


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fmt_qty(value: Decimal | int | None, *, sign: bool = False) -> str:
    if value is None:
        return "—"
    text = f"{Decimal(value):f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("-0", ""):
        text = "0"
    if text.startswith("-"):
        return "−" + text[1:]
    return ("+" + text) if sign and text != "0" else text


def fmt_money(value: Decimal | None, currency: str = "₽") -> str:
    if value is None:
        return "—"
    amount = money(Decimal(value))
    text = f"{abs(amount):,.2f}".replace(",", " ").replace(".", ",")
    if text.endswith(",00"):
        text = text[:-3]
    return f"{'−' if amount < 0 else ''}{text} {currency}"


def fmt_dt(value: datetime | None, tz: str, *, time: bool = True) -> str:
    if value is None:
        return "—"
    return value.astimezone(ZoneInfo(tz)).strftime("%d.%m.%Y %H:%M" if time else "%d.%m.%Y")
