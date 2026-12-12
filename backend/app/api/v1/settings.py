from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.rules import GstRuleVersion, MappingProfile
from app.models.user import AuditLog, User
from app.schemas import ClientOut, MappingProfileCreate, MappingProfileOut, RuleVersionCreate, RuleVersionOut
from app.services.audit_service import log_audit
from app.services.demo_seeder import seed_demo_workspace
from app.services.rule_engine import ensure_default_rules

router = APIRouter(prefix="/settings", tags=["Rules, Mapping & Audit Settings"])


@router.get("/rules", response_model=List[RuleVersionOut])
def list_rule_versions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_default_rules(db)
    db.commit()
    return db.query(GstRuleVersion).order_by(GstRuleVersion.effective_from.desc(), GstRuleVersion.id.desc()).all()


@router.post("/rules", response_model=RuleVersionOut)
def create_rule_version(
    body: RuleVersionCreate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if db.query(GstRuleVersion).filter(GstRuleVersion.version_code == body.version_code).first():
        raise HTTPException(status_code=400, detail="Rule version code already exists")
    rule = GstRuleVersion(
        version_code=body.version_code,
        name=body.name,
        effective_from=body.effective_from,
        effective_to=body.effective_to,
        source_reference=body.source_reference,
        description=body.description,
        config_json=body.config_json,
        created_by=current_user.id,
        is_active=True,
    )
    db.add(rule)
    db.flush()
    log_audit(
        db,
        user_id=current_user.id,
        client_id=None,
        entity_type="gst_rule_version",
        entity_id=rule.id,
        action="CREATE_RULE_VERSION",
        summary=f"Created GST rule version {rule.version_code}",
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.get("/mapping-profiles", response_model=List[MappingProfileOut])
def list_mapping_profiles(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_default_rules(db)
    db.commit()
    return db.query(MappingProfile).order_by(MappingProfile.is_default.desc(), MappingProfile.id.asc()).all()


@router.post("/mapping-profiles", response_model=MappingProfileOut)
def create_mapping_profile(
    body: MappingProfileCreate,
    current_user: User = Depends(require_roles("admin", "preparer")),
    db: Session = Depends(get_db),
):
    prof = MappingProfile(
        client_id=body.client_id,
        return_type=body.return_type,
        name=body.name,
        column_map_json=body.column_map_json,
        is_default=body.is_default,
        created_by=current_user.id,
    )
    db.add(prof)
    db.commit()
    db.refresh(prof)
    return prof


@router.get("/audit-logs")
def list_audit_logs(
    client_id: Optional[int] = None,
    limit: int = 100,
    current_user: User = Depends(require_roles("admin", "reviewer")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if client_id:
        q = q.filter(AuditLog.client_id == client_id)
    logs = q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(min(limit, 500)).all()
    return [
        {
            "id": l.id,
            "user_id": l.user_id,
            "client_id": l.client_id,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "action": l.action,
            "summary": l.summary,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.post("/demo-seed", response_model=ClientOut)
def trigger_demo_seed(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    client = seed_demo_workspace(db, current_user.id)
    db.refresh(client)
    return client
