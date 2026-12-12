from datetime import date
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.rules import GSTRuleSet
from app.models.user import User, UserRole
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/rules", tags=["GST Rules & Configuration"])


class RuleSetCreate(BaseModel):
    version: str
    name: str
    effective_from: date
    effective_to: Optional[date] = None
    source_reference: str
    table_mappings: List[Dict[str, Any]]
    itc_parameters: Dict[str, Any]
    gstr9_mappings: List[Dict[str, Any]]
    notes: Optional[str] = None


@router.get("")
def list_rule_sets(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rules = db.query(GSTRuleSet).order_by(GSTRuleSet.effective_from.desc()).all()
    return [
        {
            "id": r.id,
            "version": r.version,
            "name": r.name,
            "effective_from": r.effective_from.isoformat(),
            "effective_to": r.effective_to.isoformat() if r.effective_to else None,
            "source_reference": r.source_reference,
            "is_active": r.is_active,
            "table_mappings": r.table_mappings,
            "itc_parameters": r.itc_parameters,
            "gstr9_mappings": r.gstr9_mappings,
            "notes": r.notes,
        }
        for r in rules
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_rule_set(
    payload: RuleSetCreate,
    admin: User = Depends(require_roles([UserRole.ADMIN])),
    db: Session = Depends(get_db),
):
    if db.query(GSTRuleSet).filter(GSTRuleSet.version == payload.version).first():
        raise HTTPException(status_code=409, detail=f"Rule version '{payload.version}' already exists")
    rs = GSTRuleSet(
        version=payload.version,
        name=payload.name,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        source_reference=payload.source_reference,
        is_active=True,
        table_mappings=payload.table_mappings,
        itc_parameters=payload.itc_parameters,
        gstr9_mappings=payload.gstr9_mappings,
        notes=payload.notes,
    )
    db.add(rs)
    record_audit_log(
        db,
        action="RULE_SET_CREATED",
        entity_type="GSTRuleSet",
        entity_id=payload.version,
        user_id=admin.id,
        details={"source_reference": payload.source_reference},
    )
    db.commit()
    db.refresh(rs)
    return {"id": rs.id, "version": rs.version, "name": rs.name}
