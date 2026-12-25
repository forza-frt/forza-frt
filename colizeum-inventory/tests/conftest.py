"""Тесты идут на настоящем PostgreSQL в отдельной базе; схема создаётся миграциями Alembic."""
import os

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

URL = os.environ.get("TEST_DATABASE_URL", "postgresql+asyncpg://colizeum:colizeum@localhost:5432/colizeum_test")
if not (make_url(URL).database or "").endswith("_test"):
    raise RuntimeError("Имя тестовой базы должно заканчиваться на _test: тесты полностью очищают данные")
os.environ.update(APP_ENV="test", DATABASE_URL=URL, BOT_TOKEN="42:TEST", ADMIN_IDS="1001", LOG_DIR="")

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from app.bot.handlers import build_router  # noqa: E402
from app.bot.main import bootstrap, build_dispatcher  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db.models import Base, User  # noqa: E402
from app.db.session import make_engine, make_sessionmaker  # noqa: E402
from tests.telegram import Client, Telegram  # noqa: E402

ADMIN, STRANGER = 1001, 6666


@pytest.fixture(scope="session", autouse=True)
def schema():
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", URL)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    command.check(config)  # модели и миграции не разошлись


@pytest.fixture(scope="session")
async def engine(schema):
    engine = make_engine(URL)
    yield engine
    await engine.dispose()


@pytest.fixture
async def sessions(engine):
    async with engine.begin() as connection:
        await connection.execute(text(
            f"TRUNCATE {', '.join(t.name for t in Base.metadata.sorted_tables)} RESTART IDENTITY CASCADE"))
    maker = make_sessionmaker(engine)
    await bootstrap(maker, get_settings())
    return maker


@pytest.fixture
async def db(sessions):
    async with sessions() as session:
        yield session


@pytest.fixture
async def admin(db) -> User:
    return await db.get(User, 1)


def new_dispatcher(sessions):
    """Имитация нового процесса: свежий диспетчер, в памяти от прежнего ничего не остаётся."""
    build_router()._parent_router = None
    return build_dispatcher(sessions)


@pytest.fixture
def telegram():
    return Telegram()


@pytest.fixture
def client(sessions, telegram):
    return Client(telegram, new_dispatcher(sessions), ADMIN)
