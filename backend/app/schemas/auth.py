from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    identifier: Optional[str] = Field(default=None, min_length=3, max_length=255)
    email: Optional[EmailStr] = None
    password: str = Field(min_length=6, max_length=128)


class RegisterWithGSTINRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    legal_name: str = Field(min_length=2, max_length=255)
    trade_name: Optional[str] = None
    gstin: str = Field(min_length=15, max_length=15)
    registration_type: str = "REGULAR"
    default_financial_year: str = "2026-27"
    branch_name: Optional[str] = "Head Office"


class UserSummary(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_superadmin: bool = False
    is_active: bool
    assigned_client_ids: List[int] = []
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserSummary


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(pattern="^(ADMIN|PREPARER|REVIEWER)$")
    assigned_client_ids: List[int] = []


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    role: Optional[str] = Field(default=None, pattern="^(ADMIN|PREPARER|REVIEWER)$")
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)
    assigned_client_ids: Optional[List[int]] = None
