"""The server must not start with an invalid policy."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from core.policies import PolicyError


def test_app_starts_with_the_real_policies() -> None:
    with TestClient(create_app(database_url="sqlite://")) as client:
        assert client.get("/api/health").json() == {"status": "ok"}


def test_app_refuses_to_start_with_a_bad_policy(tmp_path: Path) -> None:
    (tmp_path / "health").mkdir()
    (tmp_path / "health" / "72148.json").write_text("{}", encoding="utf-8")
    with pytest.raises(PolicyError), TestClient(create_app(tmp_path)):
        pass
