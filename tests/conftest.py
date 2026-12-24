"""Shared pytest fixtures using an isolated temporary SQLite database seeded with the real dataset."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Configure an isolated test DB BEFORE importing app modules
_TEST_DB = ROOT / "test_twiggy.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_database  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    if _TEST_DB.exists():
        _TEST_DB.unlink()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    yield
    engine.dispose()
    for suffix in ("", "-wal", "-shm"):
        p = Path(f"{_TEST_DB}{suffix}")
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass


@pytest.fixture(scope="session")
def client(setup_test_db):
    with TestClient(app) as c:
        yield c


def make_user_token(client: TestClient, *, diet="veg", allergens=None, city="Bengaluru", budget=500) -> tuple[str, dict]:
    res = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    return body["token"], body["user"]


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
