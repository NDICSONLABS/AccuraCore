# Decisions needed before production accounting use

Owner legend: ACCT = qualified accounting stakeholder; LEGAL = legal counsel;
PROD = product owner; ENG = engineering (documented conventional choice allowed).
Nothing here is silently decided in code. Each item is configurable or gated.

## Framework & jurisdiction

- D-01 (ACCT/LEGAL) Authoritative texts. VERIFIED: SYCEBNL is an OHADA Uniform Act,
  adopted 2022-12-22 (Niamey), JO OHADA 2023-02-22, in force 2024-01-01
  (https://www.ohada.org/acte-uniforme-relatif-au-systeme-comptable-des-entites-a-but-non-lucratif/).
  Cameroon is an OHADA member state. The uploaded "SYCEBUNOL – ONEC PROJECT" PDF uses a
  different acronym and appears to be a pre-adoption draft; the uploaded guide matches
  the OHADA guide. NEEDED: obtain the enacted AU + official guide + official plan
  comptable from biblio.ohada.org and declare them the authoritative seed/mapping
  source. Gate: statutory report definitions and CoA seed remain blocked until then.
- D-02 (ACCT) Entity regime per legal entity: "associations/fondations et assimilés"
  vs "projets de développement et assimilés". Guide evidence: projets do NOT record
  depreciation (App 8 §5), neutralize operating charges via 462→702, carry forward
  unused investment funds 162→165 with 01/01 extourne, and owe the emplois-ressources
  and exécution-budgétaire tables (Apps 21–22); associations depreciate and use
  167→7923, 1049→703, 165→7925, 1417→799 patterns. Config: entity.accounting_regime.
  Gate: regime-specific posting templates and statements disabled until set.
- D-20 (ACCT/LEGAL) Cameroon-specific overlays (tax exemptions for EBNL, filing
  obligations, donor-reporting clauses): none verified in sources; do not invent.

## Chart of accounts & statements

- D-03 (ACCT) Official plan comptable seed. The guide contains worked examples only,
  with internal inconsistencies proving examples are not normative: App 3 credits 2838
  for building depreciation while App 5 uses 28313 and the correspondance table lists
  2831; App 20's note table shows 2,864,880 while its own computation is 8,325×346 =
  2,880,450. A secondary site claims 1,130 accounts (plan-comptable-ohada.com/sycebnl/)
  — unverified. NEEDED: official nomenclature file; until then CoA is user-entered and
  statutory mappings are blocked.
- D-04 (ACCT) Statutory statement definitions: approve the uploaded presentation doc's
  Bilan (AA–DZ), Compte de résultat (RA–XE), TFT (ZA–ZG), Notes 1–34 and the
  correspondance tables (incl. projet adjustments (1)–(8), (a)–(d)) as versioned mapping
  definitions, or replace with the official text. Note 33 is presented in thousands of
  francs; Note 34 applies only above 250 persons including volunteers. Gate: financial
  statement generation shows unmapped-account warnings and refuses unapproved versions.
- D-05 (ACCT/ENG) Class 9 contributions volontaires en nature are extra-comptable
  (Apps 10/20; Note 1). Decision: keep them OUT of the engine ledger in an app-owned
  CVN register (recommended) vs a segregated engine journal kind. Valuation inputs
  (e.g., SMIG hourly rate) are entered data, never computed rules. Gate: CVN posting UI
  disabled until chosen.
- D-06 (ACCT) Which fund-mechanics templates are automated vs manual journals per
  regime: 1049/703; 165/7925; 167/7923 (+1679/192 provisions on legs); 1417/799
  quote-part; 171/7961 usufruit; 172/7962 legs non reçus; 462/702; 162↔165 extourne;
  476 charges d'avance; 4713/6035/345 dons en nature; 4731/4732 notifications;
  475/4751 engagements; 1851 dépôts; 103 droit d'entrée; 7046 mécénat.
- D-07 (ACCT/ENG) Donor/fund tracking: guide Ch.3 permits account-code suffixes per
  bailleur (e.g., 245125/245142) with mandatory combined statements. Recommended:
  analytic dimension (fund/donor/project axes) instead of code suffixes. This changes
  CoA shape and reporting; needs explicit approval.

## Money, periods, numbering

- D-08 (ACCT) Tax: no rates/regimes exist in the sources. Tax codes are configuration
  data; computation disabled until a verified regime is supplied. Engine Tax model
  exists but rates/rounding remain gated.
- D-09 (ACCT/ENG) Currency & capacity: base XAF for Cameroon entities (confirm ISO 4217
  exponent 0 at config time). Engine stores DECIMAL(13,4): |amount| < 1,000,000,000.
  Confirm no entity/donor budget exceeds this; if it can, ADR-0001 fallback triggers.
  Presentation rounding (incl. Note 33 thousands) is an explicit approved policy.
- D-10 (ACCT) Fiscal year & periods: guide closes 31/12; confirm per-entity FY start,
  period granularity, and the adjusting-period policy (engine ADJUSTING admits only
  JOURNAL_ENTRY). Engine auto-rolls ReportingPeriod on wall-clock today and rejects
  dates exactly at period start — adapter convention must be approved (CT-06/CT-07).
- D-11 (PROD/ACCT) Document numbering: engine generates {prefix}{period:02}/{n:04} per
  type/entity; app document numbers (INV/BILL/CN/RCPT/PMT/JE) need approved formats,
  sequences, and reset policy.
- D-19 (ACCT) Opening balances / first-time adoption cutover policy (à-nouveaux),
  including SYCEBNL transition restatements (Note 4). Engine has opening-balance
  support; the migration policy itself is unverified and blocked.

## Authorization, operations, UI

- D-12 (PROD/ACCT) Approval thresholds and separation-of-duties policy (creator ≠
  approver/poster where configured).
- D-13 (ACCT) Definitions of cash/bank/posting accounts per entity (52, 57, 5211, 56…)
  and unallocated receipt treatment (avances/419x vs suspense) — guide does not fix one.
- D-14 (LEGAL/PROD) Retention & deletion: drafts, attachments, exports; engine
  soft-delete (Recycled) vs destroy semantics must map to the approved policy.
- D-15 (ENG/PROD) Tenant isolation deployment: row-level entity scoping (engine
  IsolatingMixin + app org/entity checks) is the default; RLS/separate-DB options open.
  Privacy note: engine ledger hash chain links rows across entities (CT-10).
- D-16 (PROD) Auth/SSO: mockups show "Continue with Google"; SSO is NOT approved scope.
  Default: local auth + argon2 (ADR-0002). Session/cookie policy documented in Phase 2.
- D-17 (PROD/ACCT) Sign-off on ADR-0001 (conditional engine adoption + fallback) and
  ADR-0002 (no ziggurat).
- D-18 (PROD/LEGAL) File storage location, export retention, download TTLs.

## Resolved — product owner, 2026-11-26

### D-13 Unallocated cash treatment — RESOLVED
Default: unallocated receipt cash credits Accounts Receivable, producing a credit
balance on the customer control account. Per-entity option
`unallocated_cash_to_advances` reclassifies the unallocated portion to a Customer
Advances liability account instead.

Consequence: in default mode AR control != sum of open invoice balances. Unallocated
customer cash must be reported as a separate derived figure so receivables remain
reconcilable. Statutory presentation reclassification (SYCEBUNOL asset line BD vs
liability line DG, accounts 41 / 419) is a Phase 7 reporting concern, not a posting rule.

### D-14 Receipt approval workflow — RESOLVED
Receipts post directly from DRAFT. No approval state, no separation-of-duties check.
Atomicity, idempotency, immutability and reversal still apply.

Scope limit: post-posting allocation is permitted in default mode (sub-ledger only,
no GL effect). In advances mode it is blocked in Phase 5B because it requires an
Advances->AR reclassification journal that has not been specified.

## R-5 — Advances impairment routing (Q5/Q6/Q7) — RESOLVED

The `xx9` series is *Dépréciations des avances et acomptes versus sur
immobilisations*. It impairs accounts 251 / 252, which the Bilan presents on the
dedicated advance lines AG and AN — not on the underlying asset lines.

- `2919` → **AG** only. Removed from AE and AF.
- `2939` and `2949` → **AN** only. Removed from AJ, AK, AL and AM.
- `2951` → AG and `2952` → AN, as printed in Section 6.

Resulting amortissement/dépréciation sets (no overlaps):
AE `2812,2813,2814,2912,2913,2914` · AF `2818,2918` · AG `2951,2919`
AJ `2831,2832,2833,2931,2932,2933` · AK `2834,2835,2838,2934,2935,2938`
AL `284 sauf 2845`, `294 sauf 2945 et 2949` · AM `2845,2945`
AN `2952,2939,2949`

This makes AG and AN (Brut − Amort/Déprec = Net) reconcile to Note 5B and
Note 5D bis, and eliminates the double counting the printed table would cause.

## R-6 — Compte de résultat sign convention — CONFIRMED

Charges TA..TL and TN are positive magnitudes. Section 6 `+`/`-` prefixes denote
normal balance direction, not display sign. Therefore `XC = XA - XB`,
`XD = TM - TN`, `XE = XC + XD` evaluate without sign inversion.

Credit-balance contra-expense accounts (603 stock variations where closing stock
exceeds opening, 6419 / 669 tax and social rebates per Notes 27 and 29A) evaluate
negative inside TB, TE, TH, TJ and reduce XB. This falls out of computing
`movement_debit - movement_credit` per expense account; no special case is coded.

## R-7 — DI includes 599 as printed — REVIEW

Section 6 lists DI as `Soldes créditeurs: 42, 43, 44, 45, 47 (sauf 479),
499 (sauf 4998), 599`. Account 599 is a trésorerie dépréciation, which sits oddly
on a liability line. It is mapped as printed. If the Bilan fails to balance and
the difference equals the 599 balance, revisit this entry first.

## D-11 — Document numbering: RESOLVED

Allocation point: at POSTING, inside the posting transaction. A rolled-back
posting consumes no number, so abandoned drafts and failed postings cannot
create gaps.

Scope: entity + document type + numbering year. The numbering year is the
calendar year of the document date (issue_date / receipt_date / payment_date).
Fiscal-calendar alignment is a follow-up: it needs the entity fiscal-year API,
which has not been read.

Format: {PREFIX}-{YYYY}-{NNNNNN}, e.g. INV-2026-000001. Six digits, 999999.

Storage: a new `official_number` column, separate from the caller-supplied
`number`. Both are retained. `number` keeps its existing uniqueness constraint;
`official_number` gets its own per-entity unique constraint (NULLs permitted,
so existing rows are unaffected).

Default: OFF. An entity with no `document_numbering` row gets no official
number and behaviour is byte-identical to today.

Caller-supplied numbers remain accepted, which preserves import and migration
paths.

Concurrency: a single INSERT ... ON CONFLICT DO UPDATE ... RETURNING holds the
counter row lock until commit, so simultaneous postings serialise and receive
contiguous distinct numbers.

## D-08 — Tax: RESOLVED as configurable; rates remain a stakeholder decision

Source authority checked: accounting_spec.md §3/§5/§13; acc_prompt.txt §2.2/§3/§19;
SYCEBNL guide Applications 8 and 11; export_sycebnl.xlsx classes 4 and 6.

Established by the sources:
- VAT accounts exist: 443 (output), 444 (payable/credit), 445 (recoverable),
  446 (other turnover taxes).
- Monetary scale is NUMERIC(13,4) throughout the persistence layer.
- Jurisdiction-specific computation and tax filing are OUT of scope.
- Inventing a rate is prohibited.

Chosen behaviour: tax is an explicit per-entity configuration. No rate is seeded.
A tax code must carry a rate supplied by the entity; EXEMPT and ZERO_RATE are
expressible without inventing a rate. Nothing in this product claims tax
compliance for any jurisdiction (accounting_spec.md §13).

UNRESOLVED — approval requested, proposed defaults:

D-08a Rounding mode for tax amounts.
  Proposal: HALF_UP. Conventional for tax; not established by any source.
  Alternatives offered: HALF_EVEN, DOWN.

D-08b Rounding basis.
  Proposal: PER_LINE (round each line's tax, then sum). Must be chosen explicitly
  because PER_LINE and PER_DOCUMENT differ by cents on the same document, and
  that difference changes the posted ledger. No default is applied silently.

D-08c Applicable regime and rates per jurisdiction.
  BLOCKED. Entity fixtures use CM/XAF but no supplied document states a Cameroonian
  VAT rate, and an EBNL may be exempt. Requires a qualified stakeholder decision.
  Until supplied, entities configure EXEMPT or their own approved rate.

D-08d Whether tax is shown gross-inclusive or net-exclusive on documents.
  Proposal: NET_EXCLUSIVE (tax added to line net). Not established by the sources.

Status: domain primitives implemented and unit-tested. Posting integration is
BLOCKED pending D-08a/b/d and is a separate increment.

## D-08 — UPDATED with product-owner proposals

D-08a Rounding mode: PROPOSED ROUND_HALF_UP. Not verified against a tax authority.
  Remains explicit per-entity configuration; no mode is applied implicitly.
D-08b Rounding basis: PROPOSED PER_LINE (round each line, then sum). Tested.
  PER_DOCUMENT differs by cents on the same document and changes the posted
  ledger, so the basis stays explicit configuration.
D-08c Jurisdiction and rates: BLOCKED. No rate is seeded. No compliance claim.
D-08d Tax presentation on documents (gross-inclusive vs net-exclusive):
  STILL OPEN. The product owner's answer addressed the Bilan layout, not tax
  presentation. Invoice/bill tax display is not implemented pending this.

## D-17 — Bilan presentation: RESOLVED

Three columns for actif (Brut / Amortissements-Dépréciations / Net); passif NET
only, per ONEC p.297. Implemented and verified.
Standard (single period) is the DEFAULT; comparative (current + prior) is opt-in.
Prior period derives from the entity fiscal-year settings where available.
Comparative mode is NOT yet implemented — blocked on fiscal-year accessors.

## D-18 — 6324 English label: RESOLVED

Source workbook `Sheet1 en` truncates 6324 to "Fees for regulated professions (legal".
Product owner supplied: "Professional Fees (Legal and accounting fees)".
Recorded as stakeholder-supplied, not OHADA published text. French unchanged.
Applied via LABEL_OVERRIDES_EN with provenance in the code comment.

## D-19 — CAFG: CONFIRMED as Note 33, not a cash-flow method

ONEC p.342 Note 33 defines:
  CAFG = Résultat net
       + Dotations aux amortissements, dépréciations, provisions et autres
       - Reprises d'amortissements, dépréciations, provisions et autres
       + Valeurs comptables des cessions d'immobilisations
       - Produits des cessions d'immobilisations
The authoritative TFT (p.299) is the DIRECT method. No indirect TFT exists in the
sources and none will be invented. CAFG will be implemented as a Note 33 indicator.

## D-20 — Async exports: IN PROGRESS

Foundation delivered: export_jobs table (0019), job state machine, repository with
FOR UPDATE SKIP LOCKED claim, unit and concurrency tests.
Content stored in PostgreSQL TEXT; object storage is a later substitution.
Retention 24h default; expiry clears content so expired downloads cannot leak.
Runner and HTTP endpoints are the next increment.

## D-08d — Tax presentation: RESOLVED as configurable

Per-document setting with an organization-level default. Two modes:
  NET_EXCLUSIVE — net line amounts, tax shown separately, gross total.
  TAX_INCLUSIVE — tax-inclusive line amounts, tax portion and gross itemised
                  in the tax summary.

INVARIANT (product owner, explicit): the underlying net, tax and gross
calculations are IDENTICAL in both modes. Presentation affects display only and
must never change a posted amount or a ledger effect.

Implemented: shared_kernel/tax_presentation.py. DocumentTaxSummary computes
net_total/tax_total/gross_total without reading `presentation`; only display()
branches on it. Unit tests assert the totals are equal across modes.

NOT YET WIRED. Invoice/bill tax posting remains blocked on D-08a/D-08b
confirmation by a qualified stakeholder and D-08c jurisdiction/rates. No rate is
seeded and no compliance claim is made.