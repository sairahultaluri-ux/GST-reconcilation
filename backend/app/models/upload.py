from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class UploadBatch(Base):
    __tablename__ = "upload_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    gstin_id: Mapped[int] = mapped_column(ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False, index=True)
    return_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # GSTR1, GSTR3B, GSTR2B, PURCHASE_REGISTER
    financial_year: Mapped[str] = mapped_column(String(9), nullable=False, index=True)
    tax_period: Mapped[str] = mapped_column(String(6), nullable=False, index=True)  # MMYYYY e.g. 042025
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(20), nullable=False)  # JSON, XLSX, CSV, ZIP
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="UPLOADED", index=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duplicate_of_batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("upload_batches.id", ondelete="SET NULL"), nullable=True)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_summary: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    uploaded_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    source_files = relationship("RawSourceFile", back_populates="upload_batch", cascade="all, delete-orphan")
    processing_logs = relationship("ProcessingLog", back_populates="upload_batch", cascade="all, delete-orphan")


class RawSourceFile(Base):
    __tablename__ = "raw_source_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    upload_batch_id: Mapped[int] = mapped_column(ForeignKey("upload_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    member_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    file_format: Mapped[str] = mapped_column(String(20), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    detected_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True)
    detected_period: Mapped[Optional[str]] = mapped_column(String(6), nullable=True)
    raw_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    upload_batch = relationship("UploadBatch", back_populates="source_files")
    raw_rows = relationship("RawSourceRow", back_populates="raw_file", cascade="all, delete-orphan")


class RawSourceRow(Base):
    __tablename__ = "raw_source_rows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    raw_file_id: Mapped[int] = mapped_column(ForeignKey("raw_source_files.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    sheet_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    return_table: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    raw_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    raw_file = relationship("RawSourceFile", back_populates="raw_rows")


class ProcessingLog(Base):
    __tablename__ = "processing_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    upload_batch_id: Mapped[int] = mapped_column(ForeignKey("upload_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    level: Mapped[str] = mapped_column(String(20), nullable=False, default="INFO")  # INFO, WARNING, ERROR
    stage: Mapped[str] = mapped_column(String(60), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    upload_batch = relationship("UploadBatch", back_populates="processing_logs")
