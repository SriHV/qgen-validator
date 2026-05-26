# qgen-validator

An AI-enabled FastAPI microservice that uses **OpenAI structured outputs** to
**generate questionnaires** from a topic and **validate user responses** against
a model-authored rubric. Each request is anchored to a server-side session
context so that generation and validation stay consistent.

This project demonstrates:

- **FastAPI** microservice layout with dependency-injected services and lifespan startup.
- **OpenAI structured outputs** (`response_format=PydanticModel`) for deterministic, schema-validated LLM responses — no JSON parsing/regex hacks.
- **Structured context management**: a server-side `InMemorySessionStore` links the originally generated questionnaire to all subsequent validation reports under one `session_id`.
- **Hybrid grading**: deterministic local grading for multiple-choice / true-false questions, LLM-graded rubric matching for short-answer.
- **Pydantic v2** schemas end-to-end (request, LLM response, persisted context, API response).
- **Test suite** with a `FakeLLM` fixture — runs offline without burning API credits.
- **Docker** + `Makefile` for one-command run.

## Architecture

```
client ── POST /generate ──▶ FastAPI ──▶ OpenAILLMClient.generate_questionnaire
                                  │           (structured output → Questionnaire)
                                  ▼
                          InMemorySessionStore (session_id ↔ Questionnaire)
                                  │
client ── POST /validate ──▶ FastAPI ──▶ deterministic grader (MC / T-F)
                                  └───▶ OpenAILLMClient.grade_answers
                                          (structured output → QuestionResult[])
                                  ▼
                          ValidationReport (assembled + scored + graded)
```

## Endpoints

| Method | Path                  | Purpose                                          |
|--------|-----------------------|--------------------------------------------------|
| GET    | `/health`             | Liveness; returns configured model name.         |
| POST   | `/generate`           | Generate a questionnaire and open a session.     |
| POST   | `/validate`           | Submit answers for a session and get a graded report. |
| GET    | `/sessions`           | List all sessions in memory.                     |
| GET    | `/sessions/{id}`      | Fetch the questionnaire for a session.           |

Interactive docs at `http://localhost:8000/docs`.

## Quick start

```bash
cp .env.example .env          # add your OPENAI_API_KEY
make install
make dev                      # http://localhost:8000/docs
```

### Demo: generate a 4-question questionnaire

```bash
curl -s -X POST http://localhost:8000/generate \
  -H 'Content-Type: application/json' \
  -d '{
    "topic": "Python async/await",
    "audience": "backend engineers",
    "difficulty": "intermediate",
    "num_questions": 4,
    "question_types": ["multiple_choice", "short_answer"]
  }' | jq .
```

Response (truncated):

```json
{
  "session_id": "9b3f...",
  "questionnaire": {
    "topic": "Python async/await",
    "difficulty": "intermediate",
    "questions": [
      {
        "id": "q1",
        "type": "multiple_choice",
        "prompt": "What does `await` do?",
        "choices": ["..."],
        "expected_answer": "...",
        "rubric": "...",
        "points": 1
      }
    ]
  }
}
```

### Demo: submit answers

```bash
curl -s -X POST http://localhost:8000/validate \
  -H 'Content-Type: application/json' \
  -d '{
    "session_id": "9b3f...",
    "answers": [
      {"question_id": "q1", "answer": "B"},
      {"question_id": "q2", "answer": "It suspends the coroutine until the awaitable resolves."}
    ]
  }' | jq .
```

## Tests

```bash
make test
```

Tests use a `FakeLLM` fixture (`tests/conftest.py`) — they do **not** call OpenAI,
so they are deterministic and run without an API key.

## Docker

```bash
make docker-build
make docker-run
```

## Project layout

```
app/
  config.py          # pydantic-settings, env-driven config
  schemas.py         # Pydantic models (request, LLM, response)
  context_store.py   # InMemorySessionStore — links generation to validation
  llm.py             # OpenAI structured-output client + deterministic shortcut
  grading.py         # Report assembly and letter-grade mapping
  main.py            # FastAPI app, routes, DI wiring, lifespan
tests/
  conftest.py        # FakeLLM + TestClient fixtures
  test_api.py        # End-to-end happy path + edge cases
  test_grading.py    # Pure-function grading tests
```

## Notes on extending

- Swap `InMemorySessionStore` for Redis/Postgres by implementing the same async interface — `main.py` only depends on the public methods.
- Add streaming via FastAPI's `StreamingResponse` if you want to stream questions as the model emits them.
- The `LLMClient` Protocol in `app/llm.py` makes it trivial to back the service with a different provider for evaluation or fallback.
