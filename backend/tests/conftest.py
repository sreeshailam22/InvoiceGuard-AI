"""Shared pytest fixtures using isolated temporary SQLite database and upload directory."""

from __future__ import annotations

import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.database import Base
from app.main import create_app
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker


@pytest.fixture()
def test_env(tmp_path: Path):
    db_file = tmp_path / "test_invoiceguard.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        database_url=f"sqlite:///{db_file.as_posix()}",
        upload_dir=str(upload_dir),
        gemini_api_key="",  # Ensure deterministic test mode unless explicitly tested
        max_file_size_mb=10,
    )

    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_pragmas(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    app = create_app()

    def override_get_settings():
        return settings

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    from app.database import get_db
    app.dependency_overrides[get_settings] = override_get_settings
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield client, TestingSessionLocal, settings, tmp_path

    engine.dispose()
