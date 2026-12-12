from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    financial_year: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # MMYYYY or ANNUAL
    run_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    run_type: Mapped[str] = mapped_column(String(32), nullable=False, default="FULL")
    rule_version_id: Mapped[Optional[int]] = mapped_column(ForeignKey("gst_rule_versions.id", ondelete="SET NULL"), nullable=True)

    config_snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    input_files_snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    summary_metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="COMPLETED")  # COMPLETED | FAILED | SIGNED_OFF

    triggered_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    signed_off_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    signed_off_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class Gstr1Vs3bResult(Base):
    __tablename__ = "gstr1_vs_3b_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False)

    comparison_key: Mapped[str] = mapped_column(String(64), nullable=False)
    category_label: Mapped[str] = mapped_column(String(255), nullable=False)
    gstr1_tables: Mapped[str] = mapped_column(String(128), nullable=False)
    gstr3b_table: Mapped[str] = mapped_column(String(64), nullable=False)

    gstr1_taxable: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    gstr1_igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    gstr1_cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    gstr1_sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    gstr1_cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    gstr3b_taxable: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    gstr3b_igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    gstr3b_cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    gstr3b_sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    gstr3b_cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    diff_taxable: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    diff_igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    diff_cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    diff_sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    diff_cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    pct_diff_taxable: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    pct_diff_total_tax: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    amendment_impact_taxable: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # MATCHED | TOLERANCE_MATCH | MISMATCHED | INFO_ONLY
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    source_refs_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class Gstr2bVsPrMatch(Base):
    __tablename__ = "gstr2b_vs_pr_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False)

    gstr2b_record_id: Mapped[Optional[int]] = mapped_column(ForeignKey("normalized_gstr2b_records.id", ondelete="SET NULL"), nullable=True)
    pr_record_id: Mapped[Optional[int]] = mapped_column(ForeignKey("normalized_purchase_records.id", ondelete="SET NULL"), nullable=True)

    match_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    match_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    match_rule: Mapped[str] = mapped_column(String(128), nullable=False)

    supplier_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True, index=True)
    supplier_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    doc_type: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    invoice_number_2b: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    invoice_number_pr: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    invoice_date_2b: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    invoice_date_pr: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    taxable_2b: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    taxable_pr: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst_2b: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst_pr: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst_2b: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst_pr: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst_2b: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst_pr: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess_2b: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess_pr: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    diff_taxable: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    diff_igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    diff_cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    diff_sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    diff_cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    source_refs_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    reviewer_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class ItcReconciliationItem(Base):
    __tablename__ = "itc_reconciliation_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False)

    particulars: Mapped[str] = mapped_column(String(255), nullable=False)
    classification: Mapped[str] = mapped_column(String(32), nullable=False)  # ELIGIBLE|INELIGIBLE|BLOCKED|REVERSED|RECLAIMED|PENDING_REVIEW|RULE_37|RULE_42|RULE_43
    itc_2b_igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_2b_cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_2b_sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_2b_cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    itc_books_igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_books_cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_books_sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_books_cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    itc_3b_igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_3b_cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_3b_sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_3b_cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    variance_igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    variance_cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    variance_sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    variance_cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    rule_reference: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    calculation_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    human_review_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_REVIEW")
    source_refs_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class Gstr9Working(Base):
    __tablename__ = "gstr9_workings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    financial_year: Mapped[str] = mapped_column(String(16), nullable=False)

    gstr9_table: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    section_group: Mapped[str] = mapped_column(String(32), nullable=False)
    taxable_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    books_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    variance: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    formula_explanation: Mapped[str] = mapped_column(Text, nullable=False)
    source_breakdown_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class ExceptionItem(Base):
    __tablename__ = "exceptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(16), nullable=False, index=True)

    module: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # GSTR1_3B | GSTR2B_PR | ITC | GSTR9
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # MATCHED | MISMATCHED | MISSING | DUPLICATE | MANUAL_REVIEW | NOT_APPLICABLE
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # HIGH | MEDIUM | LOW
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)

    amount_diff: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    tax_diff: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    source_refs_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN", index=True)  # OPEN|IN_REVIEW|ACCEPTED|REJECTED|RESOLVED|REOPENED
    assigned_to_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    reviewer_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    history = relationship("ExceptionHistory", back_populates="exception", cascade="all, delete-orphan")


class ExceptionHistory(Base):
    __tablename__ = "exception_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exception_id: Mapped[int] = mapped_column(ForeignKey("exceptions.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    from_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    exception = relationship("ExceptionItem", back_populates="history")
