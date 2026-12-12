from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.client import ClientSetting
from app.models.exception import ExceptionHistory, ExceptionItem
from app.models.reconciliation import ReconciliationRun
from app.models.rules import GSTRuleSet
from app.models.upload import UploadBatch


def get_client_settings_or_default(db: Session, client_id: int) -> ClientSetting:
    cs = db.query(ClientSetting).filter(ClientSetting.client_id == client_id).first()
    if not cs:
        cs = ClientSetting(client_id=client_id)
        db.add(cs)
        db.flush()
    return cs


def get_active_rule_set(db: Session, version: Optional[str] = None) -> GSTRuleSet:
    q = db.query(GSTRuleSet)
    if version:
        rs = q.filter(GSTRuleSet.version == version).first()
        if rs:
            return rs
    rs = q.filter(GSTRuleSet.is_active.is_(True)).order_by(GSTRuleSet.effective_from.desc()).first()
    if not rs:
        raise ValueError("No active GST Rule Set configured")
    return rs


def next_run_number(
    db: Session, client_id: int, gstin_id: int, recon_type: str, financial_year: str, tax_period: str
) -> int:
    current_max = (
        db.query(func.max(ReconciliationRun.run_number))
        .filter(
            ReconciliationRun.client_id == client_id,
            ReconciliationRun.gstin_id == gstin_id,
            ReconciliationRun.recon_type == recon_type,
            ReconciliationRun.financial_year == financial_year,
            ReconciliationRun.tax_period == tax_period,
        )
        .scalar()
    )
    return int(current_max or 0) + 1


def get_latest_parsed_batch(
    db: Session, client_id: int, gstin_id: int, return_type: str, financial_year: str, tax_period: str
) -> Optional[UploadBatch]:
    return (
        db.query(UploadBatch)
        .filter(
            UploadBatch.client_id == client_id,
            UploadBatch.gstin_id == gstin_id,
            UploadBatch.return_type == return_type,
            UploadBatch.financial_year == financial_year,
            UploadBatch.tax_period == tax_period,
            UploadBatch.status == "PARSED",
        )
        .order_by(UploadBatch.id.desc())
        .first()
    )


def build_batch_manifest_entry(batch: Optional[UploadBatch]) -> Optional[Dict[str, Any]]:
    if not batch:
        return None
    return {
        "batch_id": batch.id,
        "filename": batch.original_filename,
        "sha256": batch.sha256_hash,
        "record_count": batch.record_count,
        "uploaded_at": batch.created_at.isoformat(),
    }


def is_within_tolerance(
    diff_val: Decimal,
    base_val: Decimal,
    amount_tolerance: Decimal,
    percentage_tolerance: Decimal,
) -> bool:
    abs_diff = abs(diff_val)
    if abs_diff == Decimal("0.00"):
        return True
    if abs_diff <= amount_tolerance:
        return True
    if base_val != Decimal("0.00"):
        ratio = (abs_diff / abs(base_val)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        if ratio <= percentage_tolerance:
            return True
    return False


def compute_risk_level(tax_diff: Decimal, taxable_diff: Decimal, category: str) -> str:
    if category == "DUPLICATE":
        return "HIGH"
    impact = max(abs(tax_diff), abs(taxable_diff) * Decimal("0.18"))
    if impact >= Decimal("100000.00"):
        return "CRITICAL"
    if impact >= Decimal("25000.00"):
        return "HIGH"
    if impact >= Decimal("1000.00"):
        return "MEDIUM"
    return "LOW"


def create_exception(
    db: Session,
    *,
    client_id: int,
    gstin_id: int,
    run_id: int,
    recon_type: str,
    financial_year: str,
    tax_period: str,
    category: str,
    title: str,
    reason: str,
    taxable_diff: Decimal,
    tax_diff: Decimal,
    source_references: Dict[str, Any],
    actor_id: Optional[int] = None,
    risk_level: Optional[str] = None,
) -> ExceptionItem:
    risk = risk_level or compute_risk_level(tax_diff, taxable_diff, category)
    exc = ExceptionItem(
        client_id=client_id,
        gstin_id=gstin_id,
        run_id=run_id,
        recon_type=recon_type,
        financial_year=financial_year,
        tax_period=tax_period,
        category=category,
        risk_level=risk,
        status="OPEN",
        title=title[:255],
        reason=reason,
        taxable_diff=taxable_diff,
        tax_diff=tax_diff,
        source_references=source_references,
    )
    db.add(exc)
    db.flush()
    db.add(
        ExceptionHistory(
            exception_id=exc.id,
            client_id=client_id,
            action="CREATED",
            from_status=None,
            to_status="OPEN",
            comment=reason,
            actor_id=actor_id,
        )
    )
    return exc
