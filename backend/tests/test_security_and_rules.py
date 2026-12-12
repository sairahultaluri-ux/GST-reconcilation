from decimal import Decimal
import io
import zipfile

from app.seeds.bootstrap import make_valid_gstin
from app.services.normalizer import to_decimal


def test_decimal_precision_no_float_drift():
    a = to_decimal("0.10")
    b = to_decimal("0.20")
    assert isinstance(a, Decimal)
    assert a + b == Decimal("0.30")


def test_zip_slip_rejected(client):
    login = client.post("/api/v1/auth/login", json={"email": "admin@gstaudit.in", "password": "Admin@1234"})
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    gstin = make_valid_gstin("27AAACT9999K1Z")
    c_res = client.post(
        "/api/v1/clients",
        headers=hdr,
        json={
            "client_code": "T-SEC",
            "legal_name": "Security Test Co",
            "pan": "AAACT9999K",
            "primary_state_code": "27",
            "initial_gstin": {"gstin": gstin},
        },
    ).json()

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("../../evil.json", '{"gstin": "x"}')

    up = client.post(
        "/api/v1/uploads",
        headers=hdr,
        data={"client_id": c_res["id"], "gstin_id": c_res["gstins"][0]["id"], "return_type": "GSTR1", "financial_year": "2025-26", "tax_period": "042025"},
        files={"file": ("evil.zip", zbuf.getvalue(), "application/zip")},
    )
    assert up.status_code == 201
    assert up.json()["status"] == "FAILED"


def test_logout_revokes_token_and_demo_mode_loads(client):
    login = client.post("/api/v1/auth/login", json={"email": "admin@gstaudit.in", "password": "Admin@1234"})
    token = login.json()["access_token"]
    hdr = {"Authorization": f"Bearer {token}"}

    demo_res = client.post("/api/v1/demo/load", headers=hdr)
    assert demo_res.status_code == 200
    assert demo_res.json()["status"] in ("loaded", "already_loaded")

    dash = client.get("/api/v1/dashboard/summary", headers=hdr)
    assert dash.status_code == 200
    assert dash.json()["clients_count"] >= 1

    logs = client.get("/api/v1/dashboard/audit-logs", headers=hdr)
    assert logs.status_code == 200 and len(logs.json()) > 0

    logout = client.post("/api/v1/auth/logout", headers=hdr)
    assert logout.status_code == 200

    # Revoked token must be rejected
    me_after = client.get("/api/v1/auth/me", headers=hdr)
    assert me_after.status_code == 401


