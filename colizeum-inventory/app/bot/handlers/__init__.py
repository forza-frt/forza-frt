from functools import lru_cache

from aiogram import F, Router

from app.bot.handlers import (
    analytics,
    common,
    drafts,
    group,
    history,
    inventory,
    operations,
    picker,
    products,
    reports,
    settings,
)


@lru_cache  # роутеры модулей существуют в одном экземпляре
def build_router() -> Router:
    root, private = Router(name="root"), Router(name="private")
    private.message.filter(F.chat.type == "private")
    private.callback_query.filter(F.message.chat.type == "private")
    private.include_routers(
        common.router, drafts.router, inventory.router, products.router, operations.router, picker.router,
        history.router, analytics.router, reports.router, settings.router, common.fallback)
    root.include_routers(group.router, private)
    return root
