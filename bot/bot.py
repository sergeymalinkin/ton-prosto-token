"""Telegram-бот сообщества PROSTO (PRST) — Python 3 stdlib + SQLite."""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional

try:
    from .config import Config
    from .db import Database
    from .ton_client import TonApiError, TonClient, is_valid_ton_address, passes_club_threshold
except ImportError:
    from config import Config
    from db import Database
    from ton_client import TonApiError, TonClient, is_valid_ton_address, passes_club_threshold

LOG = logging.getLogger("ton_club_bot")


def _format_num(value: float) -> str:
    if value == int(value):
        return f"{int(value):,}".replace(",", " ")
    return f"{value:,.2f}".replace(",", " ")


def build_main_keyboard(is_owner: bool = False) -> Dict[str, Any]:
    rows = [
        [{"text": "🔗 Привязать кошелёк"}, {"text": "💰 Мой баланс"}],
        [{"text": "🚪 Закрытый клуб"}, {"text": "🎁 Заявка на раздачу"}],
    ]
    if is_owner:
        rows.append([{"text": "📋 Очередь"}, {"text": "📊 Статистика"}])
    return {
        "keyboard": rows,
        "resize_keyboard": True,
    }


def build_jetton_transfer_url(
    recipient: str,
    jetton_master: str,
    amount_tokens: float,
    decimals: int = 9,
) -> str:
    """HTTPS deep-link для Tonkeeper с предзаполненным переводом Jetton."""
    raw_amount = int(round(float(amount_tokens) * (10 ** decimals)))
    return (
        f"https://app.tonkeeper.com/transfer/{recipient.strip()}"
        f"?jetton={jetton_master.strip()}&amount={raw_amount}"
    )


def build_airdrop_inline_keyboard(
    req_id: int,
    wallet_address: str = "",
    jetton_master: str = "",
    decimals: int = 9,
) -> Dict[str, Any]:
    rows = []
    if is_valid_ton_address(wallet_address) and jetton_master:
        rows.append(
            [
                {
                    "text": "💸 50 PRST",
                    "url": build_jetton_transfer_url(wallet_address, jetton_master, 50, decimals),
                },
                {
                    "text": "💸 100 PRST",
                    "url": build_jetton_transfer_url(wallet_address, jetton_master, 100, decimals),
                },
            ]
        )
    rows.append(
        [
            {"text": f"✅ Отправил #{req_id}", "callback_data": f"approve:{req_id}"},
            {"text": f"❌ Отклонить #{req_id}", "callback_data": f"reject:{req_id}"},
        ]
    )
    return {"inline_keyboard": rows}


