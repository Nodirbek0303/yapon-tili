"""QuizEngine va QuizSession uchun testlar."""

import random

from bot.config import QUESTIONS_PATH
from bot.quiz_engine import QuestionBank, format_progress_bar, get_result_feedback


def test_option_shuffling_preserves_correct_answer() -> None:
    bank = QuestionBank(QUESTIONS_PATH)
    q = bank.questions[0]
    expected_answer = q.options[q.correct_index]

    rng = random.Random(42)
    prepared = bank.prepare_question(q, shuffle_options=True, rng=rng)
    assert prepared.options[prepared.correct_index] == expected_answer
    assert set(prepared.options) == set(q.options)


def test_session_lifecycle_and_scoring() -> None:
    bank = QuestionBank(QUESTIONS_PATH)
    session = bank.create_session(
        user_id=99,
        level="N5",
        category="grammar",
        count=3,
        rng=random.Random(7),
    )
    assert session.total == 3
    assert not session.is_finished

    q1 = session.current_question
    assert q1 is not None
    ok, xp = session.submit_answer(q1.correct_index)
    assert ok is True
    assert xp == 15
    assert session.advance() is True

    q2 = session.current_question
    assert q2 is not None
    wrong_idx = (q2.correct_index + 1) % 4
    ok2, xp2 = session.submit_answer(wrong_idx)
    assert ok2 is False
    assert xp2 == 0
    assert session.wrong_question_ids == [q2.source.id]
    assert session.advance() is True

    q3 = session.current_question
    assert q3 is not None
    session.submit_answer(q3.correct_index)
    assert session.advance() is False
    assert session.is_finished is True
    assert session.correct_count == 2
    assert session.wrong_count == 1
    assert session.xp_earned == 30


def test_mistake_session_and_helpers() -> None:
    bank = QuestionBank(QUESTIONS_PATH)
    ms = bank.create_mistake_session(user_id=1, mistake_ids=["kana_001", "n4_001", "unknown_id"])
    assert ms.is_mistake_mode is True
    assert ms.total == 2
    assert format_progress_bar(5, 10) == "[▓▓▓▓▓░░░░░]"
    assert "Kanpeki" in get_result_feedback(100)
