from __future__ import annotations

import secrets
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Telegram Bot
    bot_token: str = Field(default="", alias="BOT_TOKEN")
    admin_ids: str = Field(default="", alias="ADMIN_IDS")
    notify_chat_id: str = Field(default="", alias="NOTIFY_CHAT_ID")
    bot_mode: Literal["polling", "webhook"] = Field(default="polling", alias="BOT_MODE")
    telegram_webhook_secret: str = Field(
        default="change-me-webhook-secret", alias="TELEGRAM_WEBHOOK_SECRET"
    )

    # Database
    database_url: str = Field(
        default="sqlite+aiosqlite:///./data/shop.db", alias="DATABASE_URL"
    )

    # Web Server & Admin Dashboard
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8080, alias="APP_PORT")
    public_base_url: str = Field(default="http://localhost:8080", alias="PUBLIC_BASE_URL")
    admin_web_user: str = Field(default="admin", alias="ADMIN_WEB_USER")
    admin_web_password: str = Field(default="admin123456", alias="ADMIN_WEB_PASSWORD")
    web_secret_key: str = Field(
        default_factory=lambda: secrets.token_hex(32), alias="WEB_SECRET_KEY"
    )
    web_cookie_secure: bool = Field(default=False, alias="WEB_COOKIE_SECURE")

    # VietQR & Payment Webhooks
    bank_id: str = Field(default="MB", alias="BANK_ID")
    bank_account_no: str = Field(default="", alias="BANK_ACCOUNT_NO")
    bank_account_name: str = Field(default="", alias="BANK_ACCOUNT_NAME")
    payment_prefix: str = Field(default="NAP", alias="PAYMENT_PREFIX")
    min_deposit_amount: int = Field(default=10000, alias="MIN_DEPOSIT_AMOUNT")

    sepay_api_key: str = Field(default="", alias="SEPAY_API_KEY")
    payos_checksum_key: str = Field(default="", alias="PAYOS_CHECKSUM_KEY")
    casso_secure_token: str = Field(default="", alias="CASSO_SECURE_TOKEN")

    # Shop Defaults
    shop_name: str = Field(default="Shop Tự Động 24/7", alias="SHOP_NAME")
    support_username: str = Field(default="", alias="SUPPORT_USERNAME")
    referral_percent: int = Field(default=5, alias="REFERRAL_PERCENT")
    currency: str = Field(default="VND", alias="CURRENCY")
    timezone: str = Field(default="Asia/Ho_Chi_Minh", alias="TIMEZONE")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @property
    def admin_id_list(self) -> list[int]:
        ids: list[int] = []
        for raw in self.admin_ids.split(","):
            raw = raw.strip()
            if raw and raw.lstrip("-").isdigit():
                ids.append(int(raw))
        return ids

    @property
    def notify_chat_id_int(self) -> int | None:
        raw = self.notify_chat_id.strip()
        if raw and raw.lstrip("-").isdigit():
            return int(raw)
        return None

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def normalized_base_url(self) -> str:
        return self.public_base_url.rstrip("/")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