class BotHandlers:
    """Чистая логика обработки сообщений (удобно покрывать unit-тестами)."""

    def __init__(
        self,
        config: Config,
        db: Database,
        ton: TonClient,
        invite_creator: Optional[Callable[[], str]] = None,
    ) -> None:
        self.config = config
        self.db = db
        self.ton = ton
        self._invite_creator = invite_creator

    def handle_text(
        self,
        user_id: int,
        text: str,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
    ) -> str:
        self.db.upsert_user(user_id, username=username, first_name=first_name)
        msg = (text or "").strip()

        if msg in ("/start", "/help"):
            return self._cmd_start()

        if msg == "🔗 Привязать кошелёк" or msg == "/wallet":
            return (
                "Отправь свой адрес TON одной строкой:\n"
                "<code>/wallet UQ...</code>\n\n"
                "Seed-фразу (12/24 слова) и приватные ключи бот <b>никогда</b> не спрашивает."
            )

        if msg.startswith("/wallet "):
            address = msg.split(None, 1)[1].strip()
            return self._cmd_set_wallet(user_id, address)

        if is_valid_ton_address(msg):
            return self._cmd_set_wallet(user_id, msg)

        if msg in ("/balance", "💰 Мой баланс"):
            return self._cmd_balance(user_id)

        if msg in ("/club", "🚪 Закрытый клуб"):
            return self._cmd_club(user_id)

        if msg in ("/airdrop", "airdrop", "🎁 Заявка на раздачу"):
            return self._cmd_airdrop(user_id, "хочу попробовать PROSTO")

        if msg.startswith("/airdrop "):
            note = msg.split(None, 1)[1].strip()
            return self._cmd_airdrop(user_id, note)

        if msg.lower().startswith("airdrop "):
            note = msg.split(None, 1)[1].strip()
            return self._cmd_airdrop(user_id, note)

        if msg in ("/stats", "📊 Статистика"):
            return self._cmd_stats(user_id)

        if msg in ("/queue", "📋 Очередь"):
            return self._cmd_queue(user_id)

        if msg.startswith("/approve "):
            return self._cmd_airdrop_decision(user_id, msg.split(None, 1)[1].strip(), "approved")

        if msg.startswith("/reject "):
            return self._cmd_airdrop_decision(user_id, msg.split(None, 1)[1].strip(), "rejected")

        return (
            "Не понял команду. Выбери кнопку ниже или нажми /help."
        )

    def _cmd_start(self) -> str:
        return (
            f"<b>{self.config.token_name} ({self.config.token_symbol})</b> — клубный знак сообщества Сергея Малинкина на TON.\n\n"
            "• Без допечатки (права админа отозваны навсегда)\n"
            "• Бесплатные раздачи за активность и участие\n"
            f"• Пропуск в закрытый клуб от <b>{_format_num(self.config.min_club_balance)} {self.config.token_symbol}</b>\n\n"
            "Выбери действие кнопками ниже.\n\n"
            f"<i>{self.config.disclaimer}</i>"
        )

    def _cmd_set_wallet(self, user_id: int, address: str) -> str:
        if not is_valid_ton_address(address):
            return (
                "Похоже, адрес TON указан с ошибкой.\n"
                "Он должен начинаться на <code>UQ</code>, <code>EQ</code>, <code>kQ</code> или <code>0Q</code> (48 символов)."
            )
        self.db.set_wallet(user_id, address)
        return (
            f"Кошелёк привязан:\n<code>{address}</code>\n\n"
            "Теперь можно проверить баланс кнопкой «💰 Мой баланс»."
        )

    def _cmd_balance(self, user_id: int) -> str:
        user = self.db.get_user(user_id)
        if not user or not user.get("wallet_address"):
            return "Сначала привяжи кошелёк: отправь <code>/wallet UQ...</code>"
        wallet = user["wallet_address"]
        try:
            balance = self.ton.get_jetton_balance(wallet)
        except TonApiError as exc:
            LOG.warning("TON API error for %s: %s", wallet, exc)
            return "Не удалось связаться с TON API. Попробуй чуть позже."

        self.db.update_balance(user_id, balance)
        status = (
            "✅ Порог клуба пройден!"
            if passes_club_threshold(balance, self.config.min_club_balance)
            else f"До закрытого клуба нужно минимум {_format_num(self.config.min_club_balance)} {self.config.token_symbol}."
        )
        return (
            f"Твой баланс: <b>{_format_num(balance)} {self.config.token_symbol}</b>\n"
            f"Адрес: <code>{wallet}</code>\n\n{status}"
        )

    def _cmd_club(self, user_id: int) -> str:
        user = self.db.get_user(user_id)
        if not user or not user.get("wallet_address"):
            return "Сначала привяжи кошелёк: отправь <code>/wallet UQ...</code>"
        wallet = user["wallet_address"]
        try:
            balance = self.ton.get_jetton_balance(wallet)
        except TonApiError:
            return "Не удалось проверить баланс в TON API. Попробуй через минуту."

        self.db.update_balance(user_id, balance)
        if not passes_club_threshold(balance, self.config.min_club_balance):
            return (
                f"Сейчас на кошельке <b>{_format_num(balance)} {self.config.token_symbol}</b>.\n"
                f"Вход в закрытый клуб открывается от <b>{_format_num(self.config.min_club_balance)} {self.config.token_symbol}</b>."
            )

        if not self._invite_creator:
            return (
                f"✅ Баланс <b>{_format_num(balance)} {self.config.token_symbol}</b> подтверждён!\n"
                "Закрытый чат скоро подключим — одноразовая ссылка появится здесь."
            )

        try:
            link = self._invite_creator()
        except Exception as exc:  # pragma: no cover - network safety
            LOG.error("Failed to create invite link: %s", exc)
            return "Баланс подтверждён, но не удалось выдать ссылку. Напиши администратору."

        self.db.mark_club_invite_issued(user_id)
        return (
            f"✅ Доступ подтверждён ({_format_num(balance)} {self.config.token_symbol})!\n"
            f"Твоя одноразовая ссылка в клуб:\n{link}"
        )

    def _cmd_airdrop(self, user_id: int, note: str) -> str:
        user = self.db.get_user(user_id)
        if not user or not user.get("wallet_address"):
            return (
                "Сначала привяжи свой кошелёк TON (кнопка «🔗 Привязать кошелёк»), "
                "а потом снова нажми «🎁 Заявка на раздачу»."
            )
        created, reason = self.db.create_airdrop_request(user_id, "community_activity", note)
        if reason == "empty_note":
            return "Опиши коротко свою активность после команды <code>/airdrop ...</code>"
        if not created and reason == "duplicate":
            return "У тебя уже есть активная заявка в очереди ✅ Дождись ручной проверки владельцем."
        return (
            "Заявка на бесплатную раздачу принята ✅\n"
            f"Кошелёк: <code>{user['wallet_address']}</code>\n"
            "Владелец проверит заявку и отправит монеты вручную.\n\n"
            f"<i>{self.config.disclaimer}</i>"
        )

    def _cmd_stats(self, user_id: int) -> str:
        if self.config.owner_id and user_id != self.config.owner_id:
            return "Команда /stats доступна только владельцу."
        s = self.db.get_stats(self.config.min_club_balance)
        return (
            f"<b>Статистика {self.config.token_name} ({self.config.token_symbol})</b>\n"
            f"• Участников всего: <b>{s['total_users']}</b>\n"
            f"• Привязали кошелёк: <b>{s['linked_wallets']}</b>\n"
            f"• Прошли порог клуба (≥{_format_num(self.config.min_club_balance)}): <b>{s['club_eligible']}</b>\n"
            f"• Заявок в очереди: <b>{s['pending_airdrops']}</b>\n"
            f"• Одобрено раздач: <b>{s['approved_airdrops']}</b>"
        )

    def _is_owner(self, user_id: int) -> bool:
        return bool(self.config.owner_id and user_id == self.config.owner_id)

    def _cmd_queue(self, user_id: int) -> str:
        if self.config.owner_id and not self._is_owner(user_id):
            return "Команда /queue доступна только владельцу."
        rows = self.db.list_pending_airdrops(limit=20)
        if not rows:
            return "Очередь заявок на раздачу пока пуста."
        lines = ["<b>Очередь на раздачу:</b>"]
        for r in rows:
            who = f"@{r['username']}" if r.get("username") else f"id:{r['telegram_id']}"
            wallet = r.get("wallet_address") or "кошелёк не привязан"
            note = (r.get("note") or "").replace("<", "&lt;").replace(">", "&gt;")
            lines.append(
                f"\n<b>#{r['id']}</b> · {who}\n"
                f"Адрес: <code>{wallet}</code>\n"
                f"За что: {note}\n"
                f"Отметить: <code>/approve {r['id']}</code> · <code>/reject {r['id']}</code>"
            )
        return "\n".join(lines)

    def _cmd_airdrop_decision(self, user_id: int, raw_id: str, new_status: str) -> str:
        if self.config.owner_id and not self._is_owner(user_id):
            return "Команда доступна только владельцу."
        if not raw_id.isdigit():
            return "Укажи номер заявки, например: <code>/approve 1</code>"
        req_id = int(raw_id)
        ok = self.db.update_airdrop_status(req_id, new_status)
        if not ok:
            return f"Заявка #{req_id} не найдена в активной очереди."
        label = "одобрена (отправлена) ✅" if new_status == "approved" else "отклонена"
        return f"Заявка #{req_id} {label}."


