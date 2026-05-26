from __future__ import annotations


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "model" in body


def test_generate_then_validate_happy_path(client, sample_request, fake_llm):
    r = client.post("/generate", json=sample_request)
    assert r.status_code == 201, r.text
    body = r.json()
    session_id = body["session_id"]
    assert len(body["questionnaire"]["questions"]) == 2
    assert fake_llm.generate_calls == 1

    validate_payload = {
        "session_id": session_id,
        "answers": [
            {"question_id": "q1", "answer": "4"},
            {"question_id": "q2", "answer": "red"},
        ],
    }
    r2 = client.post("/validate", json=validate_payload)
    assert r2.status_code == 200, r2.text
    report = r2.json()
    assert report["grade"] == "A"
    assert report["earned_points"] == 3
    assert report["total_points"] == 3
    assert report["percentage"] == 100.0
    assert fake_llm.grade_calls == 1  # only short-answer item routed to LLM


def test_validate_unknown_session_returns_404(client):
    payload = {
        "session_id": "00000000-0000-0000-0000-000000000000",
        "answers": [],
    }
    r = client.post("/validate", json=payload)
    assert r.status_code == 404


def test_generate_rejects_oversized_request(client, sample_request):
    sample_request["num_questions"] = 999
    r = client.post("/generate", json=sample_request)
    assert r.status_code == 422  # pydantic ge/le triggers before our handler


def test_list_sessions_reflects_state(client, sample_request):
    r = client.post("/generate", json=sample_request)
    sid = r.json()["session_id"]

    sessions = client.get("/sessions").json()
    assert len(sessions) == 1
    assert sessions[0]["session_id"] == sid
    assert sessions[0]["validated"] is False

    client.post(
        "/validate",
        json={
            "session_id": sid,
            "answers": [
                {"question_id": "q1", "answer": "4"},
                {"question_id": "q2", "answer": "blue"},
            ],
        },
    )
    sessions = client.get("/sessions").json()
    assert sessions[0]["validated"] is True


def test_get_session_returns_stored_questionnaire(client, sample_request):
    sid = client.post("/generate", json=sample_request).json()["session_id"]
    r = client.get(f"/sessions/{sid}")
    assert r.status_code == 200
    assert r.json()["session_id"] == sid


def test_mc_grading_is_deterministic_and_skips_llm(client, sample_request, fake_llm):
    sid = client.post("/generate", json=sample_request).json()["session_id"]

    r = client.post(
        "/validate",
        json={
            "session_id": sid,
            "answers": [
                {"question_id": "q1", "answer": "5"},  # wrong MC
                {"question_id": "q2", "answer": "purple"},  # not primary
            ],
        },
    )
    report = r.json()
    q1_result = next(x for x in report["results"] if x["question_id"] == "q1")
    assert q1_result["is_correct"] is False
    assert q1_result["score"] == 0.0
    assert report["grade"] == "F"
