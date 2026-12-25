"""Хранилище FSM в PostgreSQL: состояние диалога переживает перезапуск, Redis не нужен."""
from collections.abc import Mapping
from typing import Any

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import FsmState, utcnow


class PostgresStorage(BaseStorage):
    def __init__(self, sessions: async_sessionmaker[AsyncSession]):
        self.sessions = sessions

    @staticmethod
    def _key(key: StorageKey) -> str:
        return f"{key.bot_id}:{key.chat_id}:{key.user_id}:{key.thread_id or 0}:{key.destiny}"

    async def _upsert(self, key: StorageKey, **values: Any) -> None:
        query = insert(FsmState).values(key=self._key(key), **{"data": {}, "updated_at": utcnow(), **values})
        async with self.sessions.begin() as session:
            await session.execute(query.on_conflict_do_update(
                index_elements=[FsmState.key], set_={**values, "updated_at": utcnow()}))

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        await self._upsert(key, state=state.state if isinstance(state, State) else state)

    async def get_state(self, key: StorageKey) -> str | None:
        async with self.sessions() as session:
            return await session.scalar(select(FsmState.state).where(FsmState.key == self._key(key)))

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        await self._upsert(key, data=dict(data))

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        async with self.sessions() as session:
            return await session.scalar(select(FsmState.data).where(FsmState.key == self._key(key))) or {}

    async def close(self) -> None:
        """Пулом соединений владеет приложение."""
