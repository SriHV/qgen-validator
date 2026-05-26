from __future__ import annotations

from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class Difficulty(str, Enum):
    beginner = "beginner"
    intermediate = "intermediate"
    advanced = "advanced"


class QuestionType(str, Enum):
    multiple_choice = "multiple_choice"
    short_answer = "short_answer"
    true_false = "true_false"


class Question(BaseModel):
    id: str = Field(description="Stable identifier, e.g. q1, q2")
    type: QuestionType
    prompt: str
    choices: list[str] = Field(
        default_factory=list,
        description="Required when type is multiple_choice or true_false",
    )
    expected_answer: str = Field(
        description="The canonical correct answer used as rubric anchor"
    )
    rubric: str = Field(
        description="What a correct/acceptable answer must demonstrate"
    )
    points: int = Field(default=1, ge=1, le=10)


class Questionnaire(BaseModel):
    topic: str
    audience: str
    difficulty: Difficulty
    questions: list[Question]


class GenerateRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=200)
    audience: str = Field(default="general", max_length=100)
    difficulty: Difficulty = Difficulty.intermediate
    num_questions: int = Field(default=5, ge=1, le=20)
    question_types: list[QuestionType] = Field(
        default_factory=lambda: [
            QuestionType.multiple_choice,
            QuestionType.short_answer,
        ]
    )


class GenerateResponse(BaseModel):
    session_id: UUID
    questionnaire: Questionnaire


class AnswerSubmission(BaseModel):
    question_id: str
    answer: str


class ValidateRequest(BaseModel):
    session_id: UUID
    answers: list[AnswerSubmission]


class QuestionResult(BaseModel):
    question_id: str
    submitted_answer: str
    expected_answer: str
    is_correct: bool
    score: float = Field(ge=0.0, le=1.0)
    feedback: str


class ValidationReport(BaseModel):
    session_id: UUID
    total_points: int
    earned_points: float
    percentage: float
    grade: Literal["A", "B", "C", "D", "F"]
    results: list[QuestionResult]
    overall_feedback: str


class SessionSummary(BaseModel):
    session_id: UUID
    topic: str
    difficulty: Difficulty
    num_questions: int
    validated: bool


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    model: str
