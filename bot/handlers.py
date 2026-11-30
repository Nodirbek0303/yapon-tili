"""Telegram bot komandalari va inline tugma handlerlari."""

from __future__ import annotations

import html
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Poll, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from bot.config import CATEGORIES, LEVELS, get_next_rank_info, get_rank
from bot.db import Database
from bot.quiz_engine import (
    QuestionBank,
    QuizSession,
    format_progress_bar,
    get_result_feedback,
)
from bot.study_materials import (
    HIRAGANA_GUIDE,
    KATAKANA_GUIDE,
    NUMBERS_GUIDE,
    PARTICLES_GUIDE,
)

logger = logging.getLogger(__name__)

OPTION_LETTERS = ("A", "B", "C", "D")


def _get_db(context: ContextTypes.DEFAULT_TYPE) -> Database:
    return context.bot_data["db"]


def _get_bank(context: ContextTypes.DEFAULT_TYPE) -> QuestionBank:
    return context.bot_data["bank"]


def _get_sessions(context: ContextTypes.DEFAULT_TYPE) -> dict[int, QuizSession]:
    return context.bot_data.setdefault("sessions", {})


def _register_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    assert user is not None
    full_name = user.full_name or user.first_name or f"User {user.id}"
    _get_db(context).upsert_user(user.id, full_name, user.username)
    return user.id


async def _edit_or_send(
    update: Update,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    query = update.callback_query
    if query is not None:
        try:
            await query.edit_message_text(
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
            return
        except BadRequest as exc:
            if "Message is not modified" in str(exc):
                return
            logger.debug("edit_message_text xatosi, yangi xabar yuboriladi: %s", exc)

    if update.effective_message is not None:
        await update.effective_message.reply_text(
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
        )


def _main_menu_keyboard(mistakes_count: int) -> InlineKeyboardMarkup:
    mistake_label = (
        f"🔄 Xatolar ustida ishlash ({mistakes_count})"
        if mistakes_count > 0
        else "🔄 Xatolar ustida ishlash"
    )
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎯 Test boshlash", callback_data="menu:test")],
            [
                InlineKeyboardButton("⚡ Tezkor test (10)", callback_data="menu:quick"),
                InlineKeyboardButton("📊 Viktorina (Poll)", callback_data="menu:poll"),
            ],
            [InlineKeyboardButton(mistake_label, callback_data="menu:mistakes")],
            [
                InlineKeyboardButton("📚 Kana & Qo'llanma", callback_data="menu:kana"),
                InlineKeyboardButton("📊 Statistikam", callback_data="menu:stats"),
            ],
            [
                InlineKeyboardButton("🏆 Reyting (Top-10)", callback_data="menu:top"),
                InlineKeyboardButton("ℹ️ Yordam", callback_data="menu:help"),
            ],
        ]
    )


async def _show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = _register_user(update, context)
    user = update.effective_user
    assert user is not None
    db = _get_db(context)
    bank = _get_bank(context)
    stats = db.get_user_stats(user_id)

    name = html.escape(user.first_name or "Do'stim")
    xp = stats.xp if stats else 0
    rank = get_rank(xp)
    mistakes_count = stats.mistakes_count if stats else 0

    text = (
        f"🇯🇵 <b>Konnichiwa, {name}!</b>\n\n"
        f"Yapon tilini o'rganish va bilimingizni sinash uchun <b>JLPT Test Boti</b>ga xush kelibsiz!\n\n"
        f"🏅 <b>Unvoningiz:</b> {rank}\n"
        f"✨ <b>XP ballingiz:</b> {xp} XP\n"
        f"📦 <b>Bazadagi savollar:</b> {len(bank.questions)} ta (Kana, N5, N4, N3)\n\n"
        f"Quyidagi bo'limlardan birini tanlang:"
    )
    await _edit_or_send(update, text, _main_menu_keyboard(mistakes_count))


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _show_main_menu(update, context)


async def test_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _register_user(update, context)
    await _show_level_selection(update, context)


async def quick_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = _register_user(update, context)
    await _launch_session(update, context, user_id, level="all", category="all", count=10)


async def mistakes_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = _register_user(update, context)
    await _launch_mistake_session(update, context, user_id)


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _register_user(update, context)
    await _show_stats(update, context)


async def top_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _register_user(update, context)
    await _show_leaderboard(update, context)


async def kana_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _register_user(update, context)
    await _show_study_menu(update, context)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _register_user(update, context)
    await _show_help(update, context)


