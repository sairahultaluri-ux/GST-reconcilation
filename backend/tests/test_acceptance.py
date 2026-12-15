import io
import json
import zipfile
from datetime import date, datetime
from decimal import Decimal

import openpyxl

from app.services.gst_validator import compute_gstin_checksum


def gstin(prefix14: str) -> str:
    return prefix14 + compute_gstin_checksum(prefix14)


def auth_header(client, email: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def build_xlsx(headers: list, rows: list) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Register"
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_full_acceptance_suite(client):
    admin_hdr = auth_header(client, "admin@gstaudit.in", "Admin@1234")
    prep_hdr = auth_header(client, "preparer@gstaudit.in", "Preparer@1234")
    rev_hdr = auth_header(client, "reviewer@gstaudit.in", "Reviewer@1234")

    # 1. Create two clients (Client A & Client B) + Multiple GSTINs for Client A
    c_a = client.post("/api/v1/clients", headers=admin_hdr, json={"legal_name": "Alpha Metals Pvt Ltd", "default_fy": "2025-26"}).json()
    c_b = client.post("/api/v1/clients", headers=admin_hdr, json={"legal_name": "Beta Textiles LLP", "default_fy": "2025-26"}).json()

    g_a_mh = gstin("27AAACA1111A1Z")
    g_a_ka = gstin("29AAACA1111A1Z")
    g_b_dl = gstin("07AAACB2222B1Z")

    ga1 = client.post(f"/api/v1/clients/{c_a['id']}/gstins", headers=admin_hdr, json={"gstin": g_a_mh, "is_primary": True}).json()
    ga2 = client.post(f"/api/v1/clients/{c_a['id']}/gstins", headers=admin_hdr, json={"gstin": g_a_ka}).json()
    gb1 = client.post(f"/api/v1/clients/{c_b['id']}/gstins", headers=admin_hdr, json={"gstin": g_b_dl}).json()
    assert ga1["state_code"] == "27" and ga2["state_code"] == "29"

    # Assign Preparer & Reviewer ONLY to Client A (testing strict client isolation vs Client B)
    users = client.get("/api/v1/users", headers=admin_hdr).json()
    prep_id = next(u["id"] for u in users if u["email"] == "preparer@gstaudit.in")
    rev_id = next(u["id"] for u in users if u["email"] == "reviewer@gstaudit.in")

    assert client.put(f"/api/v1/users/{prep_id}/clients", headers=admin_hdr, json=[{"client_id": c_a["id"], "can_edit": True, "can_review": False}]).status_code == 200
    assert client.put(f"/api/v1/users/{rev_id}/clients", headers=admin_hdr, json=[{"client_id": c_a["id"], "can_edit": True, "can_review": True}]).status_code == 200

    # Isolation checks: Preparer & Reviewer cannot access Client B
    assert client.get(f"/api/v1/clients/{c_b['id']}", headers=prep_hdr).status_code == 403
    assert client.get(f"/api/v1/uploads?client_id={c_b['id']}", headers=rev_hdr).status_code == 403
    assert client.post(
        "/api/v1/reconciliation/runs",
        headers=prep_hdr,
        json={"client_id": c_b["id"], "gstin_id": gb1["id"], "tax_period": "042025", "run_type": "FULL"},
    ).status_code == 403

    # 2. Invalid uploads: corrupt JSON, unsupported extension, GSTIN mismatch, tax period mismatch
    bad_ext = client.post(
        "/api/v1/uploads",
        headers=prep_hdr,
        data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "GSTR1", "tax_period": "042025"},
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    corrupt_json = client.post(
        "/api/v1/uploads",
        headers=prep_hdr,
        data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "GSTR1", "tax_period": "042025"},
        files={"file": ("corrupt.json", b"{not-valid-json", "application/json")},
    )
    assert corrupt_json.status_code == 200
    assert corrupt_json.json()[0]["status"] == "FAILED"

    wrong_gstin = client.post(
        "/api/v1/uploads",
        headers=prep_hdr,
        data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "GSTR1", "tax_period": "042025"},
        files={"file": ("wrong_gstin.json", json.dumps({"gstin": g_b_dl, "fp": "042025", "b2b": []}).encode(), "application/json")},
    )
    assert wrong_gstin.json()[0]["status"] == "FAILED"
    assert "GSTIN mismatch" in wrong_gstin.json()[0]["validation_errors_json"][0]

    wrong_period = client.post(
        "/api/v1/uploads",
        headers=prep_hdr,
        data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "GSTR1", "tax_period": "042025"},
        files={"file": ("wrong_fp.json", json.dumps({"gstin": g_a_mh, "fp": "052025", "b2b": []}).encode(), "application/json")},
    )
    assert wrong_period.json()[0]["status"] == "FAILED"
    assert "Tax period mismatch" in wrong_period.json()[0]["validation_errors_json"][0]

    # 3. Valid GSTR-1 + GSTR-3B + GSTR-2B + Purchase Register (Period 042025)
    sup_1 = gstin("27AAACS1111C1Z")
    sup_2 = gstin("29BBBCB2222D1Z")
    sup_3 = gstin("27CCCCD3333E1Z")

    gstr1_04 = {
        "gstin": g_a_mh,
        "fp": "042025",
        "b2b": [
            {
                "ctin": sup_1,
                "cname": "Vendor One",
                "inv": [
                    {"inum": "INV/001", "idt": "05-04-2025", "pos": "27", "rchrg": "N", "itms": [{"itm_det": {"txval": 100000, "iamt": 0, "camt": 9000, "samt": 9000, "csamt": 0}}]},
                ],
            }
        ],
        "b2ba": [
            {
                "ctin": sup_1,
                "inv": [
                    # Prior-FY amendment reported in 042025 -> should flow to GSTR-9 Tables 10-13 and NOT double-count current INV/001
                    {"inum": "INV/OLD/99", "oinum": "INV/OLD/99", "opd": "022025", "idt": "10-04-2025", "pos": "27", "rchrg": "N", "itms": [{"itm_det": {"txval": 10000, "iamt": 0, "camt": 900, "samt": 900, "csamt": 0}}]},
                ],
            }
        ],
        "cdnr": [
            {"ctin": sup_1, "nt": [{"nt_num": "CN-01", "nt_dt": "20-04-2025", "ntty": "C", "itms": [{"itm_det": {"txval": 5000, "iamt": 0, "camt": 450, "samt": 450, "csamt": 0}}]}]}
        ],
        "exp": [
            {"inv": [{"inum": "EXP-01", "idt": "15-04-2025", "itms": [{"itm_det": {"txval": 50000, "iamt": 9000, "camt": 0, "samt": 0, "csamt": 0}}]}]}
        ],
    }

    # GSTR-3B matches 3.1(b) exactly (50000, 9000) and has intentional difference on 3.1(a) (102000 vs 105000)
    gstr3b_04 = {
        "gstin": g_a_mh,
        "ret_period": "042025",
        "sup_details": {
            "osup_det": {"txval": 102000, "iamt": 0, "camt": 9180, "samt": 9180, "csamt": 0},
            "osup_zero": {"txval": 50000, "iamt": 9000, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nil_exmp": {"txval": 0, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
            "isup_rev": {"txval": 10000, "iamt": 1800, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nongst": {"txval": 0, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
        },
        "itc_elg": {
            "itc_avl": [{"ty": "OTH", "iamt": 20000, "camt": 10000, "samt": 10000, "csamt": 500}],
            "itc_rev": [{"ty": "RUL", "iamt": 500, "camt": 0, "samt": 0, "csamt": 0}],
            "itc_net": {"iamt": 19500, "camt": 10000, "samt": 10000, "csamt": 500},
        },
    }

    # GSTR-2B covering:
    # - Exact match (S1/001)
    # - Tolerance match (S1/002: diff 0.50 within 1.00 tolerance, date +1d)
    # - Value mismatch (S1/003: taxable 20000 vs 22000)
    # - IGST diff (S2/004: taxable 10000 eq, IGST 1800 vs 1200)
    # - CGST diff (S1/005: taxable 10000 eq, CGST 900 vs 600)
    # - SGST diff (S1/006: taxable 10000 eq, SGST 900 vs 600)
    # - Cess diff (S1/007: taxable 10000 eq, Cess 500 vs 200)
    # - Credit note match (CN/S1/01)
    # - Probable match (S2/PROB-999 vs S2/PROB-998 same GSTIN & taxable)
    # - Duplicate in 2B (S1/DUP2B repeated twice)
    # - Missing in Books (S3/ONLY2B)
    gstr2b_04 = {
        "data": {
            "gstin": g_a_mh,
            "rtnprd": "042025",
            "docdata": {
                "b2b": [
                    {
                        "ctin": sup_1,
                        "trdnm": "Sup One",
                        "inv": [
                            {"inum": "S1/001", "dt": "02-04-2025", "txval": 10000, "igst": 0, "cgst": 900, "sgst": 900, "cess": 0, "itcavl": "Y"},
                            {"inum": "S1/002", "dt": "03-04-2025", "txval": 10000, "igst": 0, "cgst": 900, "sgst": 900, "cess": 0, "itcavl": "Y"},
                            {"inum": "S1/003", "dt": "04-04-2025", "txval": 20000, "igst": 0, "cgst": 1800, "sgst": 1800, "cess": 0, "itcavl": "Y"},
                            {"inum": "S1/005", "dt": "05-04-2025", "txval": 10000, "igst": 0, "cgst": 900, "sgst": 900, "cess": 0, "itcavl": "Y"},
                            {"inum": "S1/006", "dt": "06-04-2025", "txval": 10000, "igst": 0, "cgst": 900, "sgst": 900, "cess": 0, "itcavl": "Y"},
                            {"inum": "S1/007", "dt": "07-04-2025", "txval": 10000, "igst": 0, "cgst": 900, "sgst": 900, "cess": 500, "itcavl": "Y"},
                            {"inum": "S1/DUP2B", "dt": "08-04-2025", "txval": 5000, "igst": 0, "cgst": 450, "sgst": 450, "cess": 0, "itcavl": "Y"},
                            {"inum": "S1/DUP2B", "dt": "08-04-2025", "txval": 5000, "igst": 0, "cgst": 450, "sgst": 450, "cess": 0, "itcavl": "Y"},
                        ],
                    },
                    {
                        "ctin": sup_2,
                        "trdnm": "Sup Two",
                        "inv": [
                            {"inum": "S2/004", "dt": "09-04-2025", "txval": 10000, "igst": 1800, "cgst": 0, "sgst": 0, "cess": 0, "itcavl": "Y"},
                            {"inum": "S2/PROB-999", "dt": "10-04-2025", "txval": 15000, "igst": 2700, "cgst": 0, "sgst": 0, "cess": 0, "itcavl": "Y"},
                        ],
                    },
                    {
                        "ctin": sup_3,
                        "trdnm": "Sup Three",
                        "inv": [
                            {"inum": "S3/ONLY2B", "dt": "11-04-2025", "txval": 40000, "igst": 0, "cgst": 3600, "sgst": 3600, "cess": 0, "itcavl": "Y"},
                        ],
                    },
                ],
                "cdnr": [
                    {"ctin": sup_1, "trdnm": "Sup One", "nt": [{"ntnum": "CN/S1/01", "dt": "15-04-2025", "typ": "C", "txval": 2000, "igst": 0, "cgst": 180, "sgst": 180, "cess": 0, "itcavl": "Y"}]}
                ],
            },
        }
    }

    pr_bytes = build_xlsx(
        ["Supplier GSTIN", "Supplier Name", "Invoice No", "Invoice Date", "Doc Type", "Supply Category", "ITC Eligibility", "Payment Status", "Taxable Value", "IGST", "CGST", "SGST", "Cess"],
        [
            [sup_1, "Sup One", "S1-001", "02-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 10000, 0, 900, 900, 0],  # Exact (normalized inv no)
            [sup_1, "Sup One", "S1/002", "04-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 10000.50, 0, 900, 900, 0],  # Tolerance match
            [sup_1, "Sup One", "S1/003", "04-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 22000, 0, 1800, 1800, 0],  # Value mismatch
            [sup_2, "Sup Two", "S2/004", "09-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 10000, 1200, 0, 0, 0],  # IGST mismatch
            [sup_1, "Sup One", "S1/005", "05-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 10000, 0, 600, 900, 0],  # CGST mismatch
            [sup_1, "Sup One", "S1/006", "06-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 10000, 0, 900, 600, 0],  # SGST mismatch
            [sup_1, "Sup One", "S1/007", "07-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 10000, 0, 900, 900, 200],  # Cess mismatch
            [sup_1, "Sup One", "CN/S1/01", "15-04-2025", "CR", "INPUT", "ELIGIBLE", "PAID", -2000, 0, -180, -180, 0],  # Credit note match
            [sup_2, "Sup Two", "S2/PROB-998", "10-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 15000, 2700, 0, 0, 0],  # Probable match
            [sup_3, "Sup Three", "S3/ONLYPR", "12-04-2025", "INV", "CAPITAL_GOODS", "ELIGIBLE", "UNPAID", 60000, 0, 5400, 5400, 0],  # Missing in 2B
            # Overdue >180 days unpaid invoice for Rule 37 check (invoice date 01-09-2024 vs period end 30-04-2025 = 241 days)
            [sup_3, "Sup Three", "S3/OLDUNPAID", "01-09-2024", "INV", "INPUT_SERVICE", "BLOCKED", "UNPAID", 12000, 2160, 0, 0, 0],
        ],
    )

    # Test ZIP upload containing GSTR-1 & GSTR-3B JSON
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("gstr1_042025.json", json.dumps(gstr1_04))
        zf.writestr("gstr3b_042025.json", json.dumps(gstr3b_04))
    z_res = client.post(
        "/api/v1/uploads",
        headers=prep_hdr,
        data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "GSTR1", "tax_period": "042025"},
        files={"file": ("portal_bundle.zip", zbuf.getvalue(), "application/zip")},
    )
    assert z_res.status_code == 200, z_res.text
    assert len(z_res.json()) == 3  # ZIP + GSTR1 + GSTR3B

    # Upload GSTR-2B JSON & Purchase Register XLSX
    r2b_res = client.post(
        "/api/v1/uploads",
        headers=prep_hdr,
        data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "GSTR2B", "tax_period": "042025"},
        files={"file": ("gstr2b_042025.json", json.dumps(gstr2b_04).encode(), "application/json")},
    )
    assert r2b_res.status_code == 200 and r2b_res.json()[0]["status"] == "PARSED"

    # Duplicate upload detection on identical GSTR-2B file
    dup_res = client.post(
        "/api/v1/uploads",
        headers=prep_hdr,
        data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "GSTR2B", "tax_period": "042025"},
        files={"file": ("gstr2b_042025.json", json.dumps(gstr2b_04).encode(), "application/json")},
    )
    assert dup_res.json()[0]["status"] == "DUPLICATE"

    pr_res = client.post(
        "/api/v1/uploads",
        headers=prep_hdr,
        data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "PURCHASE_REGISTER", "tax_period": "042025"},
        files={"file": ("pr_042025.xlsx", pr_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert pr_res.status_code == 200 and pr_res.json()[0]["status"] == "PARSED"

    # Second period (052025) & second GSTIN (ga2) uploads for multi-period & multi-GSTIN coverage
    gstr1_05 = {"gstin": g_a_mh, "fp": "052025", "b2cs": [{"pos": "27", "txval": 25000, "iamt": 0, "camt": 2250, "samt": 2250, "csamt": 0}]}
    gstr3b_05 = {"gstin": g_a_mh, "ret_period": "052025", "sup_details": {"osup_det": {"txval": 25000, "iamt": 0, "camt": 2250, "samt": 2250, "csamt": 0}}}
    assert client.post("/api/v1/uploads", headers=prep_hdr, data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "GSTR1", "tax_period": "052025"}, files={"file": ("r1_05.json", json.dumps(gstr1_05).encode(), "application/json")}).json()[0]["status"] == "PARSED"
    assert client.post("/api/v1/uploads", headers=prep_hdr, data={"client_id": c_a["id"], "gstin_id": ga1["id"], "return_type": "GSTR3B", "tax_period": "052025"}, files={"file": ("3b_05.json", json.dumps(gstr3b_05).encode(), "application/json")}).json()[0]["status"] == "PARSED"
    assert client.post("/api/v1/uploads", headers=prep_hdr, data={"client_id": c_a["id"], "gstin_id": ga2["id"], "return_type": "GSTR1", "tax_period": "042025"}, files={"file": ("r1_ka.json", json.dumps({"gstin": g_a_ka, "fp": "042025", "b2cs": [{"pos": "29", "txval": 10000, "iamt": 0, "camt": 900, "samt": 900, "csamt": 0}]}).encode(), "application/json")}).json()[0]["status"] == "PARSED"

    # 4. Run FULL Reconciliation for 042025 with Rule 42 turnover parameters
    run_res = client.post(
        "/api/v1/reconciliation/runs",
        headers=prep_hdr,
        json={
            "client_id": c_a["id"],
            "gstin_id": ga1["id"],
            "tax_period": "042025",
            "financial_year": "2025-26",
            "run_type": "FULL",
            "itc_params": {"exempt_turnover": "100000", "total_turnover": "1000000"},
        },
    )
    assert run_res.status_code == 200, run_res.text
    run1 = run_res.json()
    assert run1["run_number"] == 1

    # Verify GSTR-1 vs 3B
    r1v3b = client.get(f"/api/v1/reconciliation/runs/{run1['id']}/gstr1-vs-3b", headers=prep_hdr).json()
    by_key = {x["comparison_key"]: x for x in r1v3b["items"]}
    assert by_key["OUTWARD_ZERO_RATED"]["status"] == "MATCHED"
    assert by_key["OUTWARD_TAXABLE"]["status"] == "MISMATCHED"
    assert Decimal(by_key["OUTWARD_TAXABLE"]["diff_taxable"]) == Decimal("3000.00")  # (100k + 10k amend - 5k CN) - 102k = 3000
    assert by_key["INWARD_RCM"]["status"] == "INFO_ONLY"

    # Verify GSTR-2B vs PR matches & individual tax component differences
    m2b = client.get(f"/api/v1/reconciliation/runs/{run1['id']}/gstr2b-vs-pr?page_size=100", headers=prep_hdr).json()
    statuses_by_inv = {(x["invoice_number_2b"] or x["invoice_number_pr"]): x for x in m2b["items"]}
    assert statuses_by_inv["S1/001"]["match_status"] == "EXACT"
    assert statuses_by_inv["S1/002"]["match_status"] == "TOLERANCE_MATCH"
    assert statuses_by_inv["S1/003"]["match_status"] == "VALUE_MISMATCH"
    assert statuses_by_inv["S2/004"]["match_status"] == "TAX_MISMATCH" and Decimal(statuses_by_inv["S2/004"]["diff_igst"]) == Decimal("600.00")
    assert statuses_by_inv["S1/005"]["match_status"] == "TAX_MISMATCH" and Decimal(statuses_by_inv["S1/005"]["diff_cgst"]) == Decimal("300.00")
    assert statuses_by_inv["S1/006"]["match_status"] == "TAX_MISMATCH" and Decimal(statuses_by_inv["S1/006"]["diff_sgst"]) == Decimal("300.00")
    assert statuses_by_inv["S1/007"]["match_status"] == "TAX_MISMATCH" and Decimal(statuses_by_inv["S1/007"]["diff_cess"]) == Decimal("300.00")
    assert statuses_by_inv["CN/S1/01"]["match_status"] == "EXACT"
    assert statuses_by_inv["S2/PROB-999"]["match_status"] == "PROBABLE"
    assert statuses_by_inv["S1/DUP2B"]["match_status"] == "DUPLICATE"
    assert statuses_by_inv["S3/ONLY2B"]["match_status"] == "MISSING_IN_BOOKS"
    assert statuses_by_inv["S3/ONLYPR"]["match_status"] == "MISSING_IN_2B"

    # Verify ITC Reconciliation + Rule 37, Rule 42, Rule 43
    itc_data = client.get(f"/api/v1/reconciliation/runs/{run1['id']}/itc", headers=prep_hdr).json()
    itc_by_cls = {x["classification"]: x for x in itc_data["items"]}
    assert itc_by_cls["RULE_37"]["calculation"]["overdue_invoice_count"] == 1
    assert Decimal(itc_by_cls["RULE_42"]["calculation"]["D1_exempt_reversal"]) > Decimal("0")
    assert Decimal(itc_by_cls["RULE_43"]["calculation"]["Te_monthly_reversal_required"]) > Decimal("0")

    # Verify GSTR-9 Annual Workings (should include 042025 + 052025 + prior-FY Tables 10-13)
    g9 = client.get(f"/api/v1/reconciliation/runs/{run1['id']}/gstr9", headers=prep_hdr).json()
    g9_by_tbl = {x["gstr9_table"]: x for x in g9["items"]}
    assert Decimal(g9_by_tbl["Table 4"]["taxable_value"]) == Decimal("170000.00")  # (100k - 5k + 50k) in Apr + 25k in May
    assert Decimal(g9_by_tbl["Tables 10-13"]["taxable_value"]) == Decimal("10000.00")  # opd 022025 falls outside FY 2025-26

    # 5. Permissions & Exception Workflow + History Run Comparison
    excs = client.get(f"/api/v1/exceptions?client_id={c_a['id']}&run_id={run1['id']}", headers=prep_hdr).json()
    assert excs["total"] > 0
    exc_id = excs["items"][0]["id"]

    # Preparer can move to IN_REVIEW, but CANNOT ACCEPT/RESOLVE
    assert client.patch(f"/api/v1/exceptions/{exc_id}", headers=prep_hdr, json={"status": "IN_REVIEW", "comment": "Checked"}).status_code == 200
    assert client.patch(f"/api/v1/exceptions/{exc_id}", headers=prep_hdr, json={"status": "RESOLVED"}).status_code == 403

    # Reviewer CAN accept/resolve & sign off run
    assert client.patch(f"/api/v1/exceptions/{exc_id}", headers=rev_hdr, json={"status": "RESOLVED", "comment": "Verified with vendor ledger"}).status_code == 200
    assert client.post(f"/api/v1/reconciliation/runs/{run1['id']}/sign-off", headers=prep_hdr).status_code == 403
    assert client.post(f"/api/v1/reconciliation/runs/{run1['id']}/sign-off", headers=rev_hdr).status_code == 200

    # Trigger Run #2 with relaxed tolerance (2.00) -> verify non-overwriting history + run comparison
    run2 = client.post(
        "/api/v1/reconciliation/runs",
        headers=prep_hdr,
        json={"client_id": c_a["id"], "gstin_id": ga1["id"], "tax_period": "042025", "run_type": "FULL", "tolerance_overrides": {"taxable_abs_tolerance": "2.00"}},
    ).json()
    assert run2["run_number"] == 2
    comp = client.get(f"/api/v1/reconciliation/runs/compare?run_a_id={run1['id']}&run_b_id={run2['id']}", headers=prep_hdr).json()
    assert comp["run_a_number"] == 1 and comp["run_b_number"] == 2

    # 6. Excel & PDF Exports
    xl_res = client.get(f"/api/v1/reports/runs/{run1['id']}/excel", headers=prep_hdr)
    assert xl_res.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xl_res.content))
    assert "Executive Summary" in wb.sheetnames
    assert "Exception Register" in wb.sheetnames
    assert "GSTR-9 Workings" in wb.sheetnames

    pdf_res = client.get(f"/api/v1/reports/runs/{run1['id']}/pdf", headers=prep_hdr)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")

    # 7. Dashboard summary works
    dash = client.get(f"/api/v1/dashboard/summary?client_id={c_a['id']}", headers=prep_hdr)
    assert dash.status_code == 200
    assert dash.json()["gstins_count"] == 2


def test_self_registration_and_isolation(client):
    my_gstin = gstin("37AAACS9999B1Z")

    # Invalid GSTIN checksum rejected cleanly
    bad_reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Bad Checksum",
            "email": "bad@firm.in",
            "password": "Password@123",
            "gstin": "37AAACS9999B1Z0",
        },
    )
    assert bad_reg.status_code == 400

    # Valid registration with business name + GSTIN
    reg1 = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Kiran Rao",
            "email": "kiran@firm.in",
            "password": "Password@123",
            "legal_name": "Kiran Agro Exports Pvt Ltd",
            "gstin": my_gstin,
            "default_fy": "2026-27",
        },
    )
    assert reg1.status_code == 201, reg1.text
    body1 = reg1.json()
    assert body1["user"]["role"] == "preparer"
    hdr1 = {"Authorization": f"Bearer {body1['access_token']}"}

    # Registered user gets their own isolated client + GSTIN
    clients1 = client.get("/api/v1/clients", headers=hdr1).json()
    assert len(clients1) == 1
    assert clients1[0]["legal_name"] == "Kiran Agro Exports Pvt Ltd"
    assert clients1[0]["pan"] == "AAACS9999B"
    assert clients1[0]["gstins"][0]["gstin"] == my_gstin

    # Duplicate email and duplicate GSTIN rejected
    dup_email = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Dup", "email": "kiran@firm.in", "password": "Password@123"},
    )
    assert dup_email.status_code == 400

    dup_gstin = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Dup G", "email": "other@firm.in", "password": "Password@123", "gstin": my_gstin},
    )
    assert dup_gstin.status_code == 400

    # Second registered user is strictly isolated from User 1 & admin routes
    reg2 = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Anita Das", "email": "anita@firm.in", "password": "Password@123"},
    )
    assert reg2.status_code == 201
    hdr2 = {"Authorization": f"Bearer {reg2.json()['access_token']}"}
    assert client.get("/api/v1/clients", headers=hdr2).json() == []
    assert client.get(f"/api/v1/clients/{clients1[0]['id']}", headers=hdr2).status_code == 403
    assert client.post(
        "/api/v1/users",
        headers=hdr2,
        json={"email": "x@firm.in", "full_name": "X", "password": "Password@123", "role": "admin"},
    ).status_code == 403

    # Sign in with newly registered account
    login_res = client.post("/api/v1/auth/login", json={"email": "kiran@firm.in", "password": "Password@123"})
    assert login_res.status_code == 200
    assert login_res.json()["user"]["email"] == "kiran@firm.in"


