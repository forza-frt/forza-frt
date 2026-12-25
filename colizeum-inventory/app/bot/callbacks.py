"""Данные inline-кнопок. a — действие, i — id, p — страница/индекс, k — ключ, v — значение."""
from aiogram.filters.callback_data import CallbackData


class Nav(CallbackData, prefix="nav"):
    to: str


class Pk(CallbackData, prefix="pk"):  # выбор товара
    a: str
    i: int = 0
    p: int = 0


class Inv(CallbackData, prefix="inv"):  # инвентаризация
    a: str
    i: int = 0
    p: int = 0
    v: str = ""


class Prod(CallbackData, prefix="prd"):  # каталог
    a: str
    i: int = 0
    p: int = 0
    v: str = ""


class Op(CallbackData, prefix="op"):  # корзина операции; k — вид, v — ключ корзины
    a: str
    k: str
    i: int = 0
    v: str = ""


class Dr(CallbackData, prefix="dr"):  # черновик распознавания
    a: str
    i: int
    p: int = 0
    v: str = ""


class Hist(CallbackData, prefix="hst"):
    a: str
    i: int = 0
    p: int = 0


class An(CallbackData, prefix="an"):
    a: str
    p: int = 0


class Rep(CallbackData, prefix="rep"):
    a: str
    i: int = 0


class Set(CallbackData, prefix="set"):
    a: str
    i: int = 0
    v: str = ""
