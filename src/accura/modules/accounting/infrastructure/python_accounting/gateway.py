from __future__ import annotations

from datetime import datetime, time

from python_accounting.models import Account as PAAccount
from python_accounting.models import Currency, LineItem
from python_accounting.transactions import JournalEntry
from sqlalchemy.orm import Session

from accura.modules.accounting.domain.accounts import Account, AccountType
from accura.modules.accounting.domain.journals import Journal
from accura.modules.accounting.infrastructure.python_accounting.errors_map import (
    map_engine_error,
)
from accura.modules.accounting.infrastructure.python_accounting.session import (
    engine_work,
)

# Provisional mapping to the engine's report-oriented taxonomy; engine account_type
# only affects engine-side reports. Our classification lives in AccountModel.type.
_TYPE_MAP = {
    AccountType.ASSET: "NON_CURRENT_ASSET",
    AccountType.LIABILITY: "NON_CURRENT_LIABILITY",
    AccountType.EQUITY: "EQUITY",
    AccountType.INCOME: "OPERATING_REVENUE",
    AccountType.EXPENSE: "OPERATING_EXPENSE",
}

# The engine rejects a transaction whose timestamp equals the reporting period
# interval start (midnight on the first day of the fiscal year). Application
# reports query JournalModel.date, a DATE column, and never read this intraday
# timestamp. Noon keeps the journal's date unchanged while avoiding the exact
# period-start collision. Engine period resolution uses only month/year, so the
# time component cannot change which engine period receives the transaction.
POSTING_TIME = time(12, 0)


def _engine_account_type(account_type: AccountType) -> object:
    member = getattr(PAAccount.AccountType, _TYPE_MAP[account_type], None)
    return member if member is not None else PAAccount.AccountType.CONTROL


class PythonAccountingGateway:
    def ensure_engine_account(self, session: Session, account: Account, currency_code: str) -> int:
        if account.engine_account_id is not None:
            return account.engine_account_id
        try:
            with engine_work(session, account.entity_id) as acc:
                currency = acc.query(Currency).filter_by(code=currency_code).first()
                if currency is None:
                    currency = Currency(
                        name=currency_code,
                        code=currency_code,
                        entity_id=acc.entity.id,
                    )
                    acc.add(currency)
                    acc.flush()
                engine_account = PAAccount(
                    name=f"{account.code} {account.name}",
                    account_type=_engine_account_type(account.type),
                    currency_id=currency.id,
                    entity_id=acc.entity.id,
                )
                acc.add(engine_account)
                acc.flush()
                return int(engine_account.id)
        except Exception as exc:
            raise map_engine_error(exc) from exc

    def post_journal(
        self,
        session: Session,
        journal: Journal,
        currency_code: str,
        engine_account_ids: dict[str, int],
    ) -> str:
        """Post a balanced journal as a compound engine JournalEntry.

        Line 0 is the main-account posting; lines 1..n are LineItems keeping their
        own side (compound mode does not auto-flip).

        Ordering constraint: python-accounting validates every new/dirty model on
        each flush. All LineItems must therefore be persisted BEFORE any is attached
        to entry.line_items, and no flush may occur while the collection is partially
        populated -- otherwise the entry is validated mid-build and rejected as
        unbalanced.
        """
        try:
            with engine_work(session, journal.entity_id) as acc:
                main_line = journal.lines[0]
                main_amount = main_line.debit if main_line.debit > 0 else main_line.credit
                when = datetime.combine(journal.date, POSTING_TIME)
                entry = JournalEntry(
                    narration=journal.narration,
                    transaction_date=when,
                    account_id=engine_account_ids[main_line.account_id],
                    entity_id=acc.entity.id,
                    compound=True,
                    credited=main_line.credit > 0,
                    main_account_amount=main_amount,
                )
                acc.add(entry)
                acc.flush()

                items: list[LineItem] = []
                for line in journal.lines[1:]:
                    amount = line.debit if line.debit > 0 else line.credit
                    item = LineItem(
                        narration=journal.narration,
                        account_id=engine_account_ids[line.account_id],
                        amount=amount,
                        quantity=1,
                        credited=line.credit > 0,
                        entity_id=acc.entity.id,
                    )
                    acc.add(item)
                    items.append(item)
                if items:
                    acc.flush()

                for item in items:
                    entry.line_items.add(item)

                entry.post(acc)
                return str(entry.transaction_no)
        except Exception as exc:
            raise map_engine_error(exc) from exc
