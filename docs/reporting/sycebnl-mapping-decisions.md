# SYCEBNL statement mapping — resolved decisions and review notes

Source: "ACCOUNTING SYSTEM FOR NON-PROFIT ENTITIES (SYCEBUNOL) – ONEC PROJECT",
Section 6 "Tableau de correspondance" (pp. 344–345), presentation layouts pp. 297–299.
Resolved by product owner 2026-11-28. D-03 is CLOSED for Bilan and Compte de résultat.

## R-1 — XA includes RH  (DEVIATION FROM PRINTED LABEL — REVIEW)

The printed correspondence table and the p.298 layout both label
`XA = REVENUS DES ACTIVITES ORDINAIRES (Somme RA à RG)`, yet RH
(Reprises de provisions, dépréciations, subventions et autres reprises, `+79`)
is listed above XA.

DECISION: XA = RA + RB + RC + RD + RE + RF + RG + **RH**.

REVIEW NOTE: this contradicts the printed "RA à RG" label. It increases ordinary
revenue by the whole of account 79 and therefore changes XC and XE. The line
composition is stored explicitly, not inferred from the label, so it can be
flipped to RA..RG without touching calculation code. Flag for accounting-stakeholder
re-confirmation before any statutory filing.

## R-2 — DW takes CREDIT balances  (DEVIATION FROM PRINTED TEXT — REVIEW)

Printed p.344: `DW Banques, établissements financiers et crédits de trésorerie
— 56, Solde débiteurs: 52, 53`.
Note 22 (p.330) states the line appears "si le compte principal attaché est créditeur".
Asset-side BW already takes `Soldes débiteurs: 52, 53, 55, 57`.

DECISION: DW = account 56 plus **credit** balances of 52 and 53.

REVIEW NOTE: taking debit balances as literally printed would place the same
balance on both sides of the Bilan. Credit balances are used because Note 22 says
"créditeur" and because BW already claims the debit side. If this is wrong the
Bilan will not balance.

REQUIRED CONTROL: every Bilan generation must compute and expose
`total_actif (BZ)`, `total_passif (DZ)` and `balanced = (BZ == DZ)`.
An unbalanced Bilan must be presented as DRAFT/UNBALANCED, never as a final
statement. This is the mechanism that surfaces an incorrect DW interpretation.

## R-3 — AA / AD / AH / AO are headings, not account-bearing lines

AA (immobilisations non reçues destinées à la vente provenant de dons et legs et
usufruit temporaire) carries NO account numbers. AB (`201`; amort/dépr `280`, `2901`)
and AC (`202, 203, 204, 205`; `2902`) are the account-bearing items grouped under it.

Same structure for the other headings:
- AD IMMOBILISATIONS INCORPORELLES → AE, AF, AG
- AH IMMOBILISATIONS CORPORELLES → AI, AJ, AK, AL, AM, AN
- AO IMMOBILISATIONS FINANCIERES → AX, AY
- AZ = TOTAL ACTIF IMMOBILISE

Headings render as group rows with subtotals; they must never be assigned accounts,
otherwise AB/AC amounts would be double counted. Verified: AB/AC code ranges
(201, 202–205) do not overlap AE..AY ranges (21x, 22x, 23x, 24x, 25x, 26x, 27x).

## R-4 — TFT derived from cash-account movements (direct method)

DECISION: derive the Tableau des flux de trésorerie from movements on treasury
accounts, classified by the counterpart account of each posted journal that touches
a treasury account. Layout follows p.299 (direct method: encaissements/décaissements).

STILL REQUIRED before TFT can be produced: the counterpart-account → TFT-line
classification (FA..FQ). No such correspondence table exists in the supplied
documents — the guide's Applications 21–22 are emplois-ressources and exécution
budgétaire for development projects, not the association cash-flow statement.
Per spec §14 the classification must be explicit, auditable configuration with
unmapped-movement warnings; it will not be invented.

INDEPENDENT CONTROL (available regardless of classification):
`ZG (trésorerie nette au 31/12) == ZA + ZF`, and
`ZG == trésorerie actif N − trésorerie passif N`.
Unclassified movements must be surfaced and must be zero before the TFT is final.

## Signed lines

`73 (+/-)`, `87 (+/-)`, `6031`, `6032`–`6035` are taken as NET balances, not forced
debit or credit. Charges present as negatives per the `-601` convention on p.345.

## R-5 — RESOLVED (supersedes the earlier advances-impairment routing)

The earlier R-5 entry routed 2919/2939/2949 to AG/AN on the premise that the xx9
series impairs advances. The official chart (export_sycebnl.xlsx, classe 2)
disproves that premise:

  2919  Dépréciations des immobilisations incorporelles EN COURS
  2939  Dépréciations des bâtiments et installations EN COURS
  2949  Dépréciations de matériel EN COURS
  2951  Dépréciations des avances et acomptes / immo. incorporelles
  2952  Dépréciations des avances et acomptes / immo. corporelles

2951/2952 are the advances impairments and remain on AG/AN as Section 6 prints.
2919/2939/2949 impair in-progress assets and route by the category digit of the
gross en-cours account, carried in the entity's six-digit code.

DEFINITION VERSION: SYCEBUNOL-2026-11-r2 (the mapping changed, so the version
changed; install is version-keyed and will not overwrite r1).

CONFIGURABLE, per entity, `impairment_apportionment`:

  CODE_CATEGORY (default) — 29193x -> AE, 29198x -> AF;
    29391/2/3/6x -> AJ, 29394/5/8x -> AK;
    29491/2/3/4/6/7/8x -> AL, 29495x -> AM.
    An uncoded balance is reported in unmapped_codes and the BZ == DZ control
    fails. Surfaced, never guessed.

  PRO_RATA_GROSS — coded balances route identically; any uncoded remainder on
    the parent prefix is split across the receiving lines by their gross
    en-cours closing balances. Shares sum exactly to the remainder; the rounding
    residue goes to the largest weight.

VERIFIED: 12 integration tests across all three prefixes and both modes, plus
unit tests on the split invariant. Pro-rata on the same ledger reproduces the
coded result exactly (60/40, 70/30, 80/20).

REVIEW NOTE: the guide's Application 8 note 1 uses the six-digit suffix as a
bailleur/sous-projet identifier (245125, 625225). CODE_CATEGORY additionally
requires the fifth digit to carry the impaired category. Entities using donor
suffixes without a category digit should select PRO_RATA_GROSS.