"""Служебные команды: python -m app.cli --help"""
import argparse
import asyncio

from sqlalchemy import func, select

from app.config import get_settings
from app.db.models import Club, Product, User
from app.db.session import make_engine, make_sessionmaker
from app.demo import demo_products
from app.services import catalog, stock


async def seed_demo(session, club_id: int) -> str:
    if get_settings().app_env == "production":
        raise SystemExit("Отказ: APP_ENV=production. Тестовые данные загружаются только в отдельную базу разработки.")
    if await session.scalar(select(func.count()).select_from(Product).where(Product.club_id == club_id)):
        raise SystemExit("Отказ: в этом клубе уже есть товары.")
    items = demo_products()
    for item in items:
        await catalog.create_product(session, club_id, None, item, source="import")
    return f"Загружено тестовых товаров: {len(items)}"


async def execute(args: argparse.Namespace) -> None:
    engine = make_engine(get_settings().database_url)
    async with make_sessionmaker(engine).begin() as session:
        if args.command == "create-club":
            club = Club(name=args.name, timezone=args.timezone, currency=args.currency)
            session.add(club)
            await session.flush()
            print(f"Создан клуб id={club.id}: {club.name}")
        elif args.command == "add-user":
            if await session.get(Club, args.club) is None:
                raise SystemExit("Клуб не найден")
            session.add(User(club_id=args.club, telegram_id=args.telegram_id, full_name=args.name, role=args.role))
            print("Пользователь добавлен")
        elif args.command == "seed-demo":
            print(await seed_demo(session, args.club))
        elif args.command == "check":
            broken = 0
            for club in await session.scalars(select(Club).order_by(Club.id)):
                rows = await stock.find_mismatches(session, club.id)
                broken += len(rows)
                print(f"Клуб {club.id} «{club.name}»: " + ("остатки совпадают с журналом" if not rows else str(rows)))
            if broken:
                raise SystemExit(1)
    await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    club = commands.add_parser("create-club", help="добавить ещё один клуб")
    club.add_argument("name")
    club.add_argument("--timezone", default="Europe/Moscow")
    club.add_argument("--currency", default="₽")
    user = commands.add_parser("add-user", help="выдать доступ к клубу")
    user.add_argument("club", type=int)
    user.add_argument("telegram_id", type=int)
    user.add_argument("name")
    user.add_argument("--role", choices=("admin", "staff"), default="admin")
    seed = commands.add_parser("seed-demo", help="150 тестовых товаров (не для production)")
    seed.add_argument("club", type=int)
    commands.add_parser("check", help="сверить остатки с журналом движений")
    asyncio.run(execute(parser.parse_args()))


if __name__ == "__main__":
    main()
