"""Хранилище SQLite для бота сообщества PROSTO (PRST)."""
from __future__ import annotations

import sqlite3
import time
from typing import Any, Dict, Optional


class Database:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    telegram_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    wallet_address TEXT,
                    linked_at INTEGER,
                    last_balance REAL,
                    last_balance_checked_at INTEGER,
                    club_invite_issued_at INTEGER,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS airdrop_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER NOT NULL,
                    activity_type TEXT NOT NULL,
                    note TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (telegram_id) REFERENCES users (telegram_id)
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_airdrop_active
                    ON airdrop_requests (telegram_id, activity_type)
                    WHERE status IN ('pending', 'approved');
                """
            )

    def close(self) -> None:
        self.conn.close()

    def upsert_user(
        self,
        telegram_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
    ) -> None:
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO users (telegram_id, username, first_name, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(telegram_id) DO UPDATE SET
                    username = COALESCE(excluded.username, users.username),
                    first_name = COALESCE(excluded.first_name, users.first_name)
                """,
                (telegram_id, username, first_name, now),
            )

    def set_wallet(self, telegram_id: int, wallet_address: str) -> None:
        now = int(time.time())
        self.upsert_user(telegram_id)
        with self.conn:
            self.conn.execute(
                """
                UPDATE users
                SET wallet_address = ?, linked_at = ?, last_balance = NULL, last_balance_checked_at = NULL
                WHERE telegram_id = ?
                """,
                (wallet_address, now, telegram_id),
            )

    def get_user(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute(
            "SELECT * FROM users WHERE telegram_id = ?",
            (telegram_id,),
        ).fetchone()
        return dict(row) if row else None

    def update_balance(self, telegram_id: int, balance: float) -> None:
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                """
                UPDATE users
                SET last_balance = ?, last_balance_checked_at = ?
                WHERE telegram_id = ?
                """,
                (balance, now, telegram_id),
            )

    def mark_club_invite_issued(self, telegram_id: int) -> None:
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                "UPDATE users SET club_invite_issued_at = ? WHERE telegram_id = ?",
                (now, telegram_id),
            )

    def create_airdrop_request(
        self,
        telegram_id: int,
        activity_type: str,
        note: str,
    ) -> tuple[bool, str]:
        """Создаёт заявку на бесплатную раздачу с защитой от дублей.

        Возвращает (created, reason).
        """
        self.upsert_user(telegram_id)
        activity_key = (activity_type or "general").strip().lower()[:64]
        clean_note = (note or "").strip()[:500]
        if not clean_note:
            return False, "empty_note"

        now = int(time.time())
        try:
            with self.conn:
                self.conn.execute(
                    """
                    INSERT INTO airdrop_requests (telegram_id, activity_type, note, status, created_at)
                    VALUES (?, ?, ?, 'pending', ?)
                    """,
                    (telegram_id, activity_key, clean_note, now),
                )
            return True, "created"
        except sqlite3.IntegrityError:
            return False, "duplicate"

    def list_pending_airdrops(self, limit: int = 20) -> list[Dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT a.id, a.telegram_id, u.username, u.wallet_address, a.activity_type, a.note, a.created_at
            FROM airdrop_requests a
            LEFT JOIN users u ON u.telegram_id = a.telegram_id
            WHERE a.status = 'pending'
            ORDER BY a.created_at ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def update_airdrop_status(self, request_id: int, status: str) -> bool:
        """Обновляет статус заявки на раздачу (approved / rejected)."""
        if status not in ("approved", "rejected"):
            raise ValueError("Invalid airdrop status")
        with self.conn:
            cur = self.conn.execute(
                "UPDATE airdrop_requests SET status = ? WHERE id = ? AND status = 'pending'",
                (status, int(request_id)),
            )
            return cur.rowcount > 0

    def get_stats(self, min_club_balance: float) -> Dict[str, int]:
        total_users = self.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        linked_wallets = self.conn.execute(
            "SELECT COUNT(*) FROM users WHERE wallet_address IS NOT NULL AND wallet_address != ''"
        ).fetchone()[0]
        club_eligible = self.conn.execute(
            "SELECT COUNT(*) FROM users WHERE COALESCE(last_balance, 0) >= ?",
            (min_club_balance,),
        ).fetchone()[0]
        pending_airdrops = self.conn.execute(
            "SELECT COUNT(*) FROM airdrop_requests WHERE status = 'pending'"
        ).fetchone()[0]
        approved_airdrops = self.conn.execute(
            "SELECT COUNT(*) FROM airdrop_requests WHERE status = 'approved'"
        ).fetchone()[0]
        return {
            "total_users": int(total_users),
            "linked_wallets": int(linked_wallets),
            "club_eligible": int(club_eligible),
            "pending_airdrops": int(pending_airdrops),
            "approved_airdrops": int(approved_airdrops),
        }
