import pytest
from fastapi.testclient import TestClient

from app import graph
from app.analyzer import analyze
from app.llm import AIUnavailable
from app.main import app
from app.models import Explanation, Explanations


@pytest.fixture
def fake_explain(monkeypatch):
    """Replace Groq for the explain node. Set box["answer"] to Explanations or an exception."""
    box: dict = {}

    async def fake(*, system_prompt, user_prompt, schema, model, backup_model=None):
        box["prompt"] = user_prompt
        if isinstance(box["answer"], Exception):
            raise box["answer"]
        return box["answer"]

    monkeypatch.setattr(graph, "structured_completion", fake)
    return box


def test_number_guard(sample_report):
    issue = analyze(sample_report).issues[0]  # HDFC utilisation: evidence has 84,000 / 1,00,000 / 84%
    assert graph.numbers_ok("Paying ₹54,000 brings you to 30% of your limit.", issue)
    assert graph.numbers_ok("High usage tells lenders you rely on credit.", issue)
    assert not graph.numbers_ok("This could cost you 50 points.", issue)  # invented number
    assert not graph.numbers_ok("Most lenders want under 20%.", issue)


async def test_explanations_attached_and_bad_ones_dropped(fake_explain, sample_report):
    hdfc = "utilisation:XXXXXXXXXXXX4821"
    fake_explain["answer"] = Explanations(explanations=[
        Explanation(issue_id=hdfc, explanation="Using most of your limit looks risky to lenders."),
        Explanation(issue_id="enquiries", explanation="Each application can cost you 10 points."),
        Explanation(issue_id="made-up-id", explanation="Ignored."),
    ])
    state = await graph.analysis_graph.ainvoke({"report": sample_report.model_dump()})
    issues = {i["id"]: i for i in state["analysis"]["issues"]}
    assert issues[hdfc]["explanation"] == "Using most of your limit looks risky to lenders."
    assert issues["enquiries"]["explanation"] is None  # "10 points" isn't in the data: dropped
    assert state["explanations_error"] is None
    assert "ROHAN" not in fake_explain["prompt"]


async def test_analysis_still_works_when_ai_is_down(fake_explain, sample_report):
    fake_explain["answer"] = AIUnavailable("The AI service is unreachable right now. Try again in a bit.")
    state = await graph.analysis_graph.ainvoke({"report": sample_report.model_dump()})
    assert len(state["analysis"]["issues"]) == 4
    assert all(i["explanation"] is None for i in state["analysis"]["issues"])
    assert state["explanations_error"].startswith("The AI service is unreachable")


def test_analyze_endpoint_blocks_bad_dates(fake_explain, sample_report):
    fake_explain["answer"] = Explanations(explanations=[])
    client = TestClient(app)
    ok = client.post("/api/report/analyze", json={"report": sample_report.model_dump()})
    assert ok.status_code == 200 and ok.json()["analysis"]["card_utilisation_overall"] == 51.4

    sample_report.accounts[0].payment_history[0].month = "NOV-26"
    bad = client.post("/api/report/analyze", json={"report": sample_report.model_dump()})
    assert bad.status_code == 422 and "should look like 2026-08" in bad.json()["detail"]


def test_savings_endpoint():
    client = TestClient(app)
    ok = client.post("/api/savings", json={"rate": 8.75, "principal": 5000000, "months": 240, "score": 728})
    assert ok.status_code == 200 and ok.json()["rows"][3]["savings"] == 567248
    assert client.post("/api/savings", json={"rate": 0, "principal": 1, "months": 1}).status_code == 422