def test_purchase_register_excel_native_dates_json_safe(client, db_session):
    from app.models.uploads import RawFilePayload

    my_gstin = gstin("27AAACP8888C1Z")
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Excel Tester",
            "email": "excel_dates@firm.in",
            "password": "Password@123",
            "legal_name": "Excel Dates Co",
            "gstin": my_gstin,
            "default_fy": "2025-26",
        },
    )
    assert reg.status_code == 201
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    cid = client.get("/api/v1/clients", headers=hdr).json()[0]["id"]
    gid = client.get("/api/v1/clients", headers=hdr).json()[0]["gstins"][0]["id"]

    xlsx_bytes = build_xlsx(
        ["Supplier GSTIN", "Supplier Name", "Invoice No", "Invoice Date", "Voucher No", "Taxable Value", "IGST", "CGST", "SGST", "Cess"],
        [
            [gstin("27AAACS1111C1Z"), "Vendor X", "PR/001", datetime(2025, 4, 15, 10, 30), None, Decimal("10000.50"), 0, 900, 900, None],
            [gstin("29BBBCB2222D1Z"), None, "PR/002", date(2025, 4, 20), "VCH-2", 5000, 900, 0, 0, 0],
        ],
    )
    up = client.post(
        "/api/v1/uploads",
        headers=hdr,
        data={"client_id": cid, "gstin_id": gid, "return_type": "PURCHASE_REGISTER", "tax_period": "042025"},
        files={"file": ("pr_dates.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up.status_code == 200, up.text
    assert up.json()[0]["status"] == "PARSED"
    assert up.json()[0]["row_count"] == 2

    raw = db_session.query(RawFilePayload).filter(RawFilePayload.uploaded_file_id == up.json()[0]["id"]).first()
    assert raw is not None
    # Verify PostgreSQL/psycopg strict JSON serialization succeeds without TypeError or NaN
    dumped = json.dumps(raw.raw_json, allow_nan=False)
    assert "2025-04-15T10:30:00" in dumped


def test_tally_purchase_register_with_banner_and_multisheet(client):
    my_gstin = gstin("36AAACN2184K1Z")
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Tally Tester",
            "email": "tally@firm.in",
            "password": "Password@123",
            "legal_name": "Shivtara Grain Milling Pvt Ltd",
            "gstin": my_gstin,
            "default_fy": "2026-27",
        },
    )
    assert reg.status_code == 201
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    cid = client.get("/api/v1/clients", headers=hdr).json()[0]["id"]
    gid = client.get("/api/v1/clients", headers=hdr).json()[0]["gstins"][0]["id"]

    wb = openpyxl.Workbook()
    ws_p = wb.active
    ws_p.title = "Purchase"
    # Tally banner rows (rows 1..9)
    ws_p.append(["Shivtara Grain Milling Pvt Ltd"])
    ws_p.append(["64 Phase IV, IDA Patancheru"])
    ws_p.append(["GST - " + my_gstin])
    ws_p.append(["Purchase Register"])
    ws_p.append(["1-Apr-26 to 30-Sep-26"])
    # Real Tally header on row 6 (with duplicate LED HSN/GST % columns)
    ws_p.append([
        "Date", "Particulars", "Supplier", "Voucher Type", "Voucher No.",
        "Supplier Invoice No.", "Supplier Invoice Date", "GSTIN/UIN",
        "Value", "Gross Total", "LED HSN", "GST %",
        "Input Tax Credit CGST", "LED HSN", "GST %",
        "Input Tax Credit SGST", "Input Tax Credit IGST - Eligible",
    ])
    ws_p.append([
        datetime(2026, 4, 1), "MILL SUPPLIER", "MILL SUPPLIER", "Wheat Purchase", "HYD-P/26-27/1",
        "24/26-27", datetime(2026, 4, 1), gstin("36ABIPM9119K1Z"),
        393834, "459683.00 Cr", None, None,
        "35090.65 Dr", None, None,
        "35090.65 Dr", None,
    ])
    ws_p.append([
        datetime(2026, 5, 10), "INTERSTATE CO", "INTERSTATE CO", "Product Purchase", "HYD-P/26-27/2",
        160, None, gstin("27AQGPK8580K1Z"),
        10000, "11800.00 Cr", None, None,
        None, None, None,
        None, "1800.00 Dr",
    ])
    # Blank invoice / summary row should be skipped gracefully
    ws_p.append([None, "Grand Total", None, None, None, None, None, None, 403834, None])

    # Secondary Copy-P sheet should be skipped once primary Purchase is parsed
    ws_cp = wb.create_sheet("Copy-P")
    ws_cp.append(["Shivtara Grain Milling Pvt Ltd"])
    ws_cp.append(["Date", "Supplier", "Supplier Invoice No.", "GSTIN/UIN", "Value"])
    ws_cp.append([datetime(2026, 4, 1), "MILL SUPPLIER", "24/26-27", gstin("36ABIPM9119K1Z"), 393834])

    # Embedded GSTR-2B sheet should be skipped in Purchase Register upload
    ws_2b = wb.create_sheet("B2B")
    ws_2b.append(["Goods and Services Tax  - GSTR-2B"])
    ws_2b.append(["GSTIN of supplier", "Trade/Legal name", "Invoice number", "Taxable Value (₹)"])
    ws_2b.append([gstin("36ABIPM9119K1Z"), "MILL SUPPLIER", "24/26-27", 393834])

    # Scratch sheet without required headers should not fail the upload
    ws_s5 = wb.create_sheet("Sheet5")
    ws_s5.append(["24/26-27"])

    buf = io.BytesIO()
    wb.save(buf)

    up = client.post(
        "/api/v1/uploads",
        headers=hdr,
        data={"client_id": cid, "gstin_id": gid, "return_type": "PURCHASE_REGISTER", "tax_period": "042026"},
        files={"file": ("Purchase Register apr-sep.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up.status_code == 200, up.text
    res = up.json()[0]
    assert res["status"] == "PARSED", res
    assert res["row_count"] == 2  # Only primary Purchase rows, not Copy-P or B2B

    # Reconcile against matching GSTR-2B to confirm numeric inv '160' & '35090.65 Dr' CGST/SGST matched
    r2b = {
        "data": {
            "gstin": my_gstin,
            "rtnprd": "042026",
            "docdata": {
                "b2b": [
                    {
                        "ctin": gstin("36ABIPM9119K1Z"),
                        "trdnm": "MILL SUPPLIER",
                        "inv": [{"inum": "24/26-27", "dt": "01-04-2026", "txval": 393834, "igst": 0, "cgst": 35090.65, "sgst": 35090.65, "cess": 0, "itcavl": "Y"}],
                    },
                    {
                        "ctin": gstin("27AQGPK8580K1Z"),
                        "trdnm": "INTERSTATE CO",
                        "inv": [{"inum": "160", "dt": "10-05-2026", "txval": 10000, "igst": 1800, "cgst": 0, "sgst": 0, "cess": 0, "itcavl": "Y"}],
                    },
                ]
            },
        }
    }
    up2b = client.post(
        "/api/v1/uploads",
        headers=hdr,
        data={"client_id": cid, "gstin_id": gid, "return_type": "GSTR2B", "tax_period": "042026"},
        files={"file": ("gstr2b_042026.json", json.dumps(r2b).encode(), "application/json")},
    )
    assert up2b.status_code == 200 and up2b.json()[0]["status"] == "PARSED"

    run = client.post(
        "/api/v1/reconciliation/runs",
        headers=hdr,
        json={"client_id": cid, "gstin_id": gid, "tax_period": "042026", "run_type": "GSTR2B_VS_PR"},
    )
    assert run.status_code == 200, run.text
    m2b = client.get(f"/api/v1/reconciliation/runs/{run.json()['id']}/gstr2b-vs-pr", headers=hdr).json()
    assert all(x["match_status"] == "EXACT" for x in m2b["items"]), m2b["items"]


def test_multi_period_purchase_upload_and_batch_reconciliation(client):
    my_gstin = gstin("36AAACM7777E1Z")
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Multi Month User",
            "email": "multimonth@firm.in",
            "password": "Password@123",
            "legal_name": "Multi Month Co",
            "gstin": my_gstin,
            "default_fy": "2026-27",
        },
    )
    assert reg.status_code == 201
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    cid = client.get("/api/v1/clients", headers=hdr).json()[0]["id"]
    gid = client.get("/api/v1/clients", headers=hdr).json()[0]["gstins"][0]["id"]

    sup = gstin("27AAACS1111C1Z")
    pr_multi = build_xlsx(
        ["Supplier GSTIN", "Supplier Name", "Invoice No", "Invoice Date", "Taxable Value", "IGST", "CGST", "SGST", "Cess"],
        [
            [sup, "Sup Apr", "APR-01", datetime(2026, 4, 12), 10000, 1800, 0, 0, 0],
            [sup, "Sup May", "MAY-01", datetime(2026, 5, 18), 20000, 3600, 0, 0, 0],
            [sup, "Sup Sep", "SEP-01", datetime(2026, 9, 25), 30000, 5400, 0, 0, 0],
        ],
    )
    up_pr = client.post(
        "/api/v1/uploads",
        headers=hdr,
        data={
            "client_id": cid,
            "gstin_id": gid,
            "return_type": "PURCHASE_REGISTER",
            "tax_period": "042026",
            "tax_periods": "042026,052026,062026,072026,082026,092026",
        },
        files={"file": ("pr_apr_sep.xlsx", pr_multi, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_pr.status_code == 200, up_pr.text
    created_pr = up_pr.json()
    assert {f["tax_period"]: f["row_count"] for f in created_pr} == {"042026": 1, "052026": 1, "092026": 1}

    # Multi-month ZIP of GSTR-2B JSONs for Apr and May
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("gstr2b_042026.json", json.dumps({
            "data": {"gstin": my_gstin, "rtnprd": "042026", "docdata": {"b2b": [{"ctin": sup, "trdnm": "Sup Apr", "inv": [{"inum": "APR-01", "dt": "12-04-2026", "txval": 10000, "igst": 1800, "cgst": 0, "sgst": 0, "cess": 0, "itcavl": "Y"}]}]}}
        }))
        zf.writestr("gstr2b_052026.json", json.dumps({
            "data": {"gstin": my_gstin, "rtnprd": "052026", "docdata": {"b2b": [{"ctin": sup, "trdnm": "Sup May", "inv": [{"inum": "MAY-01", "dt": "18-05-2026", "txval": 20000, "igst": 3600, "cgst": 0, "sgst": 0, "cess": 0, "itcavl": "Y"}]}]}}
        }))

    up_2b = client.post(
        "/api/v1/uploads",
        headers=hdr,
        data={
            "client_id": cid,
            "gstin_id": gid,
            "return_type": "GSTR2B",
            "tax_period": "042026",
            "tax_periods": "042026,052026,062026",
        },
        files={"file": ("2b_multi.zip", zbuf.getvalue(), "application/zip")},
    )
    assert up_2b.status_code == 200, up_2b.text
    parsed_2b = [f for f in up_2b.json() if f["file_format"] != "ZIP"]
    assert {f["tax_period"] for f in parsed_2b} == {"042026", "052026"}

    # Batch reconciliation across Apr & May
    batch = client.post(
        "/api/v1/reconciliation/runs/batch",
        headers=hdr,
        json={
            "client_id": cid,
            "gstin_id": gid,
            "tax_periods": ["042026", "052026"],
            "financial_year": "2026-27",
            "run_type": "GSTR2B_VS_PR",
        },
    )
    assert batch.status_code == 200, batch.text
    runs = batch.json()["runs"]
    assert [r["tax_period"] for r in runs] == ["042026", "052026"]
    for r in runs:
        m = client.get(f"/api/v1/reconciliation/runs/{r['id']}/gstr2b-vs-pr", headers=hdr).json()
        assert len(m["items"]) == 1 and m["items"][0]["match_status"] == "EXACT"

    dash = client.get(f"/api/v1/dashboard/summary?client_id={cid}&tax_period=042026,052026", headers=hdr)
    assert dash.status_code == 200
    assert dash.json()["runs_count"] == 2 and dash.json()["matched_count"] == 2