class TelegramApi:
    def __init__(self, token: str, socks_proxy: str = "") -> None:
        self.base = f"https://api.telegram.org/bot{token}"
        self.socks_proxy = socks_proxy.strip()

    def call(self, method: str, payload: Dict[str, Any], timeout: int = 35) -> Dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        if self.socks_proxy:
            cmd = [
                "curl", "-sS",
                "--max-time", str(timeout),
                "-x", self.socks_proxy,
                "-H", "Content-Type: application/json",
                "-X", "POST",
                "--data-binary", "@-",
                f"{self.base}/{method}",
            ]
            proc = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout + 5)
            if proc.returncode != 0:
                raise urllib.error.URLError(proc.stderr.decode("utf-8", "replace").strip() or f"curl exit {proc.returncode}")
            return json.loads(proc.stdout.decode("utf-8"))

        req = urllib.request.Request(
            f"{self.base}/{method}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def send_message(self, chat_id: int, text: str, reply_markup: Optional[Dict[str, Any]] = None) -> None:
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        self.call("sendMessage", payload, timeout=15)

    def answer_callback(self, callback_id: str, text: str) -> None:
        self.call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text}, timeout=15)

    def create_one_time_invite(self, chat_id: str) -> str:
        res = self.call(
            "createChatInviteLink",
            {"chat_id": chat_id, "member_limit": 1, "name": "PROSTO Club Pass"},
            timeout=15,
        )
        return str(res["result"]["invite_link"])


