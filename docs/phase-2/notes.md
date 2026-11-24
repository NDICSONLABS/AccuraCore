# Phase 2 conventions (documented, non-accounting)

- Identity owns users/credentials/sessions/permission catalog/SoD mechanics.
  Organization owns orgs/entities/memberships/org-scoped role bundles + SoD rules.
  Rationale: role bundles are org-scoped access grants; keeps dependencies acyclic.
- Cross-module references are id-only (no cross-module FK/ORM). Ports wired in composition.
- Password: argon2-cffi; 12-128 chars; rehash on login when params stale.
- Sessions: server-side, sha256(token) stored; cookie HttpOnly/SameSite=Lax/Secure-per-env;
  TTL SESSION_TTL_HOURS (default 12). Logout/change-password/reset revoke sessions.
- CSRF: per-session token; X-CSRF-Token required on cookie-authenticated mutating routes.
- Login throttle: 10 attempts / 900s per (email,ip); 429 on exceed.
- SoD rules start EMPTY (D-12); admin-configurable; enforced on role assignment.
- Password-reset DELIVERY is gated (no email channel yet); token lifecycle implemented;
  dev/test only reveals token. Prod returns accepted without token.
- Default role bundles are product defaults, editable per org; not accounting policy.
- Entity config stores jurisdiction/framework as configurable labels; no compliance asserted.