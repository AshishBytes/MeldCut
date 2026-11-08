from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class PricingEntry:
    provider: str
    model: str
    model_version: str | None
    resolution: str
    generation_mode: str | None
    pricing_model: str
    credits_per_second: float | None = None
    fixed_credits_per_generation: float | None = None
    output_count: int = 1
    verification_status: str = "unverified"
    source_url: str | None = None
    verification_date: str | None = None

@dataclass(frozen=True)
class AccountBalance:
    account_alias: str
    credit_category: str
    current_balance: float
    balance_date: str
    expiry_date: str | None = None
    notes: str = ""

@dataclass(frozen=True)
class ChargeRecord:
    charge_id: str
    shot_id: str
    attempt_id: str | None
    actual_credits: float
    charge_confirmation_source: str
    generation_date: str
    account_alias: str | None = None
    notes: str = ""
