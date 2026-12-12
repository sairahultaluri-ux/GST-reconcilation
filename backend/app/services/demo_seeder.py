import io
import json
from typing import Dict

import openpyxl
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.client import Client, ClientGstin
from app.models.user import User, UserClientAccess
from app.services.file_parser import process_upload
from app.services.gst_validator import compute_gstin_checksum, validate_gstin
from app.services.recon_orchestrator import execute_reconciliation_run
from app.services.rule_engine import ensure_default_rules


def make_valid_gstin(prefix14: str) -> str:
    return prefix14 + compute_gstin_checksum(prefix14)


def ensure_seed_users_and_rules(db: Session) -> Dict[str, User]:
    ensure_default_rules(db)
    defaults = [
        ("admin@gstaudit.in", "CA Priya Nair (Partner)", "Admin@1234", "admin"),
        ("preparer@gstaudit.in", "Rahul Verma (Audit Senior)", "Preparer@1234", "preparer"),
        ("reviewer@gstaudit.in", "CA Ananya Iyer (Manager)", "Reviewer@1234", "reviewer"),
    ]
    users: Dict[str, User] = {}
    for email, name, pwd, role in defaults:
        u = db.query(User).filter(User.email == email).first()
        if not u:
            u = User(email=email, full_name=name, hashed_password=hash_password(pwd), role=role, is_active=True)
            db.add(u)
            db.flush()
        users[role] = u
    db.commit()
    return users


