"""questions.json faylining to'g'riligi va sifatini tekshiruvchi testlar."""

import re
from pathlib import Path

from bot.config import CATEGORIES, LEVELS, QUESTIONS_PATH
from bot.quiz_engine import QuestionBank

KANJI_PATTERN = re.compile(r"[\u4e00-\u9fff]")


def test_questions_load_and_count() -> None:
    bank = QuestionBank(QUESTIONS_PATH)
    assert len(bank.questions) >= 120


def test_questions_integrity_and_telegram_limits() -> None:
    bank = QuestionBank(QUESTIONS_PATH)
    seen_ids: set[str] = set()
    valid_levels = set(LEVELS.keys()) - {"all"}
    valid_categories = set(CATEGORIES.keys()) - {"all"}

    for q in bank.questions:
        assert q.id not in seen_ids, f"Takroriy ID: {q.id}"
        seen_ids.add(q.id)

        assert q.level in valid_levels, f"Noto'g'ri daraja {q.level} ({q.id})"
        assert q.category in valid_categories, f"Noto'g'ri bo'lim {q.category} ({q.id})"
        assert q.question.strip(), f"Bo'sh savol ({q.id})"
        assert len(q.question) <= 280, f"Savol juda uzun ({q.id})"

        assert len(q.options) == 4, f"4 ta variant bo'lishi shart ({q.id})"
        assert len(set(q.options)) == 4, f"Takroriy variantlar bor ({q.id})"
        for opt in q.options:
            assert opt.strip(), f"Bo'sh variant ({q.id})"
            assert len(opt) <= 100, f"Variant 100 belgidan oshmasligi kerak ({q.id})"

        assert 0 <= q.correct_index < 4, f"Noto'g'ri correct_index ({q.id})"
        assert q.explanation.strip(), f"Bo'sh izoh ({q.id})"
        assert len(q.explanation) <= 200, f"Izoh 200 belgidan oshmasligi kerak ({q.id})"


def test_no_kanji_characters_anywhere() -> None:
    """Barcha savollar va bot fayllari faqat Hiragana/Katakana/Romaji da ekanligini tekshiradi."""
    bot_dir = Path(__file__).resolve().parent.parent / "bot"
    for path in list(bot_dir.glob("*.py")) + [QUESTIONS_PATH]:
        content = path.read_text(encoding="utf-8")
        match = KANJI_PATTERN.search(content)
        assert match is None, f"{path.name} faylida iyeroglif topildi: {match.group(0)}"
