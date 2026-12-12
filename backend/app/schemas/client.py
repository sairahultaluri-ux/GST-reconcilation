from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field


class ClientGSTINCreate(BaseModel):
    gstin: str = Field(min_length=15, max_length=15)
    registration_type: str = "REGULAR"
    branch_name: Optional[str] = None
    effective_from: Optional[date] = None
    filing_frequency: str = "MONTHLY"


class ClientGSTINUpdate(BaseModel):
    registration_type: Optional[str] = None
    branch_name: Optional[str] = None
    effective_from: Optional[date] = None
    filing_frequency: Optional[str] = None
    is_active: Optional[bool] = None


class ClientGSTINOut(BaseModel):
    id: int
    client_id: int
    gstin: str
    state_code: str
    state_name: str
    registration_type: str
    branch_name: Optional[str]
    effective_from: Optional[date]
    filing_frequency: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ClientCreate(BaseModel):
    client_code: str = Field(min_length=2, max_length=40)
    legal_name: str = Field(min_length=2, max_length=255)
    trade_name: Optional[str] = None
    pan: str = Field(min_length=10, max_length=10)
    primary_state_code: str = Field(min_length=2, max_length=2)
    default_registration_type: str = "REGULAR"
    default_financial_year: str = "2025-26"
    notes: Optional[str] = None
    initial_gstin: Optional[ClientGSTINCreate] = None


class ClientUpdate(BaseModel):
    legal_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    trade_name: Optional[str] = None
    default_registration_type: Optional[str] = None
    default_financial_year: Optional[str] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


class ClientOut(BaseModel):
    id: int
    client_code: str
    legal_name: str
    trade_name: Optional[str]
    pan: str
    primary_state_code: str
    primary_state_name: str
    default_registration_type: str
    default_financial_year: str
    is_demo: bool
    is_active: bool
    notes: Optional[str]
    created_at: datetime
    gstins: list[ClientGSTINOut] = []

    model_config = {"from_attributes": True}


class ClientSettingUpdate(BaseModel):
    amount_tolerance: Optional[Decimal] = None
    percentage_tolerance: Optional[Decimal] = None
    date_tolerance_days: Optional[int] = Field(default=None, ge=0, le=60)
    rounding_precision: Optional[int] = Field(default=None, ge=0, le=4)
    rule_37_days: Optional[int] = Field(default=None, ge=1, le=365)
    rule_43_useful_life_months: Optional[int] = Field(default=None, ge=1, le=120)
    active_rule_set_version: Optional[str] = None


class ClientSettingOut(BaseModel):
    client_id: int
    amount_tolerance: Decimal
    percentage_tolerance: Decimal
    date_tolerance_days: int
    rounding_precision: int
    rule_37_days: int
    rule_43_useful_life_months: int
    active_rule_set_version: str

    model_config = {"from_attributes": True}
