# ADR-0002: Do not adopt ziggurat_foundations; explicit identity/RBAC module

- Status: PROPOSED (stakeholder approval requested)
- Date: 2026-11-24
- Evidence: docs/phase-0/dependency-verification.md (source commit 86f0730f5912)

## Evaluation against the mandated adoption conditions

1. "Current release supports selected Python and SQLAlchemy": PARTIALLY VERIFIED.
   CHANGES 1.0.0 (2026-11-10) states "Add support for SQLAlchemy 2.0+", but setup.py
   leaves sqlalchemy unpinned, declares no requires-python, and the prior test matrix
   was Python 3.6–3.10. user.py still imports sqlalchemy.ext.declarative.declared_attr
   (deprecated location; SA 2.1 survival unverified). No evidence of SA 2.1 / Py 3.12+
   testing was found. Condition not demonstrably true.
2. Clean Alembic/session integration: RISK. Models keep a global DBSession fallback
   (pylons-style threadlocal) which our architecture forbids; ziggurat ships its own
   alembic history machinery that would need merging with ours.
3. License: PASS (BSD).
4. Extendable permission model without bypasses: PARTIAL. Generic user/group/resource
   permissions do not express organization membership + legal-entity access +
   separation of duties; we would build all finance authorization ourselves regardless.
5. Isolation tests: required either way; adoption adds work, not removes it.

## Decision

Implement `accura.modules.identity` explicitly:
- SA 2.1 models (Mapped/mapped_column): users, credentials, sessions, org memberships,
  entity memberships, roles as configurable permission bundles, SoD policy records.
- Password hashing: argon2-cffi ==25.1.0 (maintained; verified PyPI 2025-06-03), never
  passlib (unpinned transitive of ziggurat; maintenance concerns), never custom crypto.
- Pyramid 2.1 security policy; cookie-backed sessions with server-side session records
  for revocation; CSRF token check for cookie-authenticated unsafe methods; login
  throttling; generic auth failure messages; single-use short-lived reset tokens
  stored hashed.
- Every read/write enforces organization + legal-entity scope server-side; ziggurat's
  generic "resource permission" would never have proven entity authorization anyway.

## Revisit gate (if a stakeholder prefers adoption)

Time-boxed Phase 2 spike must prove, on PostgreSQL + SA 2.1.9 + Py 3.12/3.13:
import survival of ext.declarative.declared_attr; no global DBSession usage; passlib
replaced by our hasher; migration history merged; full cross-tenant isolation suite
green. Until then ziggurat_foundations is NOT a dependency.

## Consequences

Slightly more identity code to own; materially smaller and auditable dependency
surface; no framework-agnostic permission semantics leaking into finance authorization.