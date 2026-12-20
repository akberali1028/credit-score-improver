import json
from pathlib import Path

import pytest

from app.models import CreditReport

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture
def sample_pdf() -> bytes:
    return (SAMPLES / "Sample_Credit_Report.pdf").read_bytes()


@pytest.fixture
def sample_report() -> CreditReport:
    return CreditReport.model_validate(json.loads((SAMPLES / "sample_extraction.json").read_text()))