def seed_demo_workspace(db: Session, triggered_by_user_id: int) -> Client:
    """Create a clearly labelled Demo Client workspace with realistic GST data."""
    users = ensure_seed_users_and_rules(db)
    existing = db.query(Client).filter(Client.is_demo.is_(True), Client.is_active.is_(True)).first()
    if existing:
        return existing

    demo_gstin_mh = make_valid_gstin("27AABCU9603R1Z")
    demo_gstin_ka = make_valid_gstin("29AABCU9603R1Z")
    sup_1 = make_valid_gstin("27AAACS1205D1Z")
    sup_2 = make_valid_gstin("29BBBCD4412E1Z")
    sup_3 = make_valid_gstin("27CCCEF9981F1Z")

    client = Client(
        legal_name="DEMO - Apex Precision Components Pvt Ltd",
        trade_name="Apex Precision (Demo Mode)",
        pan="AABCU9603R",
        default_fy="2025-26",
        notes="Sample demo workspace for CA walkthroughs. Clearly isolated from live engagements.",
        is_demo=True,
        created_by=triggered_by_user_id,
    )
    db.add(client)
    db.flush()

    for role_key in ("preparer", "reviewer"):
        u = users.get(role_key)
        if u:
            db.add(
                UserClientAccess(
                    user_id=u.id,
                    client_id=client.id,
                    can_edit=True,
                    can_review=(role_key == "reviewer"),
                )
            )

    _, _, sc_mh, sn_mh = validate_gstin(demo_gstin_mh)
    _, _, sc_ka, sn_ka = validate_gstin(demo_gstin_ka)

    g_mh = ClientGstin(
        client_id=client.id, gstin=demo_gstin_mh, state_code=sc_mh or "27", state_name=sn_mh or "Maharashtra",
        registration_type="Regular", filing_frequency="Monthly", is_primary=True,
    )
    g_ka = ClientGstin(
        client_id=client.id, gstin=demo_gstin_ka, state_code=sc_ka or "29", state_name=sn_ka or "Karnataka",
        registration_type="Regular", filing_frequency="Monthly", is_primary=False,
    )
    db.add_all([g_mh, g_ka])
    db.flush()

    # Sample GSTR-1 JSON (042025)
    gstr1_payload = {
        "gstin": demo_gstin_mh,
        "fp": "042025",
        "b2b": [
            {
                "ctin": sup_1,
                "cname": "Starline Auto Ltd",
                "inv": [
                    {"inum": "APC/25-26/001", "idt": "05-04-2025", "val": 118000, "pos": "27", "rchrg": "N", "itms": [{"itm_det": {"txval": 100000, "iamt": 0, "camt": 9000, "samt": 9000, "csamt": 0}}]},
                    {"inum": "APC/25-26/002", "idt": "12-04-2025", "val": 59000, "pos": "29", "rchrg": "N", "itms": [{"itm_det": {"txval": 50000, "iamt": 9000, "camt": 0, "samt": 0, "csamt": 0}}]},
                ],
            }
        ],
        "b2cs": [{"pos": "27", "txval": 40000, "iamt": 0, "camt": 3600, "samt": 3600, "csamt": 0}],
        "exp": [{"exp_typ": "WPAY", "inv": [{"inum": "EXP/001", "idt": "18-04-2025", "itms": [{"itm_det": {"txval": 80000, "iamt": 14400, "camt": 0, "samt": 0, "csamt": 0}}]}]}],
        "cdnr": [{"ctin": sup_1, "nt": [{"nt_num": "CN/25-26/01", "nt_dt": "22-04-2025", "ntty": "C", "itms": [{"itm_det": {"txval": 10000, "iamt": 0, "camt": 900, "samt": 900, "csamt": 0}}]}]}],
        "nil": {"inv": [{"nil_amt": 12000, "expt_amt": 0, "ngsup_amt": 3000}]},
    }

    # Sample GSTR-3B JSON (042025) - intentional small variance on 3.1(a) for demo insight
    gstr3b_payload = {
        "gstin": demo_gstin_mh,
        "ret_period": "042025",
        "sup_details": {
            "osup_det": {"txval": 175000, "iamt": 9000, "camt": 11250, "samt": 11250, "csamt": 0},
            "osup_zero": {"txval": 80000, "iamt": 14400, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nil_exmp": {"txval": 12000, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
            "isup_rev": {"txval": 15000, "iamt": 2700, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nongst": {"txval": 3000, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
        },
        "itc_elg": {
            "itc_avl": [
                {"ty": "IMPG", "iamt": 5400, "camt": 0, "samt": 0, "csamt": 0},
                {"ty": "OTH", "iamt": 18000, "camt": 9000, "samt": 9000, "csamt": 0},
            ],
            "itc_rev": [{"ty": "RUL", "iamt": 900, "camt": 0, "samt": 0, "csamt": 0}],
            "itc_net": {"iamt": 22500, "camt": 9000, "samt": 9000, "csamt": 0},
            "itc_inelg": [{"ty": "OTH", "iamt": 0, "camt": 450, "samt": 450, "csamt": 0}],
        },
    }

    # Sample GSTR-2B JSON (042025)
    gstr2b_payload = {
        "data": {
            "gstin": demo_gstin_mh,
            "rtnprd": "042025",
            "docdata": {
                "b2b": [
                    {
                        "ctin": sup_1,
                        "trdnm": "SteelCraft Industries",
                        "inv": [
                            {"inum": "SC/2025/0101", "dt": "04-04-2025", "txval": 100000, "igst": 0, "cgst": 9000, "sgst": 9000, "cess": 0, "itcavl": "Y"},
                            {"inum": "SC/2025/0102", "dt": "14-04-2025", "txval": 25000, "igst": 0, "cgst": 2250, "sgst": 2250, "cess": 0, "itcavl": "Y"},
                        ],
                    },
                    {
                        "ctin": sup_2,
                        "trdnm": "Southern Logistics LLP",
                        "inv": [
                            {"inum": "SL-889", "dt": "10-04-2025", "txval": 60000, "igst": 10800, "cgst": 0, "sgst": 0, "cess": 0, "itcavl": "Y"},
                        ],
                    },
                ],
                "impg": [
                    {"boenum": "BOE-449021", "boedt": "16-04-2025", "portcd": "INNSA1", "txval": 30000, "igst": 5400, "cess": 0}
                ],
            },
        }
    }

    # Sample Purchase Register Excel
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "PurchaseRegister"
    ws.append([
        "Supplier GSTIN", "Supplier Name", "Invoice No", "Invoice Date", "Doc Type",
        "Supply Category", "ITC Eligibility", "Payment Status", "Taxable Value", "IGST", "CGST", "SGST", "Cess",
    ])
    ws.append([sup_1, "SteelCraft Industries", "SC/2025/0101", "04-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 100000, 0, 9000, 9000, 0])
    ws.append([sup_2, "Southern Logistics LLP", "SL/889", "10-04-2025", "INV", "INPUT_SERVICE", "ELIGIBLE", "PAID", 62000, 11160, 0, 0, 0])
    ws.append([sup_3, "Metro Catering Services", "MCS-404", "19-04-2025", "INV", "INELIGIBLE", "BLOCKED", "PAID", 15000, 0, 1350, 1350, 0])
    ws.append(["", "ICEGATE Customs", "BOE-449021", "16-04-2025", "IMPG", "INPUT", "ELIGIBLE", "PAID", 30000, 5400, 0, 0, 0])
    pr_buf = io.BytesIO()
    wb.save(pr_buf)

    for rt, fname, raw_bytes in [
        ("GSTR1", "demo_gstr1_042025.json", json.dumps(gstr1_payload).encode()),
        ("GSTR3B", "demo_gstr3b_042025.json", json.dumps(gstr3b_payload).encode()),
        ("GSTR2B", "demo_gstr2b_042025.json", json.dumps(gstr2b_payload).encode()),
        ("PURCHASE_REGISTER", "demo_purchase_register_042025.xlsx", pr_buf.getvalue()),
    ]:
        process_upload(
            db,
            client_gstin=g_mh,
            return_type=rt,
            tax_period="042025",
            original_filename=fname,
            content=raw_bytes,
            uploaded_by=triggered_by_user_id,
        )

    execute_reconciliation_run(
        db,
        client_id=client.id,
        gstin_id=g_mh.id,
        tax_period="042025",
        financial_year="2025-26",
        run_type="FULL",
        user_id=triggered_by_user_id,
        itc_params={"exempt_turnover": "50000", "total_turnover": "500000"},
    )
    db.commit()
    return client
