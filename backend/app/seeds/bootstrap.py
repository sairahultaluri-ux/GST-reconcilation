import json
from typing import Any, Dict
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.client import Client, ClientGSTIN, ClientSetting
from app.models.user import User, UserClientAccess, UserRole
from app.services.audit_service import record_audit_log
from app.services.file_parser import process_upload_batch
from app.services.gst_validator import compute_gstin_checksum, get_state_name
from app.services.gstr9_service import run_gstr9_reconciliation
from app.services.itc_service import compute_itc_rule_working, run_itc_reconciliation
from app.services.recon_1_vs_3b import run_gstr1_vs_3b
from app.services.recon_2b_vs_pr import run_gstr2b_vs_pr
from app.services.rule_engine import ensure_default_rules_and_profiles


def make_valid_gstin(prefix14: str) -> str:
    return f"{prefix14}{compute_gstin_checksum(prefix14)}"


def seed_initial_users_and_rules(db: Session) -> None:
    ensure_default_rules_and_profiles(db)

    defaults = [
        ("admin@gstaudit.in", "CA Arvind Mehta (Admin)", "Admin@1234", UserRole.ADMIN.value),
        ("preparer@gstaudit.in", "Priya Sharma (Preparer)", "Preparer@1234", UserRole.PREPARER.value),
        ("reviewer@gstaudit.in", "CA Vikram Nair (Reviewer)", "Reviewer@1234", UserRole.REVIEWER.value),
    ]
    for email, name, pwd, role in defaults:
        existing_u = db.query(User).filter(User.email == email).first()
        is_sa = email == "admin@gstaudit.in"
        if not existing_u:
            db.add(
                User(
                    email=email,
                    full_name=name,
                    password_hash=hash_password(pwd),
                    role=role,
                    is_superadmin=is_sa,
                    is_active=True,
                )
            )
        elif is_sa and not existing_u.is_superadmin:
            existing_u.is_superadmin = True
    db.commit()


