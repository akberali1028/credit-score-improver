"""Saved analyses in Postgres. Only the structured result, which has no personal fields: never the PDF or its text."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import JSON, DateTime, String, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

DEFAULT_URL = "postgresql+psycopg://creditscore:creditscore@localhost:5432/creditscore"  # docker-compose.yml
JSONType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class SavedAnalysis(Base):
    __tablename__ = "analyses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    report: Mapped[dict] = mapped_column(JSONType)
    analysis: Mapped[dict] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


@lru_cache
def engine() -> Engine:
    """Connect on first Save, so the app still starts when the database is down."""
    url = os.getenv("DATABASE_URL", DEFAULT_URL)
    eng = create_engine(url, pool_pre_ping=True,
                        connect_args={"connect_timeout": 3} if url.startswith("postgresql") else {})
    Base.metadata.create_all(eng)  # shortcut: no migrations, fine for one table; add Alembic when the schema changes
    return eng


def save_analysis(report: dict, analysis: dict) -> str:
    with Session(engine()) as session:
        row = SavedAnalysis(report=report, analysis=analysis)
        session.add(row)
        session.commit()
        return row.id
