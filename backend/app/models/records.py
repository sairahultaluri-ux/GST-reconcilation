from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class GSTR1Record(Base):
    __tablename__ = "gstr1_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    upload_batch_id: Mapped[int] = mapped_column(ForeignKey("upload_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_file_id: Mapped[int] = mapped_column(ForeignKey("raw_source_files.id", ondelete="CASCADE"), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(9), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)

    return_table: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # 4A, 4B, 5A, 6A, 6B, 7, 8, 9A, 9B, 9C, 11A
    supply_type: Mapped[str] = mapped_column(String(40), nullable=False)  # B2B, B2CL, B2CS, EXP, SEZ, NIL_EXEMPT, CDNR, CDNUR, AMEND
    doc_type: Mapped[str] = mapped_column(String(20), nullable=False, default="INV")  # INV, CN, DN, AMEND_INV, AMEND_CN
    counterparty_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True)
    invoice_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    normalized_invoice_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    original_invoice_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    original_invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    original_tax_period: Mapped[Optional[str]] = mapped_column(String(6), nullable=True)
    is_amendment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_reverse_charge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pos_state_code: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)

    taxable_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    nil_exempt_non_gst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    total_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    source_sheet: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_record_ref: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class GSTR3BSummary(Base):
    __tablename__ = "gstr3b_summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    upload_batch_id: Mapped[int] = mapped_column(ForeignKey("upload_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_file_id: Mapped[int] = mapped_column(ForeignKey("raw_source_files.id", ondelete="CASCADE"), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(9), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)

    return_table: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # 3.1(a), 3.1(b), 3.1(c), 3.1(d), 3.1(e), 4(A)(1..5), 4(B)(1..2), 4(C), 4(D), 6.1
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    taxable_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cash_paid: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    itc_utilized: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    source_sheet: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_record_ref: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    extra_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class GSTR2BRecord(Base):
    __tablename__ = "gstr2b_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    upload_batch_id: Mapped[int] = mapped_column(ForeignKey("upload_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_file_id: Mapped[int] = mapped_column(ForeignKey("raw_source_files.id", ondelete="CASCADE"), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(9), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)

    return_table: Mapped[str] = mapped_column(String(40), nullable=False, default="B2B")  # B2B, B2BA, CDNR, CDNRA, ISD, IMPG, IMPGSEZ
    doc_type: Mapped[str] = mapped_column(String(20), nullable=False, default="INV")  # INV, CN, DN, BOE, ISD
    supplier_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True, index=True)
    supplier_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_invoice_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    original_invoice_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    original_invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_amendment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_reverse_charge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_import: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    boe_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    itc_availability_portal: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # Y, N (portal indicator only)
    portal_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    taxable_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    total_tax: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    invoice_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    is_duplicate_in_source: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_sheet: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_record_ref: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class PurchaseRegisterRecord(Base):
    __tablename__ = "purchase_register_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    upload_batch_id: Mapped[int] = mapped_column(ForeignKey("upload_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    raw_file_id: Mapped[int] = mapped_column(ForeignKey("raw_source_files.id", ondelete="CASCADE"), nullable=False)
    financial_year: Mapped[str] = mapped_column(String(9), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)

    voucher_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    doc_type: Mapped[str] = mapped_column(String(20), nullable=False, default="INV")  # INV, CN, DN, BOE, ISD
    supplier_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True, index=True)
    supplier_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_invoice_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    books_posting_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    payment_due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    payment_status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNPAID")  # PAID, UNPAID, PARTIAL
    is_amendment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_reverse_charge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_import: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    boe_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_capital_goods: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    books_itc_eligibility_hint: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)  # ELIGIBLE, INELIGIBLE, BLOCKED, PENDING_REVIEW

    taxable_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    total_tax: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    invoice_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    is_duplicate_in_source: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_sheet: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_record_ref: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
