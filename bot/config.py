"""Konfiguratsiya, darajalar, bo'limlar va unvonlar."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
_raw_db_path = os.getenv("DATABASE_PATH", "data/bot.db").strip()
DATABASE_PATH: Path = (
    Path(_raw_db_path)
    if Path(_raw_db_path).is_absolute()
    else BASE_DIR / _raw_db_path
)
QUESTIONS_PATH: Path = Path(__file__).resolve().parent / "data" / "questions.json"

LEVELS: dict[str, dict[str, str]] = {
    "kana": {
        "title": "あ Kana (Hiragana & Katakana)",
        "short": "Kana",
        "description": "Yapon alifbolari — Hiragana va Katakana asoslari",
    },
    "N5": {
        "title": "🌸 Boshlang'ich (N5)",
        "short": "N5",
        "description": "Asosiy lug'at, iboralar, grammatika va oddiy gaplar",
    },
    "N4": {
        "title": "⛩️ O'rta-boshlang'ich (N4)",
        "short": "N4",
        "description": "Kengaytirilgan fe'l shakllari, so'z boyligi va suhbat",
    },
    "N3": {
        "title": "🏯 O'rta daraja (N3)",
        "short": "N3",
        "description": "O'rta daraja grammatika, murakkab iboralar va so'zlar",
    },
    "all": {
        "title": "🎲 Aralash (Barcha darajalar)",
        "short": "Aralash",
        "description": "Kana, N5, N4 va N3 dan tasodifiy savollar",
    },
}

CATEGORIES: dict[str, str] = {
    "all": "📦 Barcha bo'limlar",
    "kana": "あ Kana (Alifbo)",
    "vocabulary": "📖 Lug'at (So'z boyligi)",
    "phrases": "💬 Iboralar va suhbat",
    "grammar": "📐 Grammatika",
    "reading": "📝 O'qish va tushunish",
}

XP_PER_CORRECT: dict[str, int] = {
    "kana": 10,
    "N5": 15,
    "N4": 20,
    "N3": 30,
}

RANKS: list[tuple[int, str]] = [
    (0, "🌱 Shogird (Deshi)"),
    (100, "🎋 Boshlovchi (Shoshinsha)"),
    (300, "🌸 N5 Bilimdoni"),
    (700, "⛩️ N4 Ustasi"),
    (1500, "🏯 N3 Mutaxassisi"),
    (3000, "🐉 Yapon tili Senseyi"),
]


def get_rank(xp: int) -> str:
    """XP balliga qarab foydalanuvchi unvonini qaytaradi."""
    current = RANKS[0][1]
    for threshold, title in RANKS:
        if xp >= threshold:
            current = title
    return current


def get_next_rank_info(xp: int) -> tuple[str, int] | None:
    """Keyingi unvon va unga qolgan XP ni qaytaradi (yoki None)."""
    for threshold, title in RANKS:
        if xp < threshold:
            return title, threshold - xp
    return None
