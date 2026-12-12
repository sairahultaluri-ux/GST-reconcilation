from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UploadedFile(Base):
    __tablename__ = "uploaded_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    return_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # GSTR1 | GSTR3B | GSTR2B | PURCHASE_REGISTER
    financial_year: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)  # MMYYYY e.g. 042025
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)  # JSON | XLSX | CSV | ZIP
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    stored_path: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PARSED")  # PARSED | FAILED | DUPLICATE
    is_duplicate_of_id: Mapped[Optional[int]] = mapped_column(ForeignKey("uploaded_files.id", ondelete="SET NULL"), nullable=True)
    parent_zip_file_id: Mapped[Optional[int]] = mapped_column(ForeignKey("uploaded_files.id", ondelete="SET NULL"), nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_errors_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    processing_logs_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    uploaded_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    raw_payloads = relationship("RawFilePayload", back_populates="uploaded_file", cascade="all, delete-orphan")


class RawFilePayload(Base):
    """Unmodified extracted raw source data keyed by sheet or JSON section for full auditability."""

    __tablename__ = "raw_file_payloads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uploaded_file_id: Mapped[int] = mapped_column(ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    sheet_or_section: Mapped[str] = mapped_column(String(128), nullable=False)
    raw_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    uploaded_file = relationship("UploadedFile", back_populates="raw_payloads")
