"""Конфигурация Telegram-бота сообщества PROSTO (PRST).

Все секреты читаются только из переменных окружения (.env).
В репозитории никогда не хранятся токены, seed-фразы и приватные ключи.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

DISCLAIMER = (
    "Токен является клубным и экспериментальным цифровым знаком сообщества. "
    "Не является платёжным средством, ценной бумагой или инвестиционной "
    "рекомендацией и не гарантирует финансовой доходности."
)


@dataclass(frozen=True)
class Config:
    bot_token: str
    owner_id: int
    jetton_master: str
    ton_api_base: str
    ton_api_key: str
    club_chat_id: str
    min_club_balance: float
    decimals: int
    db_path: str
    cache_ttl_seconds: int
    token_symbol: str
    token_name: str
    socks_proxy: str = ""
    disclaimer: str = DISCLAIMER

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            bot_token=os.environ.get("BOT_TOKEN", "").strip(),
            owner_id=int(os.environ.get("OWNER_ID", "0") or "0"),
            jetton_master=os.environ.get(
                "JETTON_MASTER",
                "kQCFfD7P6zzKdb1cWD59It4GRJ7oYWOwWQ9J6et9IAntAe9w",
            ).strip(),
            ton_api_base=os.environ.get(
                "TON_API_BASE",
                "https://testnet.tonapi.io",
            ).strip().rstrip("/"),
            ton_api_key=os.environ.get("TON_API_KEY", "").strip(),
            club_chat_id=os.environ.get("CLUB_CHAT_ID", "").strip(),
            min_club_balance=float(os.environ.get("MIN_CLUB_BALANCE", "100") or "100"),
            decimals=int(os.environ.get("TOKEN_DECIMALS", "9") or "9"),
            db_path=os.environ.get("DB_PATH", "ton_club_bot.db").strip(),
            cache_ttl_seconds=int(os.environ.get("CACHE_TTL_SECONDS", "60") or "60"),
            token_symbol=os.environ.get("TOKEN_SYMBOL", "PRST").strip(),
            token_name=os.environ.get("TOKEN_NAME", "PROSTO").strip(),
            socks_proxy=os.environ.get("SOCKS_PROXY", "").strip(),
        )
