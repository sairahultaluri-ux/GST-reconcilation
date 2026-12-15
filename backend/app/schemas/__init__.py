from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class OrmBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth & Users ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    legal_name: Optional[str] = Field(default=None, max_length=255)
    gstin: Optional[str] = Field(default=None, max_length=15)
    default_fy: str = Field(default="2025-26", max_length=16)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: "UserOut"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(pattern="^(admin|preparer|reviewer)$")
    client_ids: List[int] = Field(default_factory=list)


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = Field(default=None, pattern="^(admin|preparer|reviewer)$")
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class ClientAccessAssign(BaseModel):
    client_id: int
    can_edit: bool = True
    can_review: bool = False


class UserOut(OrmBase):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class UserWithAccessOut(UserOut):
    client_ids: List[int] = Field(default_factory=list)


# --- Clients & GSTINs ---
class ClientCreate(BaseModel):
    legal_name: str = Field(min_length=2, max_length=255)
    trade_name: Optional[str] = None
    pan: Optional[str] = Field(default=None, max_length=10)
    default_fy: str = "2025-26"
    notes: Optional[str] = None
    is_demo: bool = False


class ClientUpdate(BaseModel):
    legal_name: Optional[str] = None
    trade_name: Optional[str] = None
    pan: Optional[str] = None
    default_fy: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class ClientGstinCreate(BaseModel):
    gstin: str = Field(min_length=15, max_length=15)
    registration_type: str = "Regular"
    filing_frequency: str = "Monthly"
    is_primary: bool = False
    verify_checksum: bool = True


class ClientGstinOut(OrmBase):
    id: int
    client_id: int
    gstin: str
    state_code: str
    state_name: str
    registration_type: str
    filing_frequency: str
    is_primary: bool
    is_active: bool
    created_at: datetime


class ClientOut(OrmBase):
    id: int
    legal_name: str
    trade_name: Optional[str]
    pan: Optional[str]
    default_fy: str
    notes: Optional[str]
    is_demo: bool
    is_active: bool
    created_at: datetime
    gstins: List[ClientGstinOut] = Field(default_factory=list)


# --- Uploads ---
class UploadedFileOut(OrmBase):
    id: int
    client_id: int
    gstin_id: int
    return_type: str
    financial_year: str
    tax_period: str
    original_filename: str
    file_format: str
    file_size_bytes: int
    sha256_hash: str
    status: str
    is_duplicate_of_id: Optional[int]
    parent_zip_file_id: Optional[int]
    row_count: int
    validation_errors_json: List[Any]
    processing_logs_json: List[Any]
    created_at: datetime


# --- Reconciliation ---
class ToleranceOverride(BaseModel):
    taxable_abs_tolerance: Optional[Decimal] = None
    tax_abs_tolerance: Optional[Decimal] = None
    pct_tolerance: Optional[Decimal] = None
    date_tolerance_days: Optional[int] = None


class RunTriggerRequest(BaseModel):
    client_id: int
    gstin_id: int
    tax_period: str
    financial_year: Optional[str] = None
    run_type: str = Field(default="FULL", pattern="^(FULL|GSTR1_VS_3B|GSTR2B_VS_PR|ITC|GSTR9)$")
    tolerance_overrides: Optional[ToleranceOverride] = None
    itc_params: Optional[Dict[str, Any]] = None


class BatchRunTriggerRequest(BaseModel):
    client_id: int
    gstin_id: int
    tax_periods: List[str] = Field(min_length=1)
    financial_year: Optional[str] = None
    run_type: str = Field(default="FULL", pattern="^(FULL|GSTR1_VS_3B|GSTR2B_VS_PR|ITC|GSTR9)$")
    tolerance_overrides: Optional[ToleranceOverride] = None
    itc_params: Optional[Dict[str, Any]] = None


class ReconciliationRunOut(OrmBase):
    id: int
    client_id: int
    gstin_id: int
    financial_year: str
    tax_period: str
    run_number: int
    run_type: str
    rule_version_id: Optional[int]
    config_snapshot_json: Dict[str, Any]
    input_files_snapshot_json: Dict[str, Any]
    summary_metrics_json: Dict[str, Any]
    status: str
    triggered_by: Optional[int]
    signed_off_by: Optional[int]
    signed_off_at: Optional[datetime]
    created_at: datetime


class ManualMatchRequest(BaseModel):
    match_id_2b_only: int
    match_id_pr_only: int
    reviewer_note: Optional[str] = None


class ItcReviewUpdate(BaseModel):
    review_status: str = Field(pattern="^(PENDING_REVIEW|APPROVED|FLAGGED|REVERSED)$")
    classification: Optional[str] = None


class ExceptionUpdateRequest(BaseModel):
    status: str = Field(pattern="^(OPEN|IN_REVIEW|ACCEPTED|REJECTED|RESOLVED|REOPENED)$")
    comment: Optional[str] = None
    assigned_to_id: Optional[int] = None


class ExceptionHistoryOut(OrmBase):
    id: int
    exception_id: int
    actor_id: Optional[int]
    from_status: Optional[str]
    to_status: str
    comment: Optional[str]
    created_at: datetime


class ExceptionOut(OrmBase):
    id: int
    run_id: int
    client_id: int
    gstin_id: int
    tax_period: str
    module: str
    category: str
    risk_level: str
    title: str
    reason: str
    amount_diff: Decimal
    tax_diff: Decimal
    source_refs_json: Dict[str, Any]
    status: str
    assigned_to_id: Optional[int]
    reviewer_comments: Optional[str]
    created_at: datetime
    updated_at: datetime
    history: List[ExceptionHistoryOut] = Field(default_factory=list)


# --- Rules & Mapping ---
class RuleVersionCreate(BaseModel):
    version_code: str
    name: str
    effective_from: date
    effective_to: Optional[date] = None
    source_reference: str
    description: Optional[str] = None
    config_json: Dict[str, Any]


class RuleVersionOut(OrmBase):
    id: int
    version_code: str
    name: str
    effective_from: date
    effective_to: Optional[date]
    source_reference: str
    description: Optional[str]
    config_json: Dict[str, Any]
    is_active: bool
    created_at: datetime


class MappingProfileCreate(BaseModel):
    client_id: Optional[int] = None
    return_type: str = "PURCHASE_REGISTER"
    name: str
    column_map_json: Dict[str, List[str]]
    is_default: bool = False


class MappingProfileOut(OrmBase):
    id: int
    client_id: Optional[int]
    return_type: str
    name: str
    column_map_json: Dict[str, List[str]]
    is_default: bool
    created_at: datetime
