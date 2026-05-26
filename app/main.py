from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.context_store import InMemorySessionStore
from app.grading import assemble_report
from app.llm import LLMClient, OpenAILLMClient, grade_locally_for_choice_questions
from app.schemas import (
    GenerateRequest,
    GenerateResponse,
    HealthResponse,
    QuestionResult,
    SessionSummary,
    ValidateRequest,
    ValidationReport,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    app.state.settings = settings
    app.state.llm = OpenAILLMClient(settings)
    app.state.store = InMemorySessionStore()
    logger.info("qgen-validator started with model=%s", settings.openai_model)
    yield


app = FastAPI(
    title="qgen-validator",
    description=(
        "AI-enabled FastAPI microservice that generates structured "
        "questionnaires via OpenAI and validates submitted responses using a "
        "shared session context."
    ),
    version="0.1.0",
    lifespan=lifespan,
)


def get_llm() -> LLMClient:
    return app.state.llm


def get_store() -> InMemorySessionStore:
    return app.state.store


def get_settings_dep() -> Settings:
    return app.state.settings


@app.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings_dep)) -> HealthResponse:
    return HealthResponse(model=settings.openai_model)


@app.post(
    "/generate",
    response_model=GenerateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate(
    req: GenerateRequest,
    llm: LLMClient = Depends(get_llm),
    store: InMemorySessionStore = Depends(get_store),
    settings: Settings = Depends(get_settings_dep),
) -> GenerateResponse:
    if req.num_questions > settings.max_questions_per_request:
        raise HTTPException(
            status_code=400,
            detail=(
                f"num_questions exceeds limit "
                f"({settings.max_questions_per_request})"
            ),
        )

    questionnaire = await llm.generate_questionnaire(req)
    if len(questionnaire.questions) == 0:
        raise HTTPException(
            status_code=502, detail="Model returned an empty questionnaire"
        )

    session = await store.create(questionnaire)
    return GenerateResponse(
        session_id=session.session_id, questionnaire=questionnaire
    )


@app.post("/validate", response_model=ValidationReport)
async def validate(
    req: ValidateRequest,
    llm: LLMClient = Depends(get_llm),
    store: InMemorySessionStore = Depends(get_store),
) -> ValidationReport:
    session = await store.get(req.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session_id")

    submitted = {a.question_id: a.answer for a in req.answers}

    deterministic: list[QuestionResult] = []
    needs_llm = []
    for q in session.questionnaire.questions:
        ans = submitted.get(q.id, "")
        shortcut = grade_locally_for_choice_questions(q, ans)
        if shortcut is not None:
            deterministic.append(shortcut)
        else:
            needs_llm.append(q)

    llm_results: list[QuestionResult] = []
    if needs_llm:
        sub_questionnaire = session.questionnaire.model_copy(
            update={"questions": needs_llm}
        )
        llm_results = await llm.grade_answers(sub_questionnaire, submitted)

    by_id = {r.question_id: r for r in deterministic + llm_results}
    ordered = [by_id[q.id] for q in session.questionnaire.questions if q.id in by_id]

    report = assemble_report(
        session_id=req.session_id,
        questionnaire=session.questionnaire,
        results=ordered,
    )
    await store.record_report(req.session_id, report)
    return report


@app.get("/sessions", response_model=list[SessionSummary])
async def list_sessions(
    store: InMemorySessionStore = Depends(get_store),
) -> list[SessionSummary]:
    sessions = await store.list_all()
    return [
        SessionSummary(
            session_id=s.session_id,
            topic=s.questionnaire.topic,
            difficulty=s.questionnaire.difficulty,
            num_questions=len(s.questionnaire.questions),
            validated=s.last_report is not None,
        )
        for s in sessions
    ]


@app.get("/sessions/{session_id}", response_model=GenerateResponse)
async def get_session(
    session_id: UUID,
    store: InMemorySessionStore = Depends(get_store),
) -> GenerateResponse:
    session = await store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session_id")
    return GenerateResponse(
        session_id=session.session_id, questionnaire=session.questionnaire
    )


@app.exception_handler(Exception)
async def unhandled_exception(_, exc: Exception):
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc)},
    )
