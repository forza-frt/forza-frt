"""Настройки приложения. Секреты берутся только из окружения / файла .env."""
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["production", "development", "test"] = "production"
    bot_token: SecretStr = SecretStr("")
    database_url: str = "postgresql+asyncpg://colizeum:colizeum@localhost:5432/colizeum"
    admin_ids: Annotated[list[int], NoDecode] = []

    club_name: str = "Colizeum"
    timezone: str = "Europe/Moscow"
    currency: str = "₽"

    telegram_proxy: str = ""
    log_level: str = "INFO"
    log_dir: str = "logs"
    ocr_languages: str = "rus+eng"
    tesseract_cmd: str = ""

    @field_validator("admin_ids", mode="before")
    @classmethod
    def _split_ids(cls, value):
        if isinstance(value, str):
            return [int(part) for part in value.replace(";", ",").split(",") if part.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
