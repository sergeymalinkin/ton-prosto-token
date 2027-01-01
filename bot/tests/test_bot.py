"""Детерминированные unit-тесты для бота сообщества PROSTO (PRST)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot import BotHandlers, build_airdrop_inline_keyboard, build_jetton_transfer_url
from config import Config
from db import Database
from ton_client import (
    TonApiError,
    TonClient,
    format_raw_balance,
    is_valid_ton_address,
    passes_club_threshold,
)

VALID_TESTNET = "kQCFfD7P6zzKdb1cWD59It4GRJ7oYWOwWQ9J6et9IAntAe9w"
VALID_RAW = "0:4746558fdaf55042623e143ebffe41eef24c3be41b69b5b4bc2f5b9e541b3173"


class TestTonHelpers(unittest.TestCase):
    def test_valid_addresses(self) -> None:
        self.assertTrue(is_valid_ton_address(VALID_TESTNET))
        self.assertTrue(is_valid_ton_address(VALID_RAW))

    def test_invalid_addresses(self) -> None:
        for bad in ("", "not-an-address", "UQ123", "0x1234567890abcdef", "kQ" + "!" * 46):
            self.assertFalse(is_valid_ton_address(bad), f"Should reject: {bad}")

    def test_format_raw_balance(self) -> None:
        self.assertEqual(format_raw_balance("100000000000", 9), 100.0)
        self.assertEqual(format_raw_balance("0", 9), 0.0)
        self.assertEqual(format_raw_balance("invalid", 9), 0.0)
        self.assertAlmostEqual(format_raw_balance("123450000000", 9), 123.45)

    def test_club_threshold(self) -> None:
        self.assertFalse(passes_club_threshold(99.99, 100))
        self.assertTrue(passes_club_threshold(100, 100))
        self.assertTrue(passes_club_threshold(250, 100))

    def test_ton_client_cache_and_error(self) -> None:
        calls = {"n": 0}

        def fake_fetch(url: str, headers: dict) -> dict:
            calls["n"] += 1
            return {"balance": "150000000000"}

        client = TonClient(
            api_base="https://testnet.tonapi.io",
            jetton_master=VALID_TESTNET,
            cache_ttl_seconds=60,
            fetcher=fake_fetch,
        )
        self.assertEqual(client.get_jetton_balance(VALID_TESTNET), 150.0)
        self.assertEqual(client.get_jetton_balance(VALID_TESTNET), 150.0)
        self.assertEqual(calls["n"], 1)

        def fail_fetch(url: str, headers: dict) -> dict:
            raise TonApiError("timeout")

        broken = TonClient(
            api_base="https://testnet.tonapi.io",
            jetton_master=VALID_TESTNET,
            fetcher=fail_fetch,
        )
        with self.assertRaises(TonApiError):
            broken.get_jetton_balance(VALID_TESTNET)


class TestBotHandlers(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = Database(self.tmp.name)
        self.balance_map = {"raw": "150000000000"}

        def fake_fetch(url: str, headers: dict) -> dict:
            return {"balance": self.balance_map["raw"]}

        self.cfg = Config(
            bot_token="test-token",
            owner_id=42,
            jetton_master=VALID_TESTNET,
            ton_api_base="https://testnet.tonapi.io",
            ton_api_key="",
            club_chat_id="-100123",
            min_club_balance=100.0,
            decimals=9,
            db_path=self.tmp.name,
            cache_ttl_seconds=0,
            token_symbol="PRST",
            token_name="PROSTO",
        )
        self.ton = TonClient(
            api_base=self.cfg.ton_api_base,
            jetton_master=self.cfg.jetton_master,
            cache_ttl_seconds=0,
            fetcher=fake_fetch,
        )
        self.invites = 0

        def fake_invite() -> str:
            self.invites += 1
            return f"https://t.me/+invite{self.invites}"

        self.handlers = BotHandlers(self.cfg, self.db, self.ton, invite_creator=fake_invite)

    def tearDown(self) -> None:
        self.db.close()
        os.unlink(self.tmp.name)

    def test_start_contains_disclaimer(self) -> None:
        text = self.handlers.handle_text(10, "/start", username="alice")
        self.assertIn("PROSTO", text)
        self.assertIn("Не является платёжным средством", text)

    def test_wallet_balance_and_club_gating(self) -> None:
        self.assertIn("привязан", self.handlers.handle_text(10, f"/wallet {VALID_TESTNET}"))
        bal_msg = self.handlers.handle_text(10, "/balance")
        self.assertIn("150 PRST", bal_msg)
        club_msg = self.handlers.handle_text(10, "/club")
        self.assertIn("https://t.me/+invite1", club_msg)

        # Below threshold
        self.balance_map["raw"] = "50000000000"
        blocked_msg = self.handlers.handle_text(10, "/club")
        self.assertIn("от <b>100 PRST</b>", blocked_msg)
        self.assertEqual(self.invites, 1)

    def test_airdrop_antiduplicate_and_stats(self) -> None:
        # Without wallet — polite reminder
        no_wallet = self.handlers.handle_text(10, "🎁 Заявка на раздачу")
        self.assertIn("Сначала привяжи", no_wallet)

        self.handlers.handle_text(10, f"/wallet {VALID_TESTNET}")
        first = self.handlers.handle_text(10, "airdrop задал вопрос для выпуска")
        second = self.handlers.handle_text(10, "/airdrop повторная заявка")
        self.assertIn("принята", first)
        self.assertIn("уже есть активная заявка", second)

        denied = self.handlers.handle_text(10, "/stats")
        self.assertIn("только владельцу", denied)

        stats = self.handlers.handle_text(42, "/stats")
        self.assertIn("Участников всего: <b>2</b>", stats)
        self.assertIn("Заявок в очереди: <b>1</b>", stats)

    def test_queue_approve_reject_owner_only(self) -> None:
        self.handlers.handle_text(10, f"/wallet {VALID_TESTNET}", username="bob")
        self.handlers.handle_text(10, "/airdrop тест раздачи", username="bob")

        self.assertIn("только владельцу", self.handlers.handle_text(10, "/queue"))
        self.assertIn("только владельцу", self.handlers.handle_text(10, "/approve 1"))

        q = self.handlers.handle_text(42, "/queue")
        self.assertIn("#1", q)
        self.assertIn("@bob", q)
        self.assertIn(VALID_TESTNET, q)

        ok = self.handlers.handle_text(42, "/approve 1")
        self.assertIn("одобрена", ok)
        self.assertIn("пуста", self.handlers.handle_text(42, "/queue"))
        self.assertIn("не найдена", self.handlers.handle_text(42, "/reject 1"))

    def test_transfer_deeplink_buttons(self) -> None:
        url = build_jetton_transfer_url(VALID_TESTNET, VALID_TESTNET, 100, 9)
        self.assertTrue(url.startswith("https://app.tonkeeper.com/transfer/"))
        self.assertIn("amount=100000000000", url)
        kb = build_airdrop_inline_keyboard(1, wallet_address=VALID_TESTNET, jetton_master=VALID_TESTNET, decimals=9)
        self.assertEqual(len(kb["inline_keyboard"]), 2)
        self.assertEqual(kb["inline_keyboard"][0][1]["text"], "💸 100 PRST")


if __name__ == "__main__":
    unittest.main()
