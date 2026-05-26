from __future__ import annotations

import os

os.environ.setdefault("OPENAI_API_KEY", "test-key")

import pytest
from fastapi.testclient import TestClient

from app.context_store import InMemorySessionStore
from app.main import app
from app.schemas import (
    GenerateRequest,
    Question,
    Questionnaire,
    QuestionResult,
    QuestionType,
    Difficulty,
)


class FakeLLM:
    def __init__(self) -> None:
        self.generate_calls = 0
        self.grade_calls = 0

    async def generate_questionnaire(self, req: GenerateRequest) -> Questionnaire:
        self.generate_calls += 1
        return Questionnaire(
            topic=req.topic,
            audience=req.audience,
            difficulty=req.difficulty,
            questions=[
                Question(
                    id="q1",
                    type=QuestionType.multiple_choice,
                    prompt="2 + 2 = ?",
                    choices=["3", "4", "5", "6"],
                    expected_answer="4",
                    rubric="Must equal 4.",
                    points=1,
                ),
                Question(
                    id="q2",
                    type=QuestionType.short_answer,
                    prompt="Name a primary color.",
                    choices=[],
                    expected_answer="red",
                    rubric="Any of red, blue, yellow is acceptable.",
                    points=2,
                ),
            ],
        )

    async def grade_answers(
        self, questionnaire: Questionnaire, submitted: dict[str, str]
    ) -> list[QuestionResult]:
        self.grade_calls += 1
        results: list[QuestionResult] = []
        for q in questionnaire.questions:
            ans = submitted.get(q.id, "")
            accepted = {"red", "blue", "yellow"}
            ok = ans.strip().lower() in accepted
            results.append(
                QuestionResult(
                    question_id=q.id,
                    submitted_answer=ans,
                    expected_answer=q.expected_answer,
                    is_correct=ok,
                    score=1.0 if ok else 0.0,
                    feedback="ok" if ok else "not a primary color",
                )
            )
        return results


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def client(fake_llm: FakeLLM):
    with TestClient(app) as c:
        c.app.state.llm = fake_llm
        c.app.state.store = InMemorySessionStore()
        yield c


@pytest.fixture
def sample_request() -> dict:
    return {
        "topic": "Basic arithmetic",
        "audience": "kids",
        "difficulty": Difficulty.beginner.value,
        "num_questions": 2,
        "question_types": [
            QuestionType.multiple_choice.value,
            QuestionType.short_answer.value,
        ],
    }
