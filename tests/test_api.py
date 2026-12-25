import json
import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scoring.api import app
from scoring.registry import Registry, assignment
from scoring.store import Store


@pytest.fixture
def client(tmp_path, monkeypatch):
    key = secrets.token_urlsafe(34)
    monkeypatch.setenv("API_KEY", key)
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    monkeypatch.delenv("STORE_BUCKET", raising=False)
    monkeypatch.delenv("LOCAL_DEMO", raising=False)
    monkeypatch.setenv("AB_PERCENT", "20")
    with TestClient(app, headers={"X-API-Key": key}) as c:
        yield c


@pytest.fixture
def example():
    return json.loads(Path("examples/request.json").read_text())


def test_auth(client, example):
    response = client.post("/api/predict", json=example, headers={"X-API-Key": "bad"})
    assert response.status_code == 401


def test_two_versions(client, example, capsys):
    assert client.get("/health").status_code == 200
    versions = client.get("/ready").json()["versions"]
    assert len(set(versions.values())) == 2
    for v in "AB":
        ident = next("app" + str(i) for i in range(100) if assignment("app" + str(i), 20) == v)
        payload = dict(example, client_id=ident)
        first = client.post("/api/predict", json=payload)
        assert first.status_code == 200
        assert first.json() == client.post("/api/predict", json=payload).json()
        result = first.json()
        assert result["variant"] == v and result["model_version"] == versions[v]
        assert 0 < result["probability"] < 1
        assert result["prediction"] == int(result["probability"] >= result["threshold"])
        logs = capsys.readouterr().out
        assert ident not in logs and "limit_bal" not in logs
        assert first.headers["X-Request-ID"] in logs
    metrics = client.get("/metrics").text
    for name in [
        "requests_total",
        "predictions_total",
        "request_duration_seconds_bucket",
        "probability_bucket",
        "shadow_disagreements_total",
        "monitor_timestamp_seconds",
    ]:
        assert "scoring_" + name in metrics


@pytest.mark.parametrize(
    "change",
    [
        {"client_id": "x/y"},
        {"limit_bal": 0},
        {"limit_bal": True},
        {"status": [1] * 5},
        {"status": [9] * 6},
        {"bill": [-10000001] * 6},
        {"paid": [-1] * 6},
        {"id": 1},
    ],
)
def test_bad_input(client, example, change):
    assert client.post("/api/predict", json={**example, **change}).status_code == 422


def test_allocation():
    assert assignment("one", 0) == "A"
    assert assignment("two", 100) == "B"
    n = sum(assignment(str(i), 20) == "B" for i in range(5000))
    assert 900 < n < 1100


def test_invalid_release_does_not_replace_model(monkeypatch, tmp_path):
    monkeypatch.delenv("STORE_BUCKET", raising=False)
    monkeypatch.setenv("STORE_DIR", str(tmp_path))
    store = Store()
    registry = Registry()
    before = registry.active["B"]
    digest = "0" * 64
    store.save("registry/current.json", {"version": "mlp-b-" + digest[:10], "sha256": digest})
    store.write(f"registry/{digest}/B.onnx", b"bad")
    with pytest.raises(ValueError):
        registry.refresh(store)
    assert registry.active["B"] is before
