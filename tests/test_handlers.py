"""Handlerlar va ilova yig'ilishini tekshiruvchi testlar."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot.config import QUESTIONS_PATH
from bot.db import Database
from bot.handlers import callback_router, quiz_poll_command, start_command
from bot.main import _start_health_server, build_application
from bot.quiz_engine import QuestionBank


def _make_context(tmp_path: Path):
    db = Database(tmp_path / "handlers_test.db")
    bank = QuestionBank(QUESTIONS_PATH)
    return SimpleNamespace(
        bot_data={"db": db, "bank": bank, "sessions": {}},
        args=[],
    )


def _make_user():
    return SimpleNamespace(id=555, first_name="Ali", full_name="Ali Test", username="alitest")


def test_build_application_succeeds() -> None:
    app = build_application()
    assert app is not None
    assert len(app.bot_data["bank"].questions) >= 120


def test_start_and_full_quiz_flow(tmp_path: Path) -> None:
    async def _run() -> None:
        context = _make_context(tmp_path)
        user = _make_user()

        reply_mock = AsyncMock()
        start_update = SimpleNamespace(
            effective_user=user,
            effective_message=SimpleNamespace(reply_text=reply_mock),
            callback_query=None,
        )
        await start_command(start_update, context)
        assert reply_mock.await_count == 1
        assert "Konnichiwa" in reply_mock.call_args.kwargs["text"]

        # Testni boshlash (kana, all, 5 savol)
        edit_mock = AsyncMock()
        answer_mock = AsyncMock()

        def make_cb_update(data: str):
            return SimpleNamespace(
                effective_user=user,
                effective_message=None,
                effective_chat=SimpleNamespace(send_poll=AsyncMock()),
                callback_query=SimpleNamespace(
                    data=data,
                    answer=answer_mock,
                    edit_message_text=edit_mock,
                ),
            )

        await callback_router(make_cb_update("start:kana:all:5"), context)
        session = context.bot_data["sessions"][user.id]
        assert session.total == 5

        for idx in range(5):
            pq = session.current_question
            assert pq is not None
            await callback_router(make_cb_update(f"ans:{idx}:{pq.correct_index}"), context)
            await callback_router(make_cb_update(f"next:{idx}"), context)

        assert user.id not in context.bot_data["sessions"]
        stats = context.bot_data["db"].get_user_stats(user.id)
        assert stats is not None
        assert stats.tests_completed == 1
        assert stats.total_correct == 5
        assert stats.xp == 50

        # Telegram Poll komandasini tekshirish
        poll_mock = AsyncMock()
        poll_update = SimpleNamespace(
            effective_user=user,
            effective_chat=SimpleNamespace(send_poll=poll_mock),
        )
        context.args = ["N5"]
        await quiz_poll_command(poll_update, context)
        assert poll_mock.await_count == 1
        assert poll_mock.call_args.kwargs["type"] == "quiz"

    asyncio.run(_run())


def test_health_server_responds_ok() -> None:
    async def _run() -> None:
        server = await _start_health_server(0)
        port = server.sockets[0].getsockname()[1]
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
            await writer.drain()
            data = await reader.read(1024)
            writer.close()
            assert b"200 OK" in data
            assert b'"status":"ok"' in data
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(_run())
