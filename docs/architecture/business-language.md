# Ubiquitous language & module ownership

One term per concept, used identically in code, routes, DTOs, DB columns, tests and UI.
Synonyms in parentheses are **forbidden** in the codebase.

| Term | Meaning | Forbidden synonyms |
|---|---|---|
| organization | Tenant boundary; owns legal entities and memberships | tenant, account, company |
| legal entity | Accounting subject; every financial record belongs to exactly one | company, business, branch |
| membership | A user's access grant in an organization, optionally scoped to one legal entity | user_role, assignment |
| role | Named, configurable bundle of permissions, scoped to an organization | group, profile |
| permission | Single allowed action, e.g. `accounting.post` | privilege, right |
| customer | Party we invoice | client, debtor |
| supplier | Party that bills us | vendor, creditor |
| invoice | Sales document requesting payment | sales_order, bill (sales) |
| credit note | Sales document reducing an invoice | refund_note |
| receipt | Money received from a customer | collection, deposit |
| bill | Purchase document requesting our payment | purchase_invoice, vendor_invoice |
| payment | Money sent to a supplier | disbursement |
| allocation | Application of a receipt/payment to an invoice/bill | matching, settlement |
| journal | Balanced double-entry record (draft, posted, reversed) | entry, transaction, voucher |
| period | Date-bounded accounting window with a status | fiscal_month, cycle |
| account | Chart-of-accounts entry owned by a legal entity | ledger_account, gl_code |

## Bounded contexts and what they own

- **identity** — users, credentials, sessions, password reset, login throttling, the
  permission catalog, separation-of-duties evaluation. Owns: `users`, `auth_sessions`,
  `password_reset_tokens`, `login_throttle`. Does NOT own memberships or roles.
- **organization** — organizations, legal entities, memberships, organization-scoped role
  bundles, SoD rules, permission resolution for a (user, organization, entity) scope.
  Owns: `organizations`, `legal_entities`, `roles`, `memberships`, `sod_rules`.
- **accounting** — chart of accounts, periods, journals, posting/reversal, and the
  `python-accounting` adapter (the only place that imports the library).
- **sales** — customers, invoices, credit notes, receipts, receipt allocations.
- **purchasing** — suppliers, bills, payments, payment allocations.
  **The term is `purchasing`. `procurement` is not used anywhere.**
- **reporting** — trial balance, general ledger, configurable statement definitions, exports.
- **audit** — immutable audit events and the transactional outbox.

## Module layout rule

Folders exist only when they carry responsibility:
`domain/` (concepts, policies, errors), `application/` (one file per use case + `ports.py`),
`infrastructure/` (technology-named, e.g. `sqlalchemy/`), `api/` (`routes/views/schemas`),
`tests/` (`unit/`, `integration/`). No layer may exist only to forward calls.
Cross-module imports go through `<module>.public` only; cross-module rows reference by id.