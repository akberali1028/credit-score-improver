import pytest
from fastapi.testclient import TestClient

from app import chat_graph
from app.llm import AIUnavailable
from app.main import app
from app.models import ChatPlan, ScenarioChange

HDFC, SBI = "XXXXXXXXXXXX4821", "XXXXXXXXXXXX1107"


def change(kind, account_ref=None, amount=None, months=None):
    return ScenarioChange(kind=kind, account_ref=account_ref, amount=amount, months=months)


@pytest.fixture
def fake_ai(monkeypatch):
    """Replace Groq for the planner. Set box["answer"] to a ChatPlan or an exception."""
    box: dict = {}

    async def fake(*, system_prompt, user_prompt, schema, model, backup_model=None):
        box["prompt"] = user_prompt
        if isinstance(box["answer"], Exception):
            raise box["answer"]
        return box["answer"]

    monkeypatch.setattr(chat_graph, "structured_completion", fake)
    return box


def ask(report, message, changes=(), history=()):
    return chat_graph.chat_graph.ainvoke({
        "message": message, "history": list(history), "report": report.model_dump(),
        "changes": [c.model_dump() for c in changes],
    })


def test_amounts_in():
    assert chat_graph.amounts_in("pay ₹59k, then 1.5 lakh and 84,000 over 6 months") == {59_000, 1_50_000, 84_000, 6}


def test_trim_history_drops_oldest():
    history = [{"role": "user", "content": "a" * 2000}, {"role": "assistant", "content": "short"}]
    assert chat_graph.trim_history(history, budget=100) == [history[1]]


async def test_pay_59k_on_hdfc(fake_ai, sample_report):
    """PLAN.md section 14: HDFC 84% -> 25% (issue gone); overall 51.4% -> 17.7%. Numbers come from code."""
    fake_ai["answer"] = ChatPlan(answer="Paying down HDFC is the biggest win here.",
                                 changes=[change("pay_down", HDFC, 59_000)])
    state = await ask(sample_report, "What if I pay ₹59k on my HDFC card?")
    assert state["answer"] == "Paying down HDFC is the biggest win here."
    assert state["applied"] == ["Pay ₹59,000 off HDFC BANK credit card"]
    lines = {(d["label"], d["before"], d["after"]) for d in state["diff"]}
    assert ("Overall card utilisation", "51.4%", "17.7%") in lines
    assert ("HDFC BANK credit card: high utilisation", "High impact", "resolved") in lines
    assert "ROHAN" not in fake_ai["prompt"]


async def test_changes_stack(fake_ai, sample_report):
    fake_ai["answer"] = ChatPlan(answer="Waiting lets the applications age.", changes=[change("wait_months", months=6)])
    state = await ask(sample_report, "And if I stop applying?", changes=[change("pay_down", HDFC, 59_000)])
    assert state["applied"] == ["Pay ₹59,000 off HDFC BANK credit card",
                                "Wait 6 months with no new credit applications"]
    assert len(state["all_changes"]) == 2
    assert "Pretend changes already applied" in fake_ai["prompt"]
    lines = {(d["label"], d["before"], d["after"]) for d in state["diff"]}
    assert ("Applications in the last 6 months", "4", "0") in lines


async def test_invented_and_impossible_changes_are_skipped(fake_ai, sample_report):
    fake_ai["answer"] = ChatPlan(answer="Pausing applications helps.", changes=[
        change("pay_down", HDFC, 40_000),  # the user never said 40,000
        change("set_balance", "NOPE", 0),  # no such account
        change("clear_overdue", SBI),  # nothing overdue
        change("wait_months", months=600),
        change("set_balance", SBI, 0),  # paying off: allowed
    ])
    state = await ask(sample_report, "what if I stop applying for 6 months")
    assert state["applied"] == ["Set the STATE BANK OF INDIA credit card balance to ₹0"]
    assert len(state["notes"]) == 4


async def test_answer_with_made_up_numbers_is_replaced(fake_ai, sample_report):
    fake_ai["answer"] = ChatPlan(answer="Your score would rise by 40 points.", changes=[])
    state = await ask(sample_report, "Why does utilisation matter?")
    assert state["answer"] == chat_graph.NO_ANSWER
    assert "diff" not in state  # no changes at all: the what-if step is skipped


def test_chat_route(fake_ai, sample_report):
    client = TestClient(app)
    fake_ai["answer"] = ChatPlan(answer="High usage worries lenders.", changes=[])
    body = {"message": "Why does utilisation matter?", "history": [], "report": sample_report.model_dump(), "changes": []}
    ok = client.post("/api/report/chat", json=body)
    assert ok.status_code == 200
    assert ok.json() == {"answer": "High usage worries lenders.", "changes": [], "applied": [], "diff": [], "notes": []}

    assert client.post("/api/report/chat", json=dict(body, message="x" * 501)).status_code == 422

    fake_ai["answer"] = AIUnavailable("Too many requests. Try again in a bit.")
    down = client.post("/api/report/chat", json=body)
    assert down.status_code == 503 and down.json()["detail"] == "Too many requests. Try again in a bit."
