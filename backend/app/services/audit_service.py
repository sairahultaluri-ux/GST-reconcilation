from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.user import AuditLog


def log_audit(
    db: Session,
    *,
    user_id: Optional[int],
    client_id: Optional[int],
    entity_type: str,
    entity_id: Optional[Any],
    action: str,
    summary: str,
    before_json: Optional[dict] = None,
    after_json: Optional[dict] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    """Append an immutable entry to audit_logs."""
    entry = AuditLog(
        user_id=user_id,
        client_id=client_id,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        action=action,
        summary=summary,
        before_json=before_json,
        after_json=after_json,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
