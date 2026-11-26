# Roles and permissions

- The permission catalog and default role templates live in `identity`
  (`DEFAULT_ROLES`, `Permission`) and are published via `identity.public`.
- Organization owns org-scoped role rows and memberships.

## Template vs custom roles

| `roles.permissions` | Meaning |
|---|---|
| `NULL` | Follows the current catalog template for that role name |
| JSON array | Explicit custom snapshot; never changes with the catalog |

Resolution happens in `ManageAccess.effective_permissions`. There is **no privileged
role name** in the authorization path. A `NULL` role whose name is not a known template
resolves to the empty set (fail-closed).

Consequence: adding a permission to the catalog immediately reaches every existing
template role, including `admin`. Editing a role (future use case) must write an explicit
array, which detaches it from the template.

`GET /roles` reports `template: true|false` alongside the effective permissions so the
UI never displays a stale snapshot.

## Migration 0006

Sets `permissions = NULL` for the four seeded template names. This is safe only because
no role-editing use case exists yet, so every row is an unmodified template, and
`create_role` rejects duplicate names within an org (custom roles cannot occupy template
names). **0006 is deliberately not reversible** — the discarded snapshots cannot be
reconstructed; restore from backup instead.