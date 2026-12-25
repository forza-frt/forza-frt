from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog

ACTIONS = {
    "product.create": "Создан товар",
    "product.update": "Изменён товар",
    "product.archive": "Товар в архиве",
    "product.restore": "Товар восстановлен",
    "product.import": "Импорт каталога",
    "category.create": "Создана категория",
    "category.update": "Изменена категория",
    "supplier.create": "Добавлен поставщик",
    "receipt.create": "Поступление",
    "receipt.reverse": "Сторно поступления",
    "writeoff.create": "Списание",
    "writeoff.reverse": "Сторно списания",
    "sale.create": "Внесены продажи",
    "stock.adjust": "Корректировка остатка",
    "inventory.start": "Начата инвентаризация",
    "inventory.recount": "Исправлен пересчёт",
    "inventory.complete": "Завершена инвентаризация",
    "inventory.cancel": "Отменена инвентаризация",
    "inventory.comment": "Комментарий к инвентаризации",
    "report.group": "Отчёт отправлен в группу",
    "draft.reject": "Черновик отклонён",
    "user.add": "Добавлен пользователь",
    "user.disable": "Доступ отключён",
    "club.update": "Изменены настройки клуба",
    "backup.create": "Резервная копия",
}


def log(session: AsyncSession, club_id: int, user_id: int | None, action: str,
        entity_id: int | None = None, **details: Any) -> None:
    """Пишется в той же транзакции, что и само действие."""
    assert action in ACTIONS, action
    clean = {k: v if isinstance(v, (int, bool, list, type(None))) else str(v) for k, v in details.items()}
    session.add(AuditLog(club_id=club_id, user_id=user_id, action=action, entity_id=entity_id, details=clean))
