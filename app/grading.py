from __future__ import annotations

from app.schemas import (
    Questionnaire,
    QuestionResult,
    ValidationReport,
)


def grade_to_letter(percentage: float) -> str:
    if percentage >= 90:
        return "A"
    if percentage >= 80:
        return "B"
    if percentage >= 70:
        return "C"
    if percentage >= 60:
        return "D"
    return "F"


def assemble_report(
    session_id,
    questionnaire: Questionnaire,
    results: list[QuestionResult],
) -> ValidationReport:
    points_by_id = {q.id: q.points for q in questionnaire.questions}
    total_points = sum(points_by_id.values())
    earned = sum(r.score * points_by_id.get(r.question_id, 0) for r in results)
    pct = (earned / total_points * 100) if total_points else 0.0

    if pct >= 90:
        overall = "Excellent grasp of the material."
    elif pct >= 75:
        overall = "Solid understanding with a few gaps."
    elif pct >= 50:
        overall = "Partial understanding — review the items marked incorrect."
    else:
        overall = "Significant gaps. Recommend revisiting the topic fundamentals."

    return ValidationReport(
        session_id=session_id,
        total_points=total_points,
        earned_points=round(earned, 2),
        percentage=round(pct, 2),
        grade=grade_to_letter(pct),
        results=results,
        overall_feedback=overall,
    )
