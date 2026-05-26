from __future__ import annotations

import logging
from typing import Protocol

from openai import AsyncOpenAI

from app.config import Settings
from app.schemas import (
    GenerateRequest,
    Questionnaire,
    Question,
    QuestionResult,
    ValidationReport,
)

logger = logging.getLogger(__name__)


GENERATION_SYSTEM = """You are an expert assessment designer. Produce
questionnaires that are pedagogically sound, unambiguous, and calibrated to the
requested difficulty. For each question, supply an expected_answer that is the
canonical correct response, and a rubric describing what an acceptable answer
must demonstrate. Multiple-choice questions must include 3-5 plausible choices,
exactly one correct. True/false questions must include choices ["True", "False"].
Short-answer questions must have an empty choices list."""


VALIDATION_SYSTEM = """You are a strict but fair grader. For each submitted
answer, decide if it satisfies the question's rubric and expected_answer.
Score between 0.0 and 1.0 (partial credit allowed for short-answer items only).
For multiple-choice and true/false, score is 0.0 or 1.0 with no partial credit.
Provide concise, actionable feedback for each item."""


class LLMClient(Protocol):
    async def generate_questionnaire(
        self, req: GenerateRequest
    ) -> Questionnaire: ...

    async def grade_answers(
        self,
        questionnaire: Questionnaire,
        submitted: dict[str, str],
    ) -> list[QuestionResult]: ...


class OpenAILLMClient:
    def __init__(self, settings: Settings):
        self._client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.openai_timeout_seconds,
        )
        self._model = settings.openai_model

    async def generate_questionnaire(self, req: GenerateRequest) -> Questionnaire:
        user_msg = (
            f"Topic: {req.topic}\n"
            f"Audience: {req.audience}\n"
            f"Difficulty: {req.difficulty.value}\n"
            f"Number of questions: {req.num_questions}\n"
            f"Allowed question types: {[t.value for t in req.question_types]}\n"
            "Distribute question types reasonably. Use ids q1, q2, ... in order."
        )

        completion = await self._client.beta.chat.completions.parse(
            model=self._model,
            messages=[
                {"role": "system", "content": GENERATION_SYSTEM},
                {"role": "user", "content": user_msg},
            ],
            response_format=Questionnaire,
            temperature=0.4,
        )
        result = completion.choices[0].message.parsed
        if result is None:
            raise RuntimeError("OpenAI returned no parsed questionnaire")
        return result

    async def grade_answers(
        self,
        questionnaire: Questionnaire,
        submitted: dict[str, str],
    ) -> list[QuestionResult]:
        items = []
        for q in questionnaire.questions:
            items.append(
                {
                    "id": q.id,
                    "type": q.type.value,
                    "prompt": q.prompt,
                    "expected_answer": q.expected_answer,
                    "rubric": q.rubric,
                    "submitted_answer": submitted.get(q.id, ""),
                }
            )

        user_msg = (
            "Grade each item. Return a result for every question id provided, "
            "preserving order.\n\n"
            f"Items:\n{items}"
        )

        completion = await self._client.beta.chat.completions.parse(
            model=self._model,
            messages=[
                {"role": "system", "content": VALIDATION_SYSTEM},
                {"role": "user", "content": user_msg},
            ],
            response_format=_GradingEnvelope,
            temperature=0.1,
        )
        parsed = completion.choices[0].message.parsed
        if parsed is None:
            raise RuntimeError("OpenAI returned no parsed grading result")
        return parsed.results


from pydantic import BaseModel  # noqa: E402  (kept local to avoid leaking envelope)


class _GradingEnvelope(BaseModel):
    results: list[QuestionResult]


def grade_locally_for_choice_questions(
    question: Question, submitted_answer: str
) -> QuestionResult | None:
    """Deterministic grading shortcut for multiple_choice / true_false.

    Returns None when the question type is not deterministic.
    """
    if question.type.value not in ("multiple_choice", "true_false"):
        return None
    is_correct = submitted_answer.strip().lower() == question.expected_answer.strip().lower()
    return QuestionResult(
        question_id=question.id,
        submitted_answer=submitted_answer,
        expected_answer=question.expected_answer,
        is_correct=is_correct,
        score=1.0 if is_correct else 0.0,
        feedback=(
            "Correct."
            if is_correct
            else f"Incorrect. Expected: {question.expected_answer}."
        ),
    )
