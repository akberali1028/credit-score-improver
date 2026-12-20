import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import db, graph
from app.llm import AIUnavailable
from app.main import app

DOWN = AIUnavailable("The AI service is unreachable right now. Try again in a bit.")


@pytest.fixture
def ai_down(monkeypatch):
    async def fake(**_):
        raise DOWN

    monkeypatch.setattr(graph, "structured_completion", fake)


def test_sample_pdf_works_offline(ai_down, sample_pdf, sample_report):
    client = TestClient(app)
    res = client.post("/api/report/extract", files={"file": ("s.pdf", sample_pdf, "application/pdf")})
    assert res.status_code == 200
    assert res.json()["offline"] is True and res.json()["report"] == sample_report.model_dump()

    res = client.post("/api/report/analyze", json={"report": sample_report.model_dump()})
    body = res.json()
    assert body["offline"] is True and body["explanations_error"] is None
    assert all(i["explanation"] for i in body["analysis"]["issues"])


def test_other_pdfs_still_fail_offline(ai_down, sample_pdf, sample_report):
    client = TestClient(app)
    other = sample_pdf + b"\n% a different file\n"  # same text, different bytes: not the sample
    assert client.post("/api/report/extract", files={"file": ("o.pdf", other, "application/pdf")}).status_code == 503

    edited = sample_report.model_copy(update={"score": 700})  # an edited report gets no saved paragraphs
    body = client.post("/api/report/analyze", json={"report": edited.model_dump()}).json()
    assert body["offline"] is False and body["explanations_error"].startswith("The AI service is unreachable")


@pytest.fixture
def database(monkeypatch, tmp_path):
    def use(url):
        monkeypatch.setenv("DATABASE_URL", url)
        db.engine.cache_clear()

    yield use
    db.engine.cache_clear()


def test_save(database, tmp_path, sample_report, ai_down):
    database(f"sqlite:///{tmp_path / 'test.db'}")
    client = TestClient(app)
    analysis = client.post("/api/report/analyze", json={"report": sample_report.model_dump()}).json()["analysis"]
    res = client.post("/api/analyses", json={"report": sample_report.model_dump(), "analysis": analysis})
    assert res.status_code == 201
    with Session(db.engine()) as session:
        row = session.scalars(select(db.SavedAnalysis)).one()
    assert row.id == res.json()["id"] and row.report["score"] == 728
    assert row.analysis["card_utilisation_overall"] == 51.4


def test_save_when_database_is_down(database, tmp_path, sample_report, ai_down):
    database(f"sqlite:///{tmp_path / 'missing-folder' / 'test.db'}")
    client = TestClient(app)
    analysis = client.post("/api/report/analyze", json={"report": sample_report.model_dump()}).json()["analysis"]
    res = client.post("/api/analyses", json={"report": sample_report.model_dump(), "analysis": analysis})
    assert res.status_code == 503 and res.json()["detail"] == "Couldn't save right now. Try again in a bit."
