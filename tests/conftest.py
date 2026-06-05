"""Pytest fixtures. Forces an isolated in-memory-ish SQLite DB for tests."""
from __future__ import annotations

import os

# Must be set BEFORE importing any app module that reads settings.
os.environ.setdefault("AFD_DATABASE_URL", "sqlite:///./test_afd.db")
os.environ.setdefault("AFD_SLACK_ENABLED", "false")
os.environ.setdefault("AFD_SCHEDULER_ENABLED", "false")
os.environ.setdefault("AFD_LOG_JSON", "false")

import pytest  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

import app.models  # noqa: E402,F401
from app.db import Base, SessionLocal, engine  # noqa: E402


@pytest.fixture()
def db(tmp_path, monkeypatch) -> Session:
    # Point the quarantine file at a temp location for each test.
    monkeypatch.setenv("AFD_QUARANTINE_FILE", str(tmp_path / "quarantine.yaml"))
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