async def quiz_poll_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Telegramning rasmiy Quiz Poll ko'rinishida tasodifiy savol yuboradi."""
    _register_user(update, context)
    bank = _get_bank(context)
    level = "all"
    if context.args:
        arg = context.args[0].strip()
        for key in LEVELS:
            if key.lower() == arg.lower():
                level = key
                break

    await _send_native_poll(update, bank, level=level)


async def _send_native_poll(
    update: Update,
    bank: QuestionBank,
    level: str = "all",
) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    pq = bank.pick_random_question(level=level)
    q = pq.source
    level_label = LEVELS.get(q.level, {}).get("short", q.level)
    poll_question = f"[{level_label}] {q.question}"
    if len(poll_question) > 300:
        poll_question = poll_question[:297] + "..."

    explanation = q.explanation
    if q.reading:
        candidate = f"{q.reading} — {q.explanation}"
        if len(candidate) <= 200:
            explanation = candidate
    if len(explanation) > 200:
        explanation = explanation[:197] + "..."

    options = [opt[:100] for opt in pq.options]

    await chat.send_poll(
        question=poll_question,
        options=options,
        type=Poll.QUIZ,
        correct_option_id=pq.correct_index,
        explanation=explanation,
        is_anonymous=False,
    )


async def _show_level_selection(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    bank = _get_bank(context)
    buttons: list[list[InlineKeyboardButton]] = []
    for lvl_key, info in LEVELS.items():
        cnt = len(bank.filter_questions(level=lvl_key))
        buttons.append(
            [
                InlineKeyboardButton(
                    f"{info['title']} ({cnt} savol)",
                    callback_data=f"lvl:{lvl_key}",
                )
            ]
        )
    buttons.append([InlineKeyboardButton("⬅️ Bosh menyu", callback_data="menu:home")])

    text = (
        "🎯 <b>Darajani tanlang:</b>\n\n"
        "• <b>Kana</b> — Hiragana va Katakana alifbosi\n"
        "• <b>JLPT N5</b> — Boshlang'ich daraja (+15 XP)\n"
        "• <b>JLPT N4</b> — O'rta-boshlang'ich (+20 XP)\n"
        "• <b>JLPT N3</b> — O'rta daraja (+30 XP)\n"
        "• <b>Aralash</b> — Barcha darajalardan savollar"
    )
    await _edit_or_send(update, text, InlineKeyboardMarkup(buttons))


async def _show_category_selection(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    level: str,
) -> None:
    bank = _get_bank(context)
    cats = bank.available_categories(level)
    if level in ("kana", "all") or len(cats) <= 1:
        await _show_count_selection(update, context, level, "all")
        return

    total_cnt = len(bank.filter_questions(level=level, category="all"))
    buttons: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                f"📦 Barcha bo'limlar ({total_cnt} savol)",
                callback_data=f"cat:{level}:all",
            )
        ]
    ]
    for cat in cats:
        cnt = len(bank.filter_questions(level=level, category=cat))
        label = CATEGORIES.get(cat, cat)
        buttons.append(
            [InlineKeyboardButton(f"{label} ({cnt} savol)", callback_data=f"cat:{level}:{cat}")]
        )
    buttons.append([InlineKeyboardButton("⬅️ Darajalarga qaytish", callback_data="menu:test")])

    lvl_title = LEVELS[level]["title"]
    text = f"📚 <b>{lvl_title}</b>\n\nQaysi bo'lim bo'yicha test yechmoqchisiz?"
    await _edit_or_send(update, text, InlineKeyboardMarkup(buttons))


async def _show_count_selection(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    level: str,
    category: str,
) -> None:
    bank = _get_bank(context)
    available = len(bank.filter_questions(level=level, category=category))
    if available == 0:
        await _edit_or_send(
            update,
            "Bu bo'limda hozircha savollar topilmadi.",
            InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Orqaga", callback_data="menu:test")]]),
        )
        return

    counts = [c for c in (5, 10, 15, 20) if c < available]
    counts.append(available)
    counts = sorted(set(counts))[:4]

    row1 = [
        InlineKeyboardButton(f"📝 {c} ta", callback_data=f"start:{level}:{category}:{c}")
        for c in counts[:2]
    ]
    row2 = [
        InlineKeyboardButton(f"📝 {c} ta", callback_data=f"start:{level}:{category}:{c}")
        for c in counts[2:]
    ]
    buttons = [row1]
    if row2:
        buttons.append(row2)
    back_cb = "menu:test" if level in ("kana", "all") else f"lvl:{level}"
    buttons.append([InlineKeyboardButton("⬅️ Orqaga", callback_data=back_cb)])

    lvl_title = LEVELS.get(level, {}).get("short", level)
    cat_title = CATEGORIES.get(category, category)
    text = (
        f"⚙️ <b>Test sozlamalari</b>\n\n"
        f"• <b>Daraja:</b> {lvl_title}\n"
        f"• <b>Bo'lim:</b> {cat_title}\n"
        f"• <b>Mavjud savollar:</b> {available} ta\n\n"
        f"Nechta savol yechmoqchisiz?"
    )
    await _edit_or_send(update, text, InlineKeyboardMarkup(buttons))


