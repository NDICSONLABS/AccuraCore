from __future__ import annotations

from accura.modules.identity.public import Permission
from accura.ui.views import outstanding_visibility


def test_both_module_permissions_show_both_totals() -> None:
    perms = frozenset({Permission.SALES_MANAGE, Permission.PURCHASING_MANAGE})
    assert outstanding_visibility(perms) == (True, True)


def test_sales_only_hides_payables() -> None:
    assert outstanding_visibility(frozenset({Permission.SALES_MANAGE})) == (True, False)


def test_purchasing_only_hides_receivables() -> None:
    assert outstanding_visibility(frozenset({Permission.PURCHASING_MANAGE})) == (False, True)


def test_report_view_alone_does_not_unlock_subledger_totals() -> None:
    perms = frozenset({Permission.REPORTS_VIEW, Permission.ACCOUNTING_VIEW})
    assert outstanding_visibility(perms) == (False, False)


def test_no_permissions_hides_both() -> None:
    assert outstanding_visibility(frozenset()) == (False, False)
