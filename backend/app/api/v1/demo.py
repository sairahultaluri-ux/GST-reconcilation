from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_accessible_client_ids, require_roles
from app.core.database import get_db
from app.models.client import Client
from app.models.user import User, UserRole
from app.seeds.bootstrap import load_demo_workspace_data

router = APIRouter(prefix="/demo", tags=["Demo Mode"])


@router.post("/load")
def load_demo_data(
    current_user: User = Depends(require_roles([UserRole.ADMIN, UserRole.PREPARER])),
    db: Session = Depends(get_db),
):
    """Explicitly loads a clearly labelled Demo Mode client & sample GST reconciliation dataset."""
    return load_demo_workspace_data(db, actor_id=current_user.id)


@router.post("/clear")
def clear_demo_data(
    current_user: User = Depends(require_roles([UserRole.ADMIN])),
    db: Session = Depends(get_db),
):
    """Removes Demo Mode sample clients visible to the current Admin."""
    q = db.query(Client).filter(Client.is_demo.is_(True))
    cids = get_accessible_client_ids(db, current_user)
    if cids is not None:
        q = q.filter(Client.id.in_(cids)) if cids else q.filter(Client.id == -1)
    demo_clients = q.all()
    count = len(demo_clients)
    for c in demo_clients:
        db.delete(c)
    db.commit()
    return {"status": "cleared", "removed_clients": count}