async def _launch_session(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    user_id: int,
    level: str,
    category: str,
    count: int,
) -> None:
    bank = _get_bank(context)
    session = bank.create_session(
        user_id=user_id,
        level=level,
        category=category,
        count=count,
        shuffle_options=True,
    )
    if session.total == 0:
        await _edit_or_send(
            update,
            "Savollar topilmadi. Boshqa bo'limni tanlang.",
            InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Bosh menyu", callback_data="menu:home")]]),
        )
        return

    _get_sessions(context)[user_id] = session
    await _render_current_question(update, session)


async def _launch_mistake_session(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    user_id: int,
) -> None:
    db = _get_db(context)
    bank = _get_bank(context)
    mistake_ids = db.get_mistake_ids(user_id)
    if not mistake_ids:
        await _edit_or_send(
            update,
            "🎉 <b>Ajoyib!</b>\n\nSizda hozircha tuzatilmagan xatolar yo'q. Yangi test boshlab bilimingizni sinab ko'ring!",
            InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("🎯 Test boshlash", callback_data="menu:test")],
                    [InlineKeyboardButton("🏠 Bosh menyu", callback_data="menu:home")],
                ]
            ),
        )
        return

    session = bank.create_mistake_session(user_id=user_id, mistake_ids=mistake_ids, count=15)
    _get_sessions(context)[user_id] = session
    await _render_current_question(update, session)


async def _render_current_question(update: Update, session: QuizSession) -> None:
    pq = session.current_question
    if pq is None:
        return

    q = pq.source
    idx = session.current_index
    lvl_short = LEVELS.get(q.level, {}).get("short", q.level)
    cat_short = CATEGORIES.get(q.category, q.category)
    progress = format_progress_bar(idx + 1, session.total)
    mode_tag = "🔄 Xatolar ustida ishlash • " if session.is_mistake_mode else ""

    text = (
        f"{mode_tag}🇯🇵 <b>{lvl_short}</b> • {cat_short}\n"
        f"{progress} <b>{idx + 1}/{session.total}</b>   |   "
        f"✅ {session.correct_count}  ❌ {session.wrong_count}\n\n"
        f"{html.escape(q.question)}"
    )

    buttons: list[list[InlineKeyboardButton]] = []
    for opt_i, opt_text in enumerate(pq.options):
        letter = OPTION_LETTERS[opt_i]
        buttons.append(
            [
                InlineKeyboardButton(
                    f"{letter}) {opt_text}",
                    callback_data=f"ans:{idx}:{opt_i}",
                )
            ]
        )
    buttons.append([InlineKeyboardButton("🛑 Testni yakunlash", callback_data="stop_quiz")])
    await _edit_or_send(update, text, InlineKeyboardMarkup(buttons))


