from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Organization:
    id: str
    name: str
    created_at: datetime


@dataclass(frozen=True)
class LegalEntity:
    id: str
    org_id: str
    name: str
    jurisdiction: str
    reporting_framework: str
    currency_code: str
    timezone: str
    fiscal_year_start_month: int
    fiscal_year_start_day: int
    created_at: datetime
    sales_invoice_approval_required: bool = True
