"""SQLite ma'lumotlar bazasi bilan ishlash moduli."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


@dataclass
class UserStats:
    user_id: int
    username: str | None
    full_name: str
    xp: int
    tests_completed: int
    total_answered: int
    total_correct: int
    best_streak: int
    current_streak: int
    mistakes_count: int
    level_breakdown: dict[str, tuple[int, int]]


@dataclass
class LeaderboardEntry:
    user_id: int
    full_name: str
    username: str | None
    xp: int
    total_correct: int
    total_answered: int


class Database:
    """Foydalanuvchilar, test natijalari va xatolar tarixini saqlovchi baza."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT NOT NULL,
                    xp INTEGER NOT NULL DEFAULT 0,
                    tests_completed INTEGER NOT NULL DEFAULT 0,
                    total_answered INTEGER NOT NULL DEFAULT 0,
                    total_correct INTEGER NOT NULL DEFAULT 0,
                    best_streak INTEGER NOT NULL DEFAULT 0,
                    current_streak INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS test_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    level TEXT NOT NULL,
                    category TEXT NOT NULL,
                    total_questions INTEGER NOT NULL,
                    correct_count INTEGER NOT NULL,
                    xp_earned INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                );

                CREATE TABLE IF NOT EXISTS mistakes (
                    user_id INTEGER NOT NULL,
                    question_id TEXT NOT NULL,
                    wrong_count INTEGER NOT NULL DEFAULT 1,
                    last_wrong_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, question_id),
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                );

                CREATE TABLE IF NOT EXISTS level_stats (
                    user_id INTEGER NOT NULL,
                    level TEXT NOT NULL,
                    answered INTEGER NOT NULL DEFAULT 0,
                    correct INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, level),
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                );
                """
            )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def upsert_user(
        self,
        user_id: int,
        full_name: str,
        username: str | None = None,
    ) -> None:
        now = self._now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, username, full_name, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    full_name = excluded.full_name,
                    updated_at = excluded.updated_at
                """,
                (user_id, username, full_name, now, now),
            )

    def record_answer(
        self,
        user_id: int,
        question_id: str,
        level: str,
        is_correct: bool,
        xp_gain: int = 0,
        remove_mistake_on_correct: bool = False,
    ) -> None:
        now = self._now()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT current_streak, best_streak FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO users (user_id, username, full_name, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (user_id, None, f"User {user_id}", now, now),
                )
                current_streak = 0
                best_streak = 0
            else:
                current_streak = row["current_streak"]
                best_streak = row["best_streak"]

            if is_correct:
                current_streak += 1
                best_streak = max(best_streak, current_streak)
                conn.execute(
                    """
                    UPDATE users
                    SET xp = xp + ?,
                        total_answered = total_answered + 1,
                        total_correct = total_correct + 1,
                        current_streak = ?,
                        best_streak = ?,
                        updated_at = ?
                    WHERE user_id = ?
                    """,
                    (xp_gain, current_streak, best_streak, now, user_id),
                )
                if remove_mistake_on_correct:
                    conn.execute(
                        "DELETE FROM mistakes WHERE user_id = ? AND question_id = ?",
                        (user_id, question_id),
                    )
            else:
                conn.execute(
                    """
                    UPDATE users
                    SET total_answered = total_answered + 1,
                        current_streak = 0,
                        updated_at = ?
                    WHERE user_id = ?
                    """,
                    (now, user_id),
                )
                conn.execute(
                    """
                    INSERT INTO mistakes (user_id, question_id, wrong_count, last_wrong_at)
                    VALUES (?, ?, 1, ?)
                    ON CONFLICT(user_id, question_id) DO UPDATE SET
                        wrong_count = mistakes.wrong_count + 1,
                        last_wrong_at = excluded.last_wrong_at
                    """,
                    (user_id, question_id, now),
                )

            conn.execute(
                """
                INSERT INTO level_stats (user_id, level, answered, correct)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(user_id, level) DO UPDATE SET
                    answered = level_stats.answered + 1,
                    correct = level_stats.correct + excluded.correct
                """,
                (user_id, level, 1 if is_correct else 0),
            )

    def record_test_completion(
        self,
        user_id: int,
        level: str,
        category: str,
        total_questions: int,
        correct_count: int,
        xp_earned: int,
    ) -> None:
        now = self._now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET tests_completed = tests_completed + 1,
                    updated_at = ?
                WHERE user_id = ?
                """,
                (now, user_id),
            )
            conn.execute(
                """
                INSERT INTO test_results
                    (user_id, level, category, total_questions, correct_count, xp_earned, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, level, category, total_questions, correct_count, xp_earned, now),
            )

    def get_mistake_ids(self, user_id: int) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT question_id
                FROM mistakes
                WHERE user_id = ?
                ORDER BY last_wrong_at DESC
                """,
                (user_id,),
            ).fetchall()
        return [r["question_id"] for r in rows]

    def get_user_stats(self, user_id: int) -> UserStats | None:
        with self._connect() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if user is None:
                return None

            mistakes_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM mistakes WHERE user_id = ?",
                (user_id,),
            ).fetchone()

            level_rows = conn.execute(
                "SELECT level, answered, correct FROM level_stats WHERE user_id = ?",
                (user_id,),
            ).fetchall()

        breakdown = {r["level"]: (r["answered"], r["correct"]) for r in level_rows}
        return UserStats(
            user_id=user["user_id"],
            username=user["username"],
            full_name=user["full_name"],
            xp=user["xp"],
            tests_completed=user["tests_completed"],
            total_answered=user["total_answered"],
            total_correct=user["total_correct"],
            best_streak=user["best_streak"],
            current_streak=user["current_streak"],
            mistakes_count=mistakes_row["cnt"] if mistakes_row else 0,
            level_breakdown=breakdown,
        )

    def get_leaderboard(self, limit: int = 10) -> list[LeaderboardEntry]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_id, full_name, username, xp, total_correct, total_answered
                FROM users
                WHERE total_answered > 0
                ORDER BY xp DESC, total_correct DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            LeaderboardEntry(
                user_id=r["user_id"],
                full_name=r["full_name"],
                username=r["username"],
                xp=r["xp"],
                total_correct=r["total_correct"],
                total_answered=r["total_answered"],
            )
            for r in rows
        ]

    def reset_user_mistakes(self, user_id: int) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM mistakes WHERE user_id = ?", (user_id,))
            return cur.rowcount
