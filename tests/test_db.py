"""SQLite Database moduli uchun testlar."""

from pathlib import Path

from bot.db import Database


def test_user_stats_and_streaks(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    db.upsert_user(101, "Ali Valiyev", "ali")

    db.record_answer(101, "n5_001", "N5", is_correct=True, xp_gain=15)
    db.record_answer(101, "n5_002", "N5", is_correct=True, xp_gain=15)
    db.record_answer(101, "n5_003", "N5", is_correct=False, xp_gain=0)
    db.record_test_completion(101, "N5", "all", 3, 2, 30)

    stats = db.get_user_stats(101)
    assert stats is not None
    assert stats.xp == 30
    assert stats.tests_completed == 1
    assert stats.total_answered == 3
    assert stats.total_correct == 2
    assert stats.best_streak == 2
    assert stats.current_streak == 0
    assert stats.mistakes_count == 1
    assert stats.level_breakdown["N5"] == (3, 2)
    assert db.get_mistake_ids(101) == ["n5_003"]


def test_mistake_removal_and_leaderboard(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    db.upsert_user(1, "Birinchi", "u1")
    db.upsert_user(2, "Ikkinchi", "u2")

    db.record_answer(1, "n5_001", "N5", is_correct=False, xp_gain=0)
    assert db.get_mistake_ids(1) == ["n5_001"]

    # Oddiy rejimda to'g'ri yechilsa saqlanib turadi, mistake rejimida o'chadi
    db.record_answer(1, "n5_001", "N5", is_correct=True, xp_gain=15, remove_mistake_on_correct=True)
    assert db.get_mistake_ids(1) == []

    db.record_answer(2, "n3_001", "N3", is_correct=True, xp_gain=30)
    top = db.get_leaderboard(limit=10)
    assert [e.user_id for e in top] == [2, 1]