async def _handle_answer(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    q_idx: int,
    opt_idx: int,
) -> None:
    user_id = _register_user(update, context)
    sessions = _get_sessions(context)
    session = sessions.get(user_id)

    if session is None or session.is_finished or session.current_index != q_idx or session.answered_current:
        if update.callback_query is not None:
            await update.callback_query.answer("Bu savol allaqachon yakunlangan.", show_alert=False)
        return

    pq = session.current_question
    assert pq is not None
    q = pq.source

    is_correct, xp_gain = session.submit_answer(opt_idx)
    db = _get_db(context)
    db.record_answer(
        user_id=user_id,
        question_id=q.id,
        level=q.level,
        is_correct=is_correct,
        xp_gain=xp_gain,
        remove_mistake_on_correct=session.is_mistake_mode,
    )

    progress = format_progress_bar(session.current_index + 1, session.total)
    lvl_short = LEVELS.get(q.level, {}).get("short", q.level)
    chosen_letter = OPTION_LETTERS[opt_idx]
    correct_letter = OPTION_LETTERS[pq.correct_index]
    correct_text = html.escape(pq.options[pq.correct_index])

    if is_correct:
        verdict = f"✅ <b>To'g'ri! (+{xp_gain} XP)</b>"
        if session.is_mistake_mode:
            verdict += "\n<i>Bu savol xatolar ro'yxatidan o'chirildi!</i>"
    else:
        chosen_text = html.escape(pq.options[opt_idx])
        verdict = (
            f"❌ <b>Noto'g'ri!</b>\n"
            f"Sizning javobingiz: {chosen_letter}) {chosen_text}\n"
            f"To'g'ri javob: <b>{correct_letter}) {correct_text}</b>"
        )

    reading_line = f"\n📖 <b>O'qilishi:</b> <code>{html.escape(q.reading)}</code>" if q.reading else ""

    text = (
        f"🇯🇵 <b>{lvl_short}</b>   {progress} <b>{session.current_index + 1}/{session.total}</b>\n\n"
        f"{html.escape(q.question)}\n\n"
        f"{verdict}"
        f"{reading_line}\n"
        f"💡 <b>Izoh:</b> {html.escape(q.explanation)}"
    )

    is_last = session.current_index + 1 >= session.total
    next_label = "🏁 Natijani ko'rish" if is_last else "➡️ Keyingi savol"
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(next_label, callback_data=f"next:{session.current_index}")],
            [InlineKeyboardButton("🛑 Testni yakunlash", callback_data="stop_quiz")],
        ]
    )
    await _edit_or_send(update, text, keyboard)


async def _handle_next(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    q_idx: int,
) -> None:
    user_id = _register_user(update, context)
    sessions = _get_sessions(context)
    session = sessions.get(user_id)

    if session is None or session.current_index != q_idx:
        if update.callback_query is not None:
            await update.callback_query.answer("Sessiya yangilangan.", show_alert=False)
        return

    has_more = session.advance()
    if has_more:
        await _render_current_question(update, session)
    else:
        await _finish_session(update, context, session)


async def _finish_session(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    session: QuizSession,
    early_stop: bool = False,
) -> None:
    user_id = session.user_id
    _get_sessions(context).pop(user_id, None)
    db = _get_db(context)

    answered = session.correct_count + session.wrong_count
    if answered == 0:
        await _show_main_menu(update, context)
        return

    if not early_stop:
        db.record_test_completion(
            user_id=user_id,
            level=session.level,
            category=session.category,
            total_questions=answered,
            correct_count=session.correct_count,
            xp_earned=session.xp_earned,
        )

    pct = (session.correct_count / answered) * 100
    feedback = get_result_feedback(pct)
    stats = db.get_user_stats(user_id)
    total_xp = stats.xp if stats else session.xp_earned
    rank = get_rank(total_xp)
    mistakes_count = stats.mistakes_count if stats else len(session.wrong_question_ids)

    lvl_title = (
        "Xatolar ustida ishlash"
        if session.is_mistake_mode
        else LEVELS.get(session.level, {}).get("short", session.level)
    )
    title = "⏹ <b>Test yakunlandi</b>" if early_stop else "🏁 <b>Test natijalari!</b>"

    text = (
        f"{title}\n\n"
        f"📚 <b>Yo'nalish:</b> {lvl_title}\n"
        f"✅ <b>To'g'ri javoblar:</b> {session.correct_count} / {answered} ({pct:.0f}%)\n"
        f"❌ <b>Xato javoblar:</b> {session.wrong_count}\n"
        f"✨ <b>Ishlangan XP:</b> +{session.xp_earned} XP\n\n"
        f"🏅 <b>Joriy unvon:</b> {rank} ({total_xp} XP)\n\n"
        f"{feedback}"
    )

    buttons: list[list[InlineKeyboardButton]] = []
    if not session.is_mistake_mode:
        buttons.append(
            [
                InlineKeyboardButton(
                    "🔁 Shu mavzudan yana test",
                    callback_data=f"start:{session.level}:{session.category}:{session.total}",
                )
            ]
        )
    if mistakes_count > 0:
        buttons.append(
            [
                InlineKeyboardButton(
                    f"🔄 Xatolarni tuzatish ({mistakes_count})",
                    callback_data="menu:mistakes",
                )
            ]
        )
    buttons.append([InlineKeyboardButton("🎯 Boshqa test tanlash", callback_data="menu:test")])
    buttons.append([InlineKeyboardButton("🏠 Bosh menyu", callback_data="menu:home")])

    await _edit_or_send(update, text, InlineKeyboardMarkup(buttons))


