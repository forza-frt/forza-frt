"""Тестовый каталог: 150 товаров компьютерного клуба. Только для разработки и тестов."""
from decimal import Decimal

from app.services.catalog import NewProduct

_CATALOG: dict[str, tuple[str, list[str], list[str]]] = {
    "Газировка": ("60", ["Coca-Cola", "Coca-Cola Zero", "Pepsi", "Pepsi Max", "Sprite", "Fanta", "7UP", "Mirinda",
                         "Dr Pepper", "Добрый Кола", "Добрый Апельсин", "Evervess Тоник"], ["0.33 л", "0.5 л", "1 л"]),
    "Энергетики": ("95", ["Red Bull", "Adrenaline Rush", "Burn", "Monster Energy", "Flash Up", "Gorilla", "Tornado",
                          "Drive Me", "Lit Energy", "E-ON"], ["0.25 л", "0.45 л", "0.5 л"]),
    "Вода и соки": ("35", ["Bon Aqua", "Святой Источник", "Aqua Minerale", "Сок Rich Яблоко", "Сок Rich Вишня",
                           "Сок Добрый Томат", "Lipton Лимон", "Lipton Персик"], ["0.33 л", "0.5 л", "1 л"]),
    "Шоколад": ("45", ["Snickers", "Mars", "Twix", "Bounty", "KitKat", "Milky Way", "Nuts", "Picnic"],
                ["40 г", "50 г", "80 г"]),
    "Чипсы и снеки": ("70", ["Lay's Сметана и зелень", "Lay's Краб", "Pringles Original", "Pringles Paprika",
                             "Cheetos Сыр", "Doritos Nacho", "Сухарики Кириешки"], ["40 г", "80 г", "150 г"]),
    "Еда": ("120", ["Сэндвич с курицей", "Сэндвич с ветчиной", "Лапша Доширак", "Лапша Роллтон", "Пицца Маргарита",
                    "Хот-дог классический", "Бургер с говядиной", "Картофель фри", "Наггетсы"], ["порция"]),
    "Аксессуары": ("350", ["Коврик для мыши", "Наушники-вкладыши", "Кабель USB-C", "Салфетки для экрана",
                    "Мышь игровая", "Подставка для телефона"],
                   ["стандарт"]),
}


def demo_products(count: int = 150) -> list[NewProduct]:
    result = []
    for category, (base, names, sizes) in _CATALOG.items():
        for size_index, size in enumerate(sizes):
            for index, name in enumerate(names):
                price = Decimal(base) * (10 + 3 * size_index) / 10 + index
                result.append(NewProduct(
                    name=f"{name} {size}", category=category, purchase_price=price.quantize(Decimal("0.01")),
                    sale_price=(price * 2).quantize(Decimal("0.01")), min_stock=Decimal(5),
                    initial_stock=Decimal(10 + (index * 7 + size_index * 5) % 40),
                    barcode=f"46{len(result):011d}"))
    if len(result) < count:
        raise ValueError(f"В демо-каталоге только {len(result)} товаров")
    return result[:count]
