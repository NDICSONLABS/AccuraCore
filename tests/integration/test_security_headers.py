from __future__ import annotations

from webtest import TestApp

EXPECTED_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


def test_html_response_carries_strict_csp(test_app: TestApp) -> None:
    resp = test_app.get("/ui/sign-in")
    assert resp.headers["Content-Security-Policy"] == EXPECTED_CSP
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "no-referrer"


def test_json_response_carries_the_same_policy(test_app: TestApp) -> None:
    resp = test_app.get("/healthz")
    assert resp.headers["Content-Security-Policy"] == EXPECTED_CSP


def test_policy_forbids_inline_and_unsafe_evaluation(test_app: TestApp) -> None:
    policy = test_app.get("/ui/sign-in").headers["Content-Security-Policy"]
    assert "'unsafe-inline'" not in policy
    assert "'unsafe-eval'" not in policy
    assert "object-src 'none'" in policy
    assert "frame-ancestors 'none'" in policy
