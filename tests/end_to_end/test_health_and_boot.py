from __future__ import annotations

from webtest import TestApp


def test_healthz_echoes_correlation(test_app: TestApp) -> None:
    resp = test_app.get("/healthz", headers={"X-Correlation-ID": "corr-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Correlation-ID"] == "corr-123"
    assert resp.json["status"] == "ok"


def test_healthz_generates_correlation(test_app: TestApp) -> None:
    resp = test_app.get("/healthz")
    assert resp.headers["X-Correlation-ID"]


def test_readyz(test_app: TestApp) -> None:
    resp = test_app.get("/readyz")
    assert resp.status_code == 200
    assert resp.json["database"] is True


def test_404_json_envelope(test_app: TestApp) -> None:
    resp = test_app.get("/nope", expect_errors=True)
    assert resp.status_code == 404
    assert resp.json["error"]["code"] == "NOT_FOUND"


def test_413_json_envelope(test_app: TestApp) -> None:
    resp = test_app.post("/healthz", b"x" * 2_000_000, expect_errors=True)
    assert resp.status_code == 413
    assert resp.json["error"]["code"] == "PAYLOAD_TOO_LARGE"