def run_polling() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = Config.from_env()
    if not cfg.bot_token:
        LOG.error("BOT_TOKEN не задан. Скопируй bot/.env.example в bot/.env и заполни локально.")
        sys.exit(1)

    db = Database(cfg.db_path)
    ton = TonClient(
        api_base=cfg.ton_api_base,
        jetton_master=cfg.jetton_master,
        decimals=cfg.decimals,
        api_key=cfg.ton_api_key,
        cache_ttl_seconds=cfg.cache_ttl_seconds,
        socks_proxy=cfg.socks_proxy,
    )
    tg = TelegramApi(cfg.bot_token, socks_proxy=cfg.socks_proxy)
    invite_fn = (lambda: tg.create_one_time_invite(cfg.club_chat_id)) if cfg.club_chat_id else None
    handlers = BotHandlers(cfg, db, ton, invite_creator=invite_fn)
    user_kb = build_main_keyboard(is_owner=False)
    owner_kb = build_main_keyboard(is_owner=True)

    offset = 0
    LOG.info("Бот %s (%s) запущен. Контракт: %s", cfg.token_name, cfg.token_symbol, cfg.jetton_master)
    while True:
        try:
            updates = tg.call("getUpdates", {"offset": offset, "timeout": 25}, timeout=35)
            for upd in updates.get("result", []):
                offset = upd["update_id"] + 1
                cb = upd.get("callback_query")
                if cb:
                    cb_user = cb.get("from", {})
                    cb_data = cb.get("data", "")
                    cb_chat_id = cb.get("message", {}).get("chat", {}).get("id")
                    if cb_data.startswith(("approve:", "reject:")):
                        action, raw_id = cb_data.split(":", 1)
                        new_status = "approved" if action == "approve" else "rejected"
                        res_text = handlers._cmd_airdrop_decision(cb_user.get("id", 0), raw_id, new_status)
                        tg.answer_callback(cb["id"], res_text[:190])
                        if cb_chat_id:
                            tg.send_message(cb_chat_id, res_text, reply_markup=owner_kb)
                    continue

                message = upd.get("message")
                if not message or "text" not in message:
                    continue
                if message.get("chat", {}).get("type") != "private":
                    continue
                user = message.get("from", {})
                uid = user["id"]
                chat_id = message["chat"]["id"]
                is_owner = bool(cfg.owner_id and uid == cfg.owner_id)
                kb = owner_kb if is_owner else user_kb
                text = message["text"]

                # Отдельная кнопка «Очередь» для владельца с inline-кнопками под каждой заявкой
                if is_owner and text.strip() in ("/queue", "📋 Очередь"):
                    pending = db.list_pending_airdrops(limit=20)
                    if not pending:
                        tg.send_message(chat_id, "Очередь заявок на раздачу пока пуста.", reply_markup=owner_kb)
                    else:
                        for r in pending:
                            who = f"@{r['username']}" if r.get("username") else f"id:{r['telegram_id']}"
                            wallet = r.get("wallet_address") or "кошелёк не привязан"
                            note = (r.get("note") or "").replace("<", "&lt;").replace(">", "&gt;")
                            card = (
                                f"<b>Заявка #{r['id']}</b> · {who}\n"
                                f"Адрес: <code>{wallet}</code>\n"
                                f"За что: {note}"
                            )
                            tg.send_message(
                                chat_id,
                                card,
                                reply_markup=build_airdrop_inline_keyboard(
                                    r["id"],
                                    wallet_address=r.get("wallet_address") or "",
                                    jetton_master=cfg.jetton_master,
                                    decimals=cfg.decimals,
                                ),
                            )
                    continue

                prev_pending = {r["id"] for r in db.list_pending_airdrops(limit=100)}
                reply = handlers.handle_text(
                    user_id=uid,
                    text=text,
                    username=user.get("username"),
                    first_name=user.get("first_name"),
                )
                tg.send_message(chat_id, reply, reply_markup=kb)

                # Мгновенное уведомление владельцу о новой заявке
                if cfg.owner_id:
                    now_pending = db.list_pending_airdrops(limit=100)
                    for r in now_pending:
                        if r["id"] not in prev_pending:
                            who = f"@{r['username']}" if r.get("username") else f"id:{r['telegram_id']}"
                            wallet = r.get("wallet_address") or "кошелёк не привязан"
                            note = (r.get("note") or "").replace("<", "&lt;").replace(">", "&gt;")
                            alert = (
                                f"<b>🆕 Новая заявка #{r['id']}</b> · {who}\n"
                                f"Адрес: <code>{wallet}</code>\n"
                                f"За что: {note}"
                            )
                            tg.send_message(
                                cfg.owner_id,
                                alert,
                                reply_markup=build_airdrop_inline_keyboard(
                                    r["id"],
                                    wallet_address=r.get("wallet_address") or "",
                                    jetton_master=cfg.jetton_master,
                                    decimals=cfg.decimals,
                                ),
                            )
        except urllib.error.URLError as exc:
            LOG.warning("Network error: %s", exc)
            time.sleep(3)
        except KeyboardInterrupt:
            LOG.info("Остановка бота.")
            break
        except Exception as exc:
            LOG.exception("Unexpected error: %s", exc)
            time.sleep(3)
    db.close()


if __name__ == "__main__":
    run_polling()
