from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class RunReconRequest(BaseModel):
    client_id: int
    gstin_id: int
    financial_year: str
    tax_period: str  # MMYYYY or ANNUAL for GSTR9
    rule_set_version: Optional[str] = None
    amount_tolerance: Optional[Decimal] = None
    percentage_tolerance: Optional[Decimal] = None
    date_tolerance_days: Optional[int] = None


class ReconRunOut(BaseModel):
    id: int
    client_id: int
    gstin_id: int
    recon_type: str
    financial_year: str
    tax_period: str
    run_number: int
    status: str
    rule_set_version: str
    source_file_manifest: Dict[str, Any]
    config_snapshot: Dict[str, Any]
    summary_metrics: Dict[str, Any]
    executed_by_id: Optional[int]
    created_at: datetime

    model_config = {"from_attributes": True}


class Recon1vs3BResultOut(BaseModel):
    id: int
    run_id: int
    line_code: str
    supply_category: str
    gstr1_table: str
    gstr3b_table: str
    period_scope: str
    is_amendment: bool
    gstr1_taxable: Decimal
    gstr1_igst: Decimal
    gstr1_cgst: Decimal
    gstr1_sgst: Decimal
    gstr1_cess: Decimal
    gstr3b_taxable: Decimal
    gstr3b_igst: Decimal
    gstr3b_cgst: Decimal
    gstr3b_sgst: Decimal
    gstr3b_cess: Decimal
    diff_taxable: Decimal
    diff_igst: Decimal
    diff_cgst: Decimal
    diff_sgst: Decimal
    diff_cess: Decimal
    diff_total_tax: Decimal
    diff_percentage: Decimal
    status: str
    explanation: str
    source_trace: Dict[str, Any]

    model_config = {"from_attributes": True}


class Recon2BvsPRMatchOut(BaseModel):
    id: int
    run_id: int
    gstr2b_record_id: Optional[int]
    pr_record_id: Optional[int]
    match_category: str
    confidence_score: Decimal
    supplier_gstin: Optional[str]
    supplier_name: Optional[str]
    doc_type: str
    invoice_number_2b: Optional[str]
    invoice_number_pr: Optional[str]
    invoice_date_2b: Optional[str]
    invoice_date_pr: Optional[str]
    taxable_2b: Decimal
    taxable_pr: Decimal
    igst_2b: Decimal
    igst_pr: Decimal
    cgst_2b: Decimal
    cgst_pr: Decimal
    sgst_2b: Decimal
    sgst_pr: Decimal
    cess_2b: Decimal
    cess_pr: Decimal
    diff_taxable: Decimal
    diff_igst: Decimal
    diff_cgst: Decimal
    diff_sgst: Decimal
    diff_cess: Decimal
    diff_total_tax: Decimal
    mismatch_reasons: Optional[str]
    is_manual: bool
    manual_reason: Optional[str]
    source_trace: Dict[str, Any]

    model_config = {"from_attributes": True}


class ManualMatchRequest(BaseModel):
    run_id: int
    gstr2b_record_id: int
    pr_record_id: int
    reason: str = Field(min_length=3, max_length=500)


class ITCWorkingOut(BaseModel):
    id: int
    run_id: int
    supplier_gstin: Optional[str]
    supplier_name: Optional[str]
    invoice_number: Optional[str]
    invoice_date: Optional[str]
    itc_2b_amount: Decimal
    itc_books_amount: Decimal
    itc_3b_claimed_amount: Decimal
    itc_reversed_amount: Decimal
    itc_reclaimed_amount: Decimal
    classification: str
    rule_reference: Optional[str]
    payment_status: str
    days_since_invoice: int
    rule_37_flagged: bool
    review_status: str
    reviewer_notes: Optional[str]
    source_trace: Dict[str, Any]

    model_config = {"from_attributes": True}


class ITCClassifyRequest(BaseModel):
    classification: str = Field(pattern="^(ELIGIBLE|INELIGIBLE|BLOCKED|REVERSED|RECLAIMED|PENDING_REVIEW)$")
    rule_reference: Optional[str] = None
    review_status: str = Field(default="REVIEWED", pattern="^(PENDING_HUMAN_REVIEW|REVIEWED|APPROVED)$")
    reviewer_notes: Optional[str] = None
    itc_reversed_amount: Optional[Decimal] = None
    itc_reclaimed_amount: Optional[Decimal] = None


class ITCRuleComputeRequest(BaseModel):
    client_id: int
    gstin_id: int
    financial_year: str
    tax_period: str
    run_id: Optional[int] = None
    rule_code: str = Field(pattern="^(RULE_37|RULE_42|RULE_43)$")
    inputs: Dict[str, Any]
    notes: Optional[str] = None


class ITCRuleComputationOut(BaseModel):
    id: int
    run_id: int
    tax_period: str
    rule_code: str
    inputs_payload: Dict[str, Any]
    computed_reversal_amount: Decimal
    computed_reclaim_amount: Decimal
    formula_breakdown: Dict[str, Any]
    review_status: str
    notes: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class GSTR9WorkingOut(BaseModel):
    id: int
    run_id: int
    table_code: str
    section_name: str
    description: str
    gstr1_value: Decimal
    gstr3b_value: Decimal
    gstr2b_value: Decimal
    books_value: Decimal
    computed_annual_value: Decimal
    variance_amount: Decimal
    calculation_formula: str
    source_breakdown: Dict[str, Any]
    review_status: str
    notes: Optional[str]

    model_config = {"from_attributes": True}


class ExceptionActionRequest(BaseModel):
    action: str = Field(pattern="^(COMMENT|ASSIGN|IN_REVIEW|ACCEPT|REJECT|RESOLVE|REOPEN)$")
    comment: Optional[str] = None
    assigned_to_id: Optional[int] = None


class ExceptionHistoryOut(BaseModel):
    id: int
    action: str
    from_status: Optional[str]
    to_status: str
    comment: Optional[str]
    actor_id: Optional[int]
    created_at: datetime

    model_config = {"from_attributes": True}


class ExceptionOut(BaseModel):
    id: int
    client_id: int
    gstin_id: int
    run_id: int
    recon_type: str
    financial_year: str
    tax_period: str
    category: str
    risk_level: str
    status: str
    title: str
    reason: str
    taxable_diff: Decimal
    tax_diff: Decimal
    source_references: Dict[str, Any]
    assigned_to_id: Optional[int]
    reviewer_comments: Optional[str]
    resolved_by_id: Optional[int]
    resolved_at: Optional[datetime]
    created_at: datetime
    history: List[ExceptionHistoryOut] = []

    model_config = {"from_attributes": True}