async def _show_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = _register_user(update, context)
    db = _get_db(context)
    stats = db.get_user_stats(user_id)
    if stats is None:
        return

    acc = (stats.total_correct / stats.total_answered * 100) if stats.total_answered > 0 else 0.0
    rank = get_rank(stats.xp)
    next_rank = get_next_rank_info(stats.xp)
    next_line = (
        f"🎯 <b>Keyingi unvon:</b> {next_rank[0]} (yana {next_rank[1]} XP)"
        if next_rank
        else "👑 <b>Siz eng yuqori unvonga erishdingiz!</b>"
    )

    level_lines = []
    for lvl in ("kana", "N5", "N4", "N3"):
        if lvl in stats.level_breakdown:
            ans, cor = stats.level_breakdown[lvl]
            lpct = (cor / ans * 100) if ans > 0 else 0.0
            short = LEVELS[lvl]["short"]
            level_lines.append(f"  • {short}: {cor}/{ans} ({lpct:.0f}%)")
    breakdown_text = "\n".join(level_lines) if level_lines else "  Hali test ishlanmagan."

    text = (
        f"📊 <b>Shaxsiy statistika — {html.escape(stats.full_name)}</b>\n\n"
        f"🏅 <b>Unvon:</b> {rank}\n"
        f"✨ <b>Umumiy XP:</b> {stats.xp} XP\n"
        f"{next_line}\n\n"
        f"📝 <b>Tugatilgan testlar:</b> {stats.tests_completed}\n"
        f"❓ <b>Jami savollar:</b> {stats.total_answered}\n"
        f"✅ <b>To'g'ri javoblar:</b> {stats.total_correct} ({acc:.1f}%)\n"
        f"🔥 <b>Eng uzun seriya:</b> {stats.best_streak} ta ketma-ket\n"
        f"🔄 <b>Saqlangan xatolar:</b> {stats.mistakes_count} ta\n\n"
        f"<b>Darajalar kesimida:</b>\n{breakdown_text}"
    )

    buttons = []
    if stats.mistakes_count > 0:
        buttons.append(
            [
                InlineKeyboardButton(
                    f"🔄 Xatolar ustida ishlash ({stats.mistakes_count})",
                    callback_data="menu:mistakes",
                )
            ]
        )
        buttons.append(
            [InlineKeyboardButton("🗑 Xatolar ro'yxatini tozalash", callback_data="menu:mistakes_clear")]
        )
    buttons.append([InlineKeyboardButton("🏠 Bosh menyu", callback_data="menu:home")])
    await _edit_or_send(update, text, InlineKeyboardMarkup(buttons))


async def _show_leaderboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = _get_db(context)
    entries = db.get_leaderboard(limit=10)
    medals = ["🥇", "🥈", "🥉"]

    if not entries:
        body = "Hozircha reyting bo'sh. Birinchi bo'lib test yeching!"
    else:
        lines = []
        for idx, entry in enumerate(entries):
            prefix = medals[idx] if idx < 3 else f"{idx + 1}."
            acc = (entry.total_correct / entry.total_answered * 100) if entry.total_answered else 0.0
            name = html.escape(entry.full_name)
            lines.append(f"{prefix} <b>{name}</b> — {entry.xp} XP ({acc:.0f}%)")
        body = "\n".join(lines)

    text = f"🏆 <b>Eng faol o'quvchilar (Top-10)</b>\n\n{body}"
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎯 Test yechib XP yig'ish", callback_data="menu:test")],
            [InlineKeyboardButton("🏠 Bosh menyu", callback_data="menu:home")],
        ]
    )
    await _edit_or_send(update, text, keyboard)


async def _show_study_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "📚 <b>Yapon tili tezkor qo'llanma</b>\n\n"
        "Test boshlashdan oldin asosiy alifbo va qoidalarni takrorlab oling:"
    )
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("あ Hiragana", callback_data="study:hiragana"),
                InlineKeyboardButton("ア Katakana", callback_data="study:katakana"),
            ],
            [
                InlineKeyboardButton("🔢 Sonlar & Iboralar", callback_data="study:numbers"),
                InlineKeyboardButton("📐 Zarrachalar (Particles)", callback_data="study:particles"),
            ],
            [InlineKeyboardButton("🎯 Endi test topshirish", callback_data="menu:test")],
            [InlineKeyboardButton("🏠 Bosh menyu", callback_data="menu:home")],
        ]
    )
    await _edit_or_send(update, text, keyboard)


