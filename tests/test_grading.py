from __future__ import annotations

from uuid import uuid4

import pytest

from app.grading import assemble_report, grade_to_letter
from app.schemas import (
    Difficulty,
    Question,
    Questionnaire,
    QuestionResult,
    QuestionType,
)


@pytest.mark.parametrize(
    ("pct", "expected"),
    [(95, "A"), (85, "B"), (72, "C"), (61, "D"), (40, "F")],
)
def test_grade_to_letter_boundaries(pct, expected):
    assert grade_to_letter(pct) == expected


def test_assemble_report_weights_by_points():
    q = Questionnaire(
        topic="t",
        audience="a",
        difficulty=Difficulty.beginner,
        questions=[
            Question(
                id="q1",
                type=QuestionType.short_answer,
                prompt="p",
                expected_answer="e",
                rubric="r",
                points=4,
            ),
            Question(
                id="q2",
                type=QuestionType.short_answer,
                prompt="p",
                expected_answer="e",
                rubric="r",
                points=1,
            ),
        ],
    )
    results = [
        QuestionResult(
            question_id="q1",
            submitted_answer="x",
            expected_answer="e",
            is_correct=True,
            score=1.0,
            feedback="",
        ),
        QuestionResult(
            question_id="q2",
            submitted_answer="x",
            expected_answer="e",
            is_correct=False,
            score=0.0,
            feedback="",
        ),
    ]
    report = assemble_report(uuid4(), q, results)
    assert report.total_points == 5
    assert report.earned_points == 4.0
    assert report.percentage == 80.0
    assert report.grade == "B"
