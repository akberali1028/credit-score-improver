import pytest
from fastapi.testclient import TestClient

from app import graph
from app.llm import DEFAULT_MODEL, FALLBACK_MODEL, AIUnavailable
from app.main import app


@pytest.fixture
def fake_llm(monkeypatch, sample_report):
    """Replace Groq: `answers[model]` is what each model returns (a report, or an exception)."""
    calls: list[tuple[str, str]] = []
    answers: dict = {DEFAULT_MODEL: sample_report, FALLBACK_MODEL: sample_report}

    async def fake(*, system_prompt, user_prompt, schema, model, backup_model=None):
        calls.append((model, user_prompt))
        answer = answers[model]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(graph, "structured_completion", fake)
    return calls, answers


async def test_good_extraction_skips_fallback(fake_llm, sample_pdf):
    calls, _ = fake_llm
    state = await graph.intake_graph.ainvoke({"file_content": sample_pdf})
    assert [c[0] for c in calls] == [DEFAULT_MODEL]
    assert state["problems"] == [] and state["used_fallback_model"] is False
    assert "ROHAN" not in calls[0][1]  # the LLM never sees the name


async def test_bad_extraction_retries_with_120b(fake_llm, sample_pdf, sample_report):
    calls, answers = fake_llm
    bad = sample_report.model_copy(deep=True)
    bad.accounts[0].payment_history[3].code = "3O"
    answers[DEFAULT_MODEL] = bad
    state = await graph.intake_graph.ainvoke({"file_content": sample_pdf})
    assert [c[0] for c in calls] == [DEFAULT_MODEL, FALLBACK_MODEL]
    assert state["problems"] == [] and state["used_fallback_model"] is True


async def test_unusable_answers_from_both_models(fake_llm, sample_pdf):
    _, answers = fake_llm
    answers[DEFAULT_MODEL] = answers[FALLBACK_MODEL] = ValueError("bad json")
    state = await graph.intake_graph.ainvoke({"file_content": sample_pdf})
    assert state["report"] is None


def test_extract_endpoint_errors(fake_llm, sample_pdf):
    _, answers = fake_llm
    client = TestClient(app)
    ok = client.post("/api/report/extract", files={"file": ("r.pdf", sample_pdf, "application/pdf")})
    assert ok.status_code == 200 and ok.json()["report"]["score"] == 728

    not_pdf = client.post("/api/report/extract", files={"file": ("r.txt", b"hello", "text/plain")})
    assert not_pdf.status_code == 400

    answers[DEFAULT_MODEL] = AIUnavailable("Too many requests. Try again in a bit.")
    other_pdf = sample_pdf + b"\n% not the sample\n"  # the sample itself falls back to offline data
    busy = client.post("/api/report/extract", files={"file": ("r.pdf", other_pdf, "application/pdf")})
    assert busy.status_code == 503 and busy.json()["detail"].startswith("Too many requests")