def test_zip_pdf_upload_and_invalid_pdf_handling(client):
    import json
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet

    login = client.post("/api/v1/auth/login", json={"email": "admin@gstaudit.in", "password": "Admin@1234"})
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}
    gstin = make_valid_gstin("37ABCCS8461K1Z")
    c_res = client.post(
        "/api/v1/clients",
        headers=hdr,
        json={
            "client_code": "T-ZIP",
            "legal_name": "Zip Test Co",
            "pan": "ABCCS8461K",
            "primary_state_code": "37",
            "default_financial_year": "2026-27",
            "initial_gstin": {"gstin": gstin},
        },
    ).json()

    # 1) Corrupt/empty PDF inside ZIP -> FAILED with clear error
    z_bad_pdf = io.BytesIO()
    with zipfile.ZipFile(z_bad_pdf, "w") as zf:
        zf.writestr("GSTR1_37ABCCS8461K1ZT_072026.pdf", b"%PDF-1.4 corrupt")
    up_bad = client.post(
        "/api/v1/uploads",
        headers=hdr,
        data={"client_id": c_res["id"], "gstin_id": c_res["gstins"][0]["id"], "return_type": "GSTR1", "financial_year": "2026-27", "tax_period": "072026"},
        files={"file": ("g1_bad_pdf.zip", z_bad_pdf.getvalue(), "application/zip")},
    )
    assert up_bad.status_code == 201
    assert up_bad.json()["status"] == "FAILED"

    # 2) Valid GST Portal-style GSTR-1 Summary PDF inside ZIP -> PARSED
    pdf_buf = io.BytesIO()
    doc = SimpleDocTemplate(pdf_buf)
    styles = getSampleStyleSheet()
    tbl = Table(
        [
            ["Description", "No. of records", "Document Type", "Value", "Integrated Tax", "Central Tax", "State/UT Tax", "Cess"],
            ["4A - Taxable outward supplies made to registered persons - B2B Regular", "", "", "", "", "", "", ""],
            ["Total", "10", "Invoice", "1,00,000.00", "0.00", "9,000.00", "9,000.00", "0.00"],
            ["8 - Nil rated, exempted and non GST outward supplies", "", "", "", "", "", "", ""],
            ["- Nil", "", "", "25,000.00", "", "", "", ""],
            ["- Exempted", "", "", "5,000.00", "", "", "", ""],
            ["- Non-GST", "", "", "0.00", "", "", "", ""],
        ]
    )
    tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    doc.build([
        Paragraph("FORM GSTR-1", styles["Normal"]),
        Paragraph(f"Financial year 2026-27", styles["Normal"]),
        Paragraph("Tax period July", styles["Normal"]),
        Paragraph(f"1 GSTIN {gstin}", styles["Normal"]),
        tbl,
    ])
    z_good_pdf = io.BytesIO()
    with zipfile.ZipFile(z_good_pdf, "w") as zf:
        zf.writestr(f"GSTR1_{gstin}_072026.pdf", pdf_buf.getvalue())
    up_good = client.post(
        "/api/v1/uploads",
        headers=hdr,
        data={"client_id": c_res["id"], "gstin_id": c_res["gstins"][0]["id"], "return_type": "GSTR1", "financial_year": "2026-27", "tax_period": "072026"},
        files={"file": (f"GSTR1_{gstin}_072026.zip", z_good_pdf.getvalue(), "application/zip")},
    )
    assert up_good.status_code == 201
    assert up_good.json()["status"] == "PARSED", up_good.json()
    assert up_good.json()["record_count"] == 4

    # 3) Mixed ZIP with JSON + auxiliary .txt -> PARSED (skips unsupported .txt)
    z_mix = io.BytesIO()
    g1_data = {"gstin": gstin, "fp": "072026", "b2cs": [{"pos": "37", "txval": 10000, "iamt": 0, "camt": 900, "samt": 900, "csamt": 0}]}
    with zipfile.ZipFile(z_mix, "w") as zf:
        zf.writestr("readme.txt", "aux")
        zf.writestr("returns.json", json.dumps(g1_data))
    up_mix = client.post(
        "/api/v1/uploads",
        headers=hdr,
        data={"client_id": c_res["id"], "gstin_id": c_res["gstins"][0]["id"], "return_type": "GSTR1", "financial_year": "2026-27", "tax_period": "072026"},
        files={"file": ("g1_mixed.zip", z_mix.getvalue(), "application/zip")},
    )
    assert up_mix.status_code == 201
    assert up_mix.json()["status"] == "PARSED"
    assert up_mix.json()["record_count"] == 1


def test_register_with_own_gstin_and_login_with_gstin_isolated(client):
    gstin_own = make_valid_gstin("36AABCR5555N1Z")
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Rahul Owner",
            "email": "rahul@ownbusiness.in",
            "password": "MyPassword@1",
            "legal_name": "Own Business Pvt Ltd",
            "gstin": gstin_own,
            "default_financial_year": "2026-27",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_data = reg.json()
    assert reg_data["user"]["role"] == "ADMIN"
    assert reg_data["user"]["is_superadmin"] is False
    own_hdr = {"Authorization": f"Bearer {reg_data['access_token']}"}

    # User sees ONLY their own registered client
    clients_res = client.get("/api/v1/clients", headers=own_hdr)
    assert clients_res.status_code == 200
    assert len(clients_res.json()) == 1
    assert clients_res.json()[0]["gstins"][0]["gstin"] == gstin_own

    # User cannot access another tenant's client (e.g. client_id=1 from earlier tests)
    other = client.get("/api/v1/clients/1", headers=own_hdr)
    assert other.status_code == 403

    # User can log in directly using their 15-digit GSTIN + password
    gstin_login = client.post("/api/v1/auth/login", json={"identifier": gstin_own, "password": "MyPassword@1"})
    assert gstin_login.status_code == 200, gstin_login.text
    assert gstin_login.json()["user"]["email"] == "rahul@ownbusiness.in"

