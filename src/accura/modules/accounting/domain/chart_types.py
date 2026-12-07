from __future__ import annotations

from accura.modules.accounting.domain.accounts import AccountType
from accura.modules.accounting.domain.chart import AccountNature
from accura.modules.accounting.domain.errors import ChartError

# Longest prefix wins. Justification is recorded per group so the classification
# is auditable rather than inferred from account names.
_RULES: tuple[tuple[str, AccountType], ...] = (
    # Class 1: endowment/funds are equity; borrowings and provisions are liabilities.
    ("18", AccountType.LIABILITY),
    ("19", AccountType.LIABILITY),
    ("1", AccountType.EQUITY),
    # Classes 2 and 3: assets, including contra-asset amortisation/impairment.
    ("2", AccountType.ASSET),
    ("3", AccountType.ASSET),
    # Class 4: suppliers liability, supplier debit balances asset.
    ("409", AccountType.ASSET),
    ("40", AccountType.LIABILITY),
    ("419", AccountType.LIABILITY),
    ("41", AccountType.ASSET),
    # Staff advances are receivables; staff payables are liabilities.
    ("421", AccountType.ASSET),
    ("42", AccountType.LIABILITY),
    ("43", AccountType.LIABILITY),
    # Recoverable VAT and grants receivable are assets.
    ("445", AccountType.ASSET),
    ("4491", AccountType.ASSET),
    ("44", AccountType.LIABILITY),
    # Contributors (apporteurs) are receivables during subscription.
    ("4511", AccountType.ASSET),
    ("4512", AccountType.ASSET),
    ("4521", AccountType.ASSET),
    ("4522", AccountType.ASSET),
    ("4531", AccountType.ASSET),
    ("4532", AccountType.ASSET),
    ("4541", AccountType.ASSET),
    ("4542", AccountType.ASSET),
    ("4551", AccountType.ASSET),
    ("4552", AccountType.ASSET),
    ("45", AccountType.LIABILITY),
    ("469", AccountType.ASSET),
    ("46", AccountType.LIABILITY),
    # Sundry debtors/creditors split by sub-account.
    ("4711", AccountType.ASSET),
    ("4717", AccountType.ASSET),
    ("4719", AccountType.ASSET),
    ("471", AccountType.LIABILITY),
    ("4721", AccountType.ASSET),
    ("472", AccountType.LIABILITY),
    ("4739", AccountType.LIABILITY),
    ("473", AccountType.ASSET),
    ("4746", AccountType.ASSET),
    ("474", AccountType.LIABILITY),
    ("475", AccountType.ASSET),
    ("476", AccountType.ASSET),
    ("478", AccountType.ASSET),
    ("47", AccountType.LIABILITY),
    # HAO: 485/4865 are receivables (Bilan BA); 481/484/4861/488 are payables
    # (Bilan DF). 488 is a liability despite its parent label "Autres créances":
    # Section 6 places it in DF, and its child 4881 is "Créditeurs, dons en nature
    # HAO non consommés".
    ("485", AccountType.ASSET),
    ("4865", AccountType.ASSET),
    ("48", AccountType.LIABILITY),
    ("499", AccountType.LIABILITY),
    ("49", AccountType.ASSET),
    ("4", AccountType.LIABILITY),
    # Class 5: treasury assets; overdraft facilities and financial risk provisions
    # are liabilities (Section 6 places 56 in DX and 599 in DI).
    ("56", AccountType.LIABILITY),
    ("599", AccountType.LIABILITY),
    ("5", AccountType.ASSET),
    ("6", AccountType.EXPENSE),
    ("7", AccountType.INCOME),
    # Class 8: carrying amounts and HAO charges are expenses; proceeds and HAO
    # income are income.
    ("81", AccountType.EXPENSE),
    ("83", AccountType.EXPENSE),
    ("85", AccountType.EXPENSE),
    ("87", AccountType.EXPENSE),
    ("8", AccountType.INCOME),
    ("9", AccountType.MEMORANDUM),
)

_ORDERED = tuple(sorted(_RULES, key=lambda item: len(item[0]), reverse=True))


def resolve_account_type(code: str, nature: AccountNature) -> AccountType:
    if nature is AccountNature.OFF_BALANCE_AND_ANALYTICAL:
        return AccountType.MEMORANDUM
    for prefix, account_type in _ORDERED:
        if code.startswith(prefix):
            return account_type
    raise ChartError(f"No account type rule matches code '{code}'.")