async def _show_study_topic(update: Update, topic: str) -> None:
    mapping = {
        "hiragana": HIRAGANA_GUIDE,
        "katakana": KATAKANA_GUIDE,
        "numbers": NUMBERS_GUIDE,
        "particles": PARTICLES_GUIDE,
    }
    text = mapping.get(topic, HIRAGANA_GUIDE)
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎯 Shu mavzu bo'yicha test", callback_data="menu:test")],
            [InlineKeyboardButton("⬅️ Qo'llanma menyusi", callback_data="menu:kana")],
            [InlineKeyboardButton("🏠 Bosh menyu", callback_data="menu:home")],
        ]
    )
    await _edit_or_send(update, text, keyboard)


async def _show_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "ℹ️ <b>Botdan foydalanish bo'yicha qo'llanma</b>\n\n"
        "Bu bot yapon tilini (<b>Kana, JLPT N5, N4, N3</b>) interaktiv testlar orqali "
        "o'rganish va mustahkamlash uchun mo'ljallangan.\n\n"
        "<b>Asosiy komandalar:</b>\n"
        "• /start — Bosh menyu\n"
        "• /test — Daraja va bo'lim tanlab test boshlash\n"
        "• /quick — 10 ta aralash tezkor test\n"
        "• /quiz — Telegram Viktorina (Poll) ko'rinishida savol\n"
        "• /mistakes — Xato qilingan savollarni qayta yechish\n"
        "• /kana — Hiragana, Katakana va grammatika qo'llanmasi\n"
        "• /stats — Shaxsiy statistika va unvon\n"
        "• /top — Umumiy reyting (Top-10)\n\n"
        "💡 <i>Maslahat:</i> Xato javob bergan savollaringiz avtomatik saqlanadi. "
        "Ularni 'Xatolar ustida ishlash' bo'limida to'g'ri yechsangiz, ro'yxatdan o'chiriladi!"
    )
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Bosh menyu", callback_data="menu:home")]])
    await _edit_or_send(update, text, keyboard)


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or query.data is None:
        return

    await query.answer()
    data = query.data
    user_id = _register_user(update, context)

    if data == "menu:home":
        await _show_main_menu(update, context)
    elif data == "menu:test":
        await _show_level_selection(update, context)
    elif data == "menu:quick":
        await _launch_session(update, context, user_id, level="all", category="all", count=10)
    elif data == "menu:mistakes":
        await _launch_mistake_session(update, context, user_id)
    elif data == "menu:mistakes_clear":
        cleared = _get_db(context).reset_user_mistakes(user_id)
        await _edit_or_send(
            update,
            f"🗑 {cleared} ta saqlangan xato ro'yxatdan tozalandi.",
            InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Bosh menyu", callback_data="menu:home")]]),
        )
    elif data == "menu:stats":
        await _show_stats(update, context)
    elif data == "menu:top":
        await _show_leaderboard(update, context)
    elif data == "menu:kana":
        await _show_study_menu(update, context)
    elif data == "menu:help":
        await _show_help(update, context)
    elif data == "menu:poll":
        await _send_native_poll(update, _get_bank(context), level="all")
    elif data.startswith("study:"):
        topic = data.split(":", 1)[1]
        await _show_study_topic(update, topic)
    elif data.startswith("lvl:"):
        level = data.split(":", 1)[1]
        await _show_category_selection(update, context, level)
    elif data.startswith("cat:"):
        _, level, category = data.split(":", 2)
        await _show_count_selection(update, context, level, category)
    elif data.startswith("start:"):
        _, level, category, count_str = data.split(":", 3)
        await _launch_session(update, context, user_id, level=level, category=category, count=int(count_str))
    elif data.startswith("ans:"):
        _, q_idx_str, opt_idx_str = data.split(":", 2)
        await _handle_answer(update, context, int(q_idx_str), int(opt_idx_str))
    elif data.startswith("next:"):
        q_idx_str = data.split(":", 1)[1]
        await _handle_next(update, context, int(q_idx_str))
    elif data == "stop_quiz":
        session = _get_sessions(context).get(user_id)
        if session is not None:
            await _finish_session(update, context, session, early_stop=True)
        else:
            await _show_main_menu(update, context)
