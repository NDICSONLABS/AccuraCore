from __future__ import annotations

# Placeholder for domain event bus / message broker wiring
EVENT_BUS = None
"""After-commit reactions use a transactional outbox (Phase 4).

No in-process global event bus is used; this namespace is reserved for outbox
wiring and idempotent consumers.
"""
