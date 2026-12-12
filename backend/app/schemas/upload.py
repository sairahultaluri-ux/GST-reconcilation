from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class ProcessingLogOut(BaseModel):
    id: int
    level: str
    stage: str
    message: str
    context: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RawSourceFileOut(BaseModel):
    id: int
    filename: str
    member_path: Optional[str] = None
    file_format: str
    sha256_hash: str
    detected_gstin: Optional[str] = None
    detected_period: Optional[str] = None
    raw_metadata: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class UploadBatchOut(BaseModel):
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
    is_duplicate: bool
    duplicate_of_batch_id: Optional[int] = None
    record_count: int
    error_count: int
    validation_summary: Optional[Dict[str, Any]] = None
    created_at: datetime
    source_files: List[RawSourceFileOut] = []
    processing_logs: List[ProcessingLogOut] = []

    model_config = {"from_attributes": True}


class ColumnMappingProfileCreate(BaseModel):
    client_id: Optional[int] = None
    return_type: str
    profile_name: str
    is_default: bool = False
    column_map: Dict[str, List[str]]


class ColumnMappingProfileOut(BaseModel):
    id: int
    client_id: Optional[int]
    return_type: str
    profile_name: str
    is_default: bool
    column_map: Dict[str, List[str]]
    created_at: datetime

    model_config = {"from_attributes": True}
