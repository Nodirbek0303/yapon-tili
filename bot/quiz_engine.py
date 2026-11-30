"""Yapon tili test dvigateli (savollarni yuklash, aralashtirish, sessiya boshqaruvi)."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from bot.config import QUESTIONS_PATH, XP_PER_CORRECT


@dataclass(frozen=True)
class Question:
    id: str
    level: str
    category: str
    question: str
    reading: str
    options: tuple[str, ...]
    correct_index: int
    explanation: str


@dataclass
class PreparedQuestion:
    """Variantlari aralashtirilgan tayyor savol."""

    source: Question
    options: tuple[str, ...]
    correct_index: int


@dataclass
class QuizSession:
    user_id: int
    level: str
    category: str
    questions: list[PreparedQuestion]
    is_mistake_mode: bool = False
    current_index: int = 0
    correct_count: int = 0
    wrong_count: int = 0
    xp_earned: int = 0
    answered_current: bool = False
    last_selected_index: int | None = None
    wrong_question_ids: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.questions)

    @property
    def current_question(self) -> PreparedQuestion | None:
        if 0 <= self.current_index < self.total:
            return self.questions[self.current_index]
        return None

    @property
    def is_finished(self) -> bool:
        return self.current_index >= self.total

    def submit_answer(self, selected_index: int) -> tuple[bool, int]:
        """Joriy savolga javob beradi. (to'g'rimi, olingan XP) qaytaradi."""
        q = self.current_question
        if q is None or self.answered_current:
            raise ValueError("Joriy savolga allaqachon javob berilgan yoki sessiya tugagan.")

        self.answered_current = True
        self.last_selected_index = selected_index
        is_correct = selected_index == q.correct_index

        if is_correct:
            self.correct_count += 1
            xp = XP_PER_CORRECT.get(q.source.level, 15)
            self.xp_earned += xp
            return True, xp

        self.wrong_count += 1
        self.wrong_question_ids.append(q.source.id)
        return False, 0

    def advance(self) -> bool:
        """Keyingi savolga o'tadi. Agar davom etadigan savol bo'lsa True qaytaradi."""
        self.current_index += 1
        self.answered_current = False
        self.last_selected_index = None
        return not self.is_finished


class QuestionBank:
    """JSON fayldan savollarni o'quvchi va sessiyalar yaratuvchi sinf."""

    def __init__(self, questions_path: Path = QUESTIONS_PATH) -> None:
        self.questions_path = Path(questions_path)
        self.questions: list[Question] = self._load()
        self._by_id: dict[str, Question] = {q.id: q for q in self.questions}

    def _load(self) -> list[Question]:
        with self.questions_path.open("r", encoding="utf-8") as f:
            raw = json.load(f)

        items: list[Question] = []
        for entry in raw:
            items.append(
                Question(
                    id=entry["id"],
                    level=entry["level"],
                    category=entry["category"],
                    question=entry["question"],
                    reading=entry.get("reading", ""),
                    options=tuple(entry["options"]),
                    correct_index=int(entry["correct_index"]),
                    explanation=entry["explanation"],
                )
            )
        return items

    def get_by_id(self, question_id: str) -> Question | None:
        return self._by_id.get(question_id)

    def filter_questions(self, level: str = "all", category: str = "all") -> list[Question]:
        result = self.questions
        if level != "all":
            result = [q for q in result if q.level == level]
        if category != "all":
            result = [q for q in result if q.category == category]
        return result

    def available_categories(self, level: str) -> list[str]:
        qs = self.filter_questions(level=level, category="all")
        present = {q.category for q in qs}
        order = ["kana", "vocabulary", "phrases", "grammar", "reading"]
        return [cat for cat in order if cat in present]

    @staticmethod
    def prepare_question(
        q: Question,
        shuffle_options: bool = True,
        rng: random.Random | None = None,
    ) -> PreparedQuestion:
        if not shuffle_options:
            return PreparedQuestion(source=q, options=q.options, correct_index=q.correct_index)

        r = rng or random
        indexed = list(enumerate(q.options))
        r.shuffle(indexed)
        new_options = tuple(opt for _, opt in indexed)
        new_correct = next(i for i, (orig_i, _) in enumerate(indexed) if orig_i == q.correct_index)
        return PreparedQuestion(source=q, options=new_options, correct_index=new_correct)

    def create_session(
        self,
        user_id: int,
        level: str = "all",
        category: str = "all",
        count: int = 10,
        shuffle_options: bool = True,
        rng: random.Random | None = None,
    ) -> QuizSession:
        r = rng or random
        pool = list(self.filter_questions(level=level, category=category))
        r.shuffle(pool)
        selected = pool[: min(count, len(pool))]
        prepared = [self.prepare_question(q, shuffle_options=shuffle_options, rng=r) for q in selected]
        return QuizSession(
            user_id=user_id,
            level=level,
            category=category,
            questions=prepared,
            is_mistake_mode=False,
        )

    def create_mistake_session(
        self,
        user_id: int,
        mistake_ids: list[str],
        count: int = 15,
        shuffle_options: bool = True,
        rng: random.Random | None = None,
    ) -> QuizSession:
        r = rng or random
        pool = [self._by_id[qid] for qid in mistake_ids if qid in self._by_id]
        r.shuffle(pool)
        selected = pool[: min(count, len(pool))]
        prepared = [self.prepare_question(q, shuffle_options=shuffle_options, rng=r) for q in selected]
        return QuizSession(
            user_id=user_id,
            level="mistakes",
            category="all",
            questions=prepared,
            is_mistake_mode=True,
        )

    def pick_random_question(self, level: str = "all", rng: random.Random | None = None) -> PreparedQuestion:
        r = rng or random
        pool = self.filter_questions(level=level, category="all") or self.questions
        q = r.choice(pool)
        return self.prepare_question(q, shuffle_options=True, rng=r)


def format_progress_bar(current: int, total: int, width: int = 10) -> str:
    """Matnli progress bar: [▓▓▓▓░░░░░░]"""
    if total <= 0:
        return "[" + "░" * width + "]"
    filled = round((current / total) * width)
    filled = max(0, min(width, filled))
    return f"[{'▓' * filled}{'░' * (width - filled)}]"


def get_result_feedback(percentage: float) -> str:
    """Natija foiziga qarab motivatsion yaponcha-o'zbekcha xabar."""
    if percentage == 100:
        return "🏆 かんぺき (Kanpeki)! Mukammal natija! Siz barcha savollarga to'g'ri javob berdingiz!"
    if percentage >= 80:
        return "🌟 すごい (Sugoi)! Ajoyib natija! Yapon tilini juda yaxshi o'zlashtiryapsiz!"
    if percentage >= 60:
        return "👍 いいね (Ii ne)! Yaxshi natija! Biroz mashq qilsangiz yanada zo'r bo'ladi!"
    if percentage >= 40:
        return "💪 がんばって (Ganbatte)! Yomon emas, xatolar ustida ishlashni davom eting!"
    return "🌱 まだこれから (Mada kore kara)! Xavotir olmang — ko'proq mashq qiling va natija albatta yaxshilanadi!"