def load_demo_workspace_data(db: Session, actor_id: int) -> Dict[str, Any]:
    existing = db.query(Client).filter(Client.client_code == "DEMO-APEX").first()
    if existing:
        return {
            "status": "already_loaded",
            "client_id": existing.id,
            "message": "Demo Mode client (DEMO-APEX) is already present.",
        }

    gstin_mh = make_valid_gstin("27AABCA1234F1Z")
    gstin_ka = make_valid_gstin("29AABCA1234F1Z")
    sup_1 = make_valid_gstin("27AAACS9988G1Z")
    sup_2 = make_valid_gstin("29BBBCD4455H1Z")
    sup_3 = make_valid_gstin("27CCCCE7766K1Z")

    demo_client = Client(
        client_code="DEMO-APEX",
        legal_name="[DEMO MODE] Apex Precision Engineering Pvt. Ltd.",
        trade_name="Apex Precision (Sample Demo Data)",
        pan="AABCA1234F",
        primary_state_code="27",
        primary_state_name=get_state_name("27"),
        default_registration_type="REGULAR",
        default_financial_year="2025-26",
        is_demo=True,
        notes="Clearly labelled Demo Mode sample dataset for evaluation.",
        created_by_id=actor_id,
    )
    db.add(demo_client)
    db.flush()
    db.add(ClientSetting(client_id=demo_client.id, updated_by_id=actor_id))

    g_mh = ClientGSTIN(
        client_id=demo_client.id,
        gstin=gstin_mh,
        state_code="27",
        state_name=get_state_name("27"),
        registration_type="REGULAR",
        branch_name="Pune Head Office",
        filing_frequency="MONTHLY",
    )
    g_ka = ClientGSTIN(
        client_id=demo_client.id,
        gstin=gstin_ka,
        state_code="29",
        state_name=get_state_name("29"),
        registration_type="REGULAR",
        branch_name="Bengaluru Unit",
        filing_frequency="MONTHLY",
    )
    db.add_all([g_mh, g_ka])
    db.flush()

    # Grant Preparer & Reviewer access to demo client
    for u in db.query(User).filter(User.role != UserRole.ADMIN.value).all():
        db.add(UserClientAccess(user_id=u.id, client_id=demo_client.id, assigned_by_id=actor_id))
    db.flush()

    # Sample GSTR-1 JSON for 042025
    g1_payload = {
        "gstin": gstin_mh,
        "fp": "042025",
        "b2b": [
            {
                "ctin": sup_1,
                "inv": [
                    {"inum": "APEX/25-26/001", "idt": "05-04-2025", "pos": "27", "rchrg": "N", "itms": [{"itm_det": {"txval": 500000, "iamt": 0, "camt": 45000, "samt": 45000, "csamt": 0}}]},
                    {"inum": "APEX/25-26/002", "idt": "12-04-2025", "pos": "29", "rchrg": "N", "itms": [{"itm_det": {"txval": 300000, "iamt": 54000, "camt": 0, "samt": 0, "csamt": 0}}]},
                ],
            }
        ],
        "b2cs": [{"pos": "27", "txval": 100000, "iamt": 0, "camt": 9000, "samt": 9000, "csamt": 0}],
        "exp": [{"exp_typ": "WPAY", "inv": [{"inum": "EXP/25-26/01", "idt": "18-04-2025", "itms": [{"txval": 200000, "iamt": 36000, "csamt": 0}]}]}],
        "b2ba": [
            {
                "ctin": sup_1,
                "inv": [
                    {"inum": "APEX/24-25/889", "idt": "20-03-2025", "oinum": "APEX/24-25/889", "oidt": "20-03-2025", "orig_period": "032025", "pos": "27", "rchrg": "N", "itms": [{"itm_det": {"txval": 25000, "iamt": 0, "camt": 2250, "samt": 2250, "csamt": 0}}]}
                ],
            }
        ],
        "nil": {"inv": [{"nil_amt": 40000, "expt_amt": 10000, "ngsup_amt": 5000}]},
    }
    g3b_payload = {
        "gstin": gstin_mh,
        "ret_period": "042025",
        "sup_details": {
            "osup_det": {"txval": 925000, "iamt": 54000, "camt": 56250, "samt": 56250, "csamt": 0},
            "osup_zero": {"txval": 200000, "iamt": 36000, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nil_exmp": {"txval": 50000, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
            "isup_rev": {"txval": 30000, "iamt": 5400, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nongst": {"txval": 5000, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
        },
        "itc_elg": {
            "itc_avl": [
                {"ty": "IMPG", "iamt": 18000, "camt": 0, "samt": 0, "csamt": 0},
                {"ty": "OTH", "iamt": 27000, "camt": 18000, "samt": 18000, "csamt": 0},
            ],
            "itc_rev": [{"ty": "RUL", "iamt": 0, "camt": 900, "samt": 900, "csamt": 0}],
        },
        "tx_pmt": {"tx_py": [{"cash": 115000, "itc": 79200}]},
    }
    g2b_payload = {
        "data": {
            "gstin": gstin_mh,
            "rtnprd": "042025",
            "docdata": {
                "b2b": [
                    {
                        "ctin": sup_1,
                        "trdnm": "Steelcraft Components Ltd",
                        "inv": [
                            {"inum": "SC/25-26/101", "dt": "04-04-2025", "txval": 150000, "igst": 0, "cgst": 13500, "sgst": 13500, "cess": 0, "itcavl": "Y"},
                            {"inum": "SC/25-26/102", "dt": "10-04-2025", "txval": 50000, "igst": 0, "cgst": 4500, "sgst": 4500, "cess": 0, "itcavl": "Y"},
                        ],
                    },
                    {
                        "ctin": sup_2,
                        "trdnm": "CloudOps India Pvt Ltd",
                        "inv": [
                            {"inum": "CLD-0045", "dt": "15-04-2025", "txval": 150000, "igst": 27000, "cgst": 0, "sgst": 0, "cess": 0, "itcavl": "Y"},
                            {"inum": "CLD-0099", "dt": "22-04-2025", "txval": 20000, "igst": 3600, "cgst": 0, "sgst": 0, "cess": 0, "itcavl": "Y"},
                        ],
                    },
                ],
                "impg": [{"boenum": "BOE998811", "boedt": "19-04-2025", "portcd": "INNSA1", "txval": 100000, "igst": 18000, "cess": 0}],
            },
        }
    }
    pr_payload = {
        "gstin": gstin_mh,
        "tax_period": "042025",
        "records": [
            {"voucher_number": "PV-001", "doc_type": "INV", "supplier_gstin": sup_1, "supplier_name": "Steelcraft Components Ltd", "invoice_number": "SC2526101", "invoice_date": "04-04-2025", "payment_status": "PAID", "taxable_value": 150000, "igst": 0, "cgst": 13500, "sgst": 13500, "cess": 0},
            {"voucher_number": "PV-002", "doc_type": "INV", "supplier_gstin": sup_1, "supplier_name": "Steelcraft Components Ltd", "invoice_number": "SC/25-26/102", "invoice_date": "10-04-2025", "payment_status": "UNPAID", "taxable_value": 52000, "igst": 0, "cgst": 4680, "sgst": 4680, "cess": 0},
            {"voucher_number": "PV-003", "doc_type": "INV", "supplier_gstin": sup_2, "supplier_name": "CloudOps India Pvt Ltd", "invoice_number": "CLD-45", "invoice_date": "15-04-2025", "payment_status": "PAID", "taxable_value": 150000, "igst": 27000, "cgst": 0, "sgst": 0, "cess": 0},
            {"voucher_number": "PV-004", "doc_type": "INV", "supplier_gstin": sup_3, "supplier_name": "Metro Logistics", "invoice_number": "ML/778", "invoice_date": "25-04-2025", "payment_status": "UNPAID", "taxable_value": 35000, "igst": 0, "cgst": 3150, "sgst": 3150, "cess": 0},
            {"voucher_number": "PV-005", "doc_type": "BOE", "supplier_gstin": "", "supplier_name": "Import Customs", "invoice_number": "BOE998811", "invoice_date": "19-04-2025", "is_import": True, "boe_number": "BOE998811", "payment_status": "PAID", "taxable_value": 100000, "igst": 18000, "cgst": 0, "sgst": 0, "cess": 0},
        ],
    }

    process_upload_batch(db, client_id=demo_client.id, gstin_obj=g_mh, return_type="GSTR1", financial_year="2025-26", tax_period="042025", filename="demo_gstr1_042025.json", content=json.dumps(g1_payload).encode(), uploaded_by_id=actor_id)
    process_upload_batch(db, client_id=demo_client.id, gstin_obj=g_mh, return_type="GSTR3B", financial_year="2025-26", tax_period="042025", filename="demo_gstr3b_042025.json", content=json.dumps(g3b_payload).encode(), uploaded_by_id=actor_id)
    process_upload_batch(db, client_id=demo_client.id, gstin_obj=g_mh, return_type="GSTR2B", financial_year="2025-26", tax_period="042025", filename="demo_gstr2b_042025.json", content=json.dumps(g2b_payload).encode(), uploaded_by_id=actor_id)
    process_upload_batch(db, client_id=demo_client.id, gstin_obj=g_mh, return_type="PURCHASE_REGISTER", financial_year="2025-26", tax_period="042025", filename="demo_pr_042025.json", content=json.dumps(pr_payload).encode(), uploaded_by_id=actor_id)

    run_gstr1_vs_3b(db, client_id=demo_client.id, gstin_id=g_mh.id, financial_year="2025-26", tax_period="042025", executed_by_id=actor_id)
    run_gstr2b_vs_pr(db, client_id=demo_client.id, gstin_id=g_mh.id, financial_year="2025-26", tax_period="042025", executed_by_id=actor_id)
    itc_run = run_itc_reconciliation(db, client_id=demo_client.id, gstin_id=g_mh.id, financial_year="2025-26", tax_period="042025", executed_by_id=actor_id)
    compute_itc_rule_working(
        db,
        client_id=demo_client.id,
        gstin_id=g_mh.id,
        financial_year="2025-26",
        tax_period="042025",
        run_id=itc_run.id,
        rule_code="RULE_42",
        inputs={
            "total_input_tax_T": "81000",
            "non_business_T1": "0",
            "exempt_supplies_itc_T2": "0",
            "blocked_17_5_T3": "0",
            "exclusively_taxable_T4": "63000",
            "exempt_turnover_E": "50000",
            "total_turnover_F": "1150000",
        },
        notes="Demo Rule 42 common credit apportionment working",
        actor_id=actor_id,
    )
    run_gstr9_reconciliation(db, client_id=demo_client.id, gstin_id=g_mh.id, financial_year="2025-26", executed_by_id=actor_id)

    record_audit_log(db, action="DEMO_DATA_LOADED", entity_type="Client", entity_id=str(demo_client.id), user_id=actor_id, client_id=demo_client.id)
    db.commit()
    return {"status": "loaded", "client_id": demo_client.id, "gstin_ids": [g_mh.id, g_ka.id]}
