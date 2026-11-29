from __future__ import annotations

from enum import StrEnum


class Permission(StrEnum):
    ORG_MANAGE = "org.manage"
    ENTITY_MANAGE = "entity.manage"
    MEMBERS_MANAGE = "members.manage"
    USERS_MANAGE = "users.manage"
    ROLES_MANAGE = "roles.manage"
    ACCOUNTING_VIEW = "accounting.view"
    ACCOUNTING_CREATE = "accounting.create"
    ACCOUNTING_POST = "accounting.post"
    ACCOUNTING_APPROVE = "accounting.approve"
    ACCOUNTING_REVERSE = "accounting.reverse"
    PERIOD_CLOSE = "period.close"
    PERIOD_REOPEN = "period.reopen"
    SALES_MANAGE = "sales.manage"
    PURCHASING_MANAGE = "purchasing.manage"
    REPORTS_VIEW = "reports.view"
    REPORTS_EXPORT = "reports.export"
    AUDIT_VIEW = "audit.view"
    SALES_APPROVE = "sales.approve"
    SALES_POST = "sales.post"
    PURCHASING_APPROVE = "purchasing.approve"
    PURCHASING_POST = "purchasing.post"
    SALES_REVERSE = "sales.reverse"
    PURCHASING_REVERSE = "purchasing.reverse"


DEFAULT_ROLES: dict[str, frozenset[Permission]] = {
    "admin": frozenset(Permission),
    "accountant": frozenset(
        {
            Permission.ACCOUNTING_VIEW,
            Permission.ACCOUNTING_CREATE,
            Permission.ACCOUNTING_POST,
            Permission.SALES_MANAGE,
            Permission.PURCHASING_MANAGE,
            Permission.REPORTS_VIEW,
            Permission.REPORTS_EXPORT,
            Permission.AUDIT_VIEW,
        }
    ),
    "approver": frozenset(
        {
            Permission.ACCOUNTING_VIEW,
            Permission.ACCOUNTING_APPROVE,
            Permission.REPORTS_VIEW,
            Permission.AUDIT_VIEW,
        }
    ),
    "viewer": frozenset(
        {Permission.ACCOUNTING_VIEW, Permission.REPORTS_VIEW, Permission.AUDIT_VIEW}
    ),
}
