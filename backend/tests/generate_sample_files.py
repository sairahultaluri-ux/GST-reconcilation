"""Generates sample GST portal & Purchase Register test files in ../sample_data/ for manual UI testing."""
import json
from pathlib import Path
import sys
import zipfile
import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.seeds.bootstrap import make_valid_gstin

OUT_DIR = Path(__file__).resolve().parents[2] / "sample_data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main():
    client_gstin = make_valid_gstin("27AABCS8899M1Z")
    sup1 = make_valid_gstin("27AAACS1111A1Z")
    sup2 = make_valid_gstin("29BBBCS2222B1Z")

    # 1. GSTR-1 JSON
    g1 = {
        "gstin": client_gstin,
        "fp": "042025",
        "b2b": [
            {
                "ctin": sup1,
                "inv": [
                    {"inum": "S/25-26/001", "idt": "05-04-2025", "pos": "27", "rchrg": "N", "itms": [{"itm_det": {"txval": 200000, "iamt": 0, "camt": 18000, "samt": 18000, "csamt": 0}}]}
                ],
            }
        ],
        "b2cs": [{"pos": "27", "txval": 50000, "iamt": 0, "camt": 4500, "samt": 4500, "csamt": 0}],
        "b2ba": [
            {
                "ctin": sup1,
                "inv": [
                    {"inum": "S/24-25/900", "idt": "15-03-2025", "oinum": "S/24-25/900", "oidt": "15-03-2025", "orig_period": "032025", "pos": "27", "rchrg": "N", "itms": [{"itm_det": {"txval": 10000, "iamt": 0, "camt": 900, "samt": 900, "csamt": 0}}]}
                ],
            }
        ],
        "nil": {"inv": [{"nil_amt": 15000, "expt_amt": 5000, "ngsup_amt": 2000}]},
    }
    (OUT_DIR / "sample_gstr1_042025.json").write_text(json.dumps(g1, indent=2), encoding="utf-8")

    # 2. GSTR-3B ZIP containing JSON
    g3b = {
        "gstin": client_gstin,
        "ret_period": "042025",
        "sup_details": {
            "osup_det": {"txval": 260000, "iamt": 0, "camt": 23400, "samt": 23400, "csamt": 0},
            "osup_zero": {"txval": 0, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nil_exmp": {"txval": 20000, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
            "isup_rev": {"txval": 10000, "iamt": 1800, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nongst": {"txval": 2000, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
        },
        "itc_elg": {"itc_avl": [{"ty": "OTH", "iamt": 5400, "camt": 4500, "samt": 4500, "csamt": 0}]},
    }
    with zipfile.ZipFile(OUT_DIR / "sample_gstr3b_042025.zip", "w") as zf:
        zf.writestr("gstr3b_042025.json", json.dumps(g3b, indent=2))

    # 3. GSTR-2B Excel
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "B2B"
    ws.append(["return_table", "doc_type", "supplier_gstin", "supplier_name", "invoice_number", "invoice_date", "taxable_value", "igst", "cgst", "sgst", "cess", "itc_availability_portal"])
    ws.append(["B2B", "INV", sup1, "Bharat Alloys", "BA/001", "05-04-2025", 50000, 0, 4500, 4500, 0, "Y"])
    ws.append(["B2B", "INV", sup2, "Delta Tech", "DT-200", "10-04-2025", 30000, 5400, 0, 0, 0, "Y"])
    ws.append(["B2B", "INV", sup2, "Delta Tech", "DT-205", "18-04-2025", 12000, 2160, 0, 0, 0, "Y"])
    wb.save(OUT_DIR / "sample_gstr2b_042025.xlsx")

    # 4. Purchase Register CSV
    pr_rows = [
        "voucher_number,doc_type,supplier_gstin,supplier_name,invoice_number,invoice_date,payment_status,taxable_value,igst,cgst,sgst,cess",
        f"PV-101,INV,{sup1},Bharat Alloys,BA001,05-04-2025,PAID,50000,0,4500,4500,0",
        f"PV-102,INV,{sup2},Delta Tech,DT-200,10-04-2025,UNPAID,31000,5580,0,0,0",
        f"PV-103,INV,{sup1},Bharat Alloys,BA/999,22-04-2025,UNPAID,8000,0,720,720,0",
    ]
    (OUT_DIR / "sample_purchase_register_042025.csv").write_text("\n".join(pr_rows), encoding="utf-8")

    (OUT_DIR / "EXPECTED_RESULTS.md").write_text(
        f"""# Sample Test Files & Expected Results

Use GSTIN `{client_gstin}` (PAN `AABCS8899M`, State `27 - Maharashtra`, FY `2025-26`, Period `042025`) when creating a client to upload these files.

## Expected Reconciliation Outcomes
- **GSTR-1 vs GSTR-3B**:
  - `OUTWARD_NIL_EXEMPT` & `OUTWARD_NON_GST`: `MATCHED`
  - `OUTWARD_TAXABLE`: Variance of Taxable `10,000` / Tax `1,800` is explained by prior-period amendment in GSTR-1 Table `9A` (`AMENDMENTS_PRIOR_PERIOD`, `INFO_ONLY`).
  - `RCM_SEPARATE_DISCLOSURE`: `INFO_ONLY` (3B 3.1(d) inward RCM never netted against GSTR-1 4B).
- **GSTR-2B vs Purchase Register**:
  - `BA/001` vs `BA001`: `EXACT_MATCH` (normalized invoice match)
  - `DT-200`: `VALUE_TAX_MISMATCH` (Taxable diff `-1,000`, IGST diff `-180`)
  - `DT-205`: `MISSING_IN_BOOKS`
  - `BA/999`: `MISSING_IN_2B`
""",
        encoding="utf-8",
    )
    print(f"Sample files written to {OUT_DIR}")


if __name__ == "__main__":
    main()
