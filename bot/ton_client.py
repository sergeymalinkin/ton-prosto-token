"""Клиент публичного TON API (tonapi.io) с валидацией адресов и кэшем."""
from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Dict, Optional, Tuple

# User-friendly адрес TON: 48 символов base64url (UQ..., EQ..., kQ..., 0Q...)
_FRIENDLY_RE = re.compile(r"^(?:EQ|UQ|kQ|0Q)[A-Za-z0-9_-]{46}$")
# Raw адрес TON: workchain:64 hex-символа
_RAW_STRICT_RE = re.compile(r"^(?:0|-1):[0-9a-fA-F]{64}$")


def is_valid_ton_address(address: str) -> bool:
    """Проверяет синтаксис адреса TON (user-friendly или raw)."""
    if not address:
        return False
    clean = address.strip()
    return bool(_FRIENDLY_RE.match(clean) or _RAW_STRICT_RE.match(clean))


def format_raw_balance(raw_amount: str | int, decimals: int = 9) -> float:
    """Переводит целое количество (с учётом decimals) в обычное число монет."""
    try:
        value = int(str(raw_amount))
    except (TypeError, ValueError):
        return 0.0
    if value <= 0:
        return 0.0
    return value / (10 ** decimals)


def passes_club_threshold(balance: float, min_club_balance: float) -> bool:
    """Проверяет, проходит ли баланс порог входа в закрытый клуб."""
    return float(balance) >= float(min_club_balance)


class TonApiError(Exception):
    """Ошибка обращения к публичному TON API."""


class TonClient:
    def __init__(
        self,
        api_base: str,
        jetton_master: str,
        decimals: int = 9,
        api_key: str = "",
        cache_ttl_seconds: int = 60,
        timeout_seconds: int = 12,
        socks_proxy: str = "",
        fetcher: Optional[Callable[[str, Dict[str, str]], dict]] = None,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.jetton_master = jetton_master.strip()
        self.decimals = decimals
        self.api_key = api_key.strip()
        self.cache_ttl_seconds = cache_ttl_seconds
        self.timeout_seconds = timeout_seconds
        self.socks_proxy = socks_proxy.strip()
        self._fetcher = fetcher or self._default_fetch
        self._cache: Dict[str, Tuple[float, float]] = {}

    def _default_fetch(self, url: str, headers: Dict[str, str]) -> dict:
        if self.socks_proxy:
            cmd = [
                "curl", "-sS", "-w", "\n%{http_code}",
                "--max-time", str(self.timeout_seconds),
                "-x", self.socks_proxy,
            ]
            for k, v in headers.items():
                cmd.extend(["-H", f"{k}: {v}"])
            cmd.append(url)
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout_seconds + 5)
            except (OSError, subprocess.SubprocessError) as exc:
                raise TonApiError(str(exc)) from exc
            if proc.returncode != 0:
                raise TonApiError(proc.stderr.strip() or f"curl exit {proc.returncode}")
            body, _, code_str = proc.stdout.rpartition("\n")
            if code_str.strip() == "404":
                return {"balance": "0"}
            if not code_str.strip().startswith("2"):
                raise TonApiError(f"HTTP {code_str.strip()}")
            try:
                return json.loads(body)
            except json.JSONDecodeError as exc:
                raise TonApiError(str(exc)) from exc

        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return {"balance": "0"}
            raise TonApiError(f"HTTP {exc.code}: {exc.reason}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise TonApiError(str(exc)) from exc

    def get_jetton_balance(self, wallet_address: str, use_cache: bool = True) -> float:
        """Возвращает баланс токена PROSTO на адресе пользователя."""
        clean = wallet_address.strip()
        if not is_valid_ton_address(clean):
            raise ValueError("Некорректный адрес TON")

        now = time.monotonic()
        if use_cache and clean in self._cache:
            cached_at, cached_val = self._cache[clean]
            if now - cached_at < self.cache_ttl_seconds:
                return cached_val

        enc_wallet = urllib.parse.quote(clean, safe="")
        enc_master = urllib.parse.quote(self.jetton_master, safe="")
        url = f"{self.api_base}/v2/accounts/{enc_wallet}/jettons/{enc_master}"

        headers = {"Accept": "application/json", "User-Agent": "ton-prosto-club-bot/1.0"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        data = self._fetcher(url, headers)
        raw_balance = data.get("balance", "0") if isinstance(data, dict) else "0"
        balance = format_raw_balance(raw_balance, decimals=self.decimals)
        self._cache[clean] = (now, balance)
        return balance

    def get_jetton_info(self) -> dict:
        """Возвращает базовую информацию о контракте токена."""
        enc_master = urllib.parse.quote(self.jetton_master, safe="")
        url = f"{self.api_base}/v2/jettons/{enc_master}"
        headers = {"Accept": "application/json", "User-Agent": "ton-prosto-club-bot/1.0"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return self._fetcher(url, headers)
