from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.schemas import Questionnaire, ValidationReport


@dataclass
class SessionContext:
    session_id: UUID
    questionnaire: Questionnaire
    created_at: datetime
    last_report: ValidationReport | None = None
    history: list[ValidationReport] = field(default_factory=list)


class InMemorySessionStore:
    """Lightweight async-safe session store.

    Each session links the originally generated questionnaire to any
    subsequent validation reports — this is the "structured context" passed
    between the generation and validation workflows.
    """

    def __init__(self) -> None:
        self._sessions: dict[UUID, SessionContext] = {}
        self._lock = asyncio.Lock()

    async def create(self, questionnaire: Questionnaire) -> SessionContext:
        async with self._lock:
            session = SessionContext(
                session_id=uuid4(),
                questionnaire=questionnaire,
                created_at=datetime.now(timezone.utc),
            )
            self._sessions[session.session_id] = session
            return session

    async def get(self, session_id: UUID) -> SessionContext | None:
        async with self._lock:
            return self._sessions.get(session_id)

    async def record_report(
        self, session_id: UUID, report: ValidationReport
    ) -> None:
        async with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                raise KeyError(session_id)
            session.last_report = report
            session.history.append(report)

    async def list_all(self) -> list[SessionContext]:
        async with self._lock:
            return list(self._sessions.values())
