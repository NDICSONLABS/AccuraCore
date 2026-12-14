# Suppressed upstream deprecations

Each entry is a temporary suppression with an exit condition. They are not "fixed" —
they are tracked. Review on every dependency bump.

| Warning | Emitted by | Why it happens | Exit condition | Blocks |
|---|---|---|---|---|
| `'cgi' is deprecated` | `webob.compat` | webob imports stdlib `cgi`, removed in Python 3.13 | Upgrade webob to a release that drops `cgi` | Python 3.13+ (C-4) |
| `datetime.utcnow() is deprecated` | `webob.cookies` | webob uses naive UTC internally | Upgrade webob | Python 3.13+ |
| `pkg_resources is deprecated as an API` | `pyramid.asset` | Pyramid 2.1 imports `pkg_resources` | Upgrade Pyramid, or drop `setuptools<81` pin | setuptools 81+ (C-3) |
| `declare_namespace('paste')` | `pkg_resources` | PasteDeploy uses legacy namespace packages | Upstream PEP 420 migration | setuptools 81+ |

Policy: `error::DeprecationWarning:accura\..*` makes deprecations originating in **our**
modules fail the suite. Only the four upstream entries above are ignored. Do not widen
this list to hide a warning from `accura.*` — fix the cause.

Alembic's `path_separator` warning is **not** suppressed; it was resolved by configuration
in `alembic.ini`.

### webob.response — datetime.utcnow() in Expires header

Trigger: `config.add_static_view(..., cache_max_age=3600)` sets `Response.expires`,
which WebOb 1.8.11 computes with `datetime.utcnow()`.
Surfaced by: tests/integration/test_ui_sign_in.py::test_stylesheet_is_served_with_correct_mimetype
Owner: upstream (WebOb 1.8.11). Not fixable in application code.
Exit condition: WebOb releases a version using timezone-aware datetimes in
`Response.expires`. On upgrade, delete the `webob\.response` filter and re-run the
gate; if no warning appears, the entry is closed.
Not avoided by removing cache_max_age: that would drop static-asset caching to
silence a log line.