from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class NormalizedGstr1Record(Base):
    __tablename__ = "normalized_gstr1_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    uploaded_file_id: Mapped[int] = mapped_column(ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)

    table_code: Mapped[str] = mapped_column(String(32), nullable=False)
    section_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # B2B|B2CL|B2CS|EXP|CDNR|CDNUR|NIL_EXEMPT|RCM|B2BA|CDNRA|HSN|NON_GST
    is_amendment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    original_period: Mapped[Optional[str]] = mapped_column(String(6), nullable=True)
    original_invoice_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    counterparty_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True, index=True)
    counterparty_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    invoice_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    invoice_number_norm: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    place_of_supply: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    reverse_charge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note_type: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)  # C | D | None

    taxable_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    source_ref_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class NormalizedGstr3bRecord(Base):
    __tablename__ = "normalized_gstr3b_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    uploaded_file_id: Mapped[int] = mapped_column(ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)

    table_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    taxable_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    source_ref_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class NormalizedGstr2bRecord(Base):
    __tablename__ = "normalized_gstr2b_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    uploaded_file_id: Mapped[int] = mapped_column(ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)

    table_code: Mapped[str] = mapped_column(String(32), nullable=False)
    section_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # B2B|B2BA|CDNR|CDNRA|IMPG|IMPGA|ISD
    is_amendment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    original_period: Mapped[Optional[str]] = mapped_column(String(6), nullable=True)
    original_invoice_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    supplier_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True, index=True)
    supplier_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    invoice_number_norm: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    invoice_type: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    note_type: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)  # C | D | None
    itc_availability: Mapped[str] = mapped_column(String(16), nullable=False, default="Y")  # Y | N | PENDING
    reason_ineligible: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    place_of_supply: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    reverse_charge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    taxable_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    is_duplicate_in_file: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    source_ref_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class NormalizedPurchaseRecord(Base):
    __tablename__ = "normalized_purchase_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    uploaded_file_id: Mapped[int] = mapped_column(ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)

    supplier_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True, index=True)
    supplier_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    invoice_number_norm: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    voucher_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    doc_type: Mapped[str] = mapped_column(String(16), nullable=False, default="INV")  # INV | CR | DR | IMPG
    supply_category: Mapped[str] = mapped_column(String(32), nullable=False, default="INPUT")  # INPUT|CAPITAL_GOODS|INPUT_SERVICE|INELIGIBLE|EXEMPT_USE
    itc_eligibility_books: Mapped[str] = mapped_column(String(24), nullable=False, default="ELIGIBLE")  # ELIGIBLE|INELIGIBLE|BLOCKED|PENDING
    payment_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PAID")  # PAID|UNPAID|PARTIAL
    payment_due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    taxable_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    igst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    sgst: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cess: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    is_rcm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_duplicate_in_file: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    source_ref_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
