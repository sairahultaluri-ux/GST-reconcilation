"""Generate anonymized sample GSTN JSON, Purchase Register CSV/XLSX, and ZIP test files."""
import csv
import json
import zipfile
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent


def compute_gstin(prefix14: str) -> str:
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    factor = 2
    total = 0
    for ch in reversed(prefix14):
        d = factor * chars.index(ch)
        factor = 1 if factor == 2 else 2
        total += (d // 36) + (d % 36)
    return prefix14 + chars[(36 - (total % 36)) % 36]


def main():
    client_gstin = compute_gstin("27AABCU9603R1Z")
    sup1 = compute_gstin("27AAACS1205D1Z")
    sup2 = compute_gstin("29BBBCD4412E1Z")

    gstr1 = {
        "gstin": client_gstin,
        "fp": "042025",
        "b2b": [
            {
                "ctin": sup1,
                "cname": "Sample Buyer Ltd",
                "inv": [{"inum": "INV/25/001", "idt": "05-04-2025", "pos": "27", "rchrg": "N", "itms": [{"itm_det": {"txval": 100000, "iamt": 0, "camt": 9000, "samt": 9000, "csamt": 0}}]}],
            }
        ],
        "exp": [{"inv": [{"inum": "EXP/25/01", "idt": "12-04-2025", "itms": [{"itm_det": {"txval": 50000, "iamt": 9000, "camt": 0, "samt": 0, "csamt": 0}}]}]}],
        "cdnr": [{"ctin": sup1, "nt": [{"nt_num": "CN/25/01", "nt_dt": "20-04-2025", "ntty": "C", "itms": [{"itm_det": {"txval": 5000, "iamt": 0, "camt": 450, "samt": 450, "csamt": 0}}]}]}],
    }

    gstr3b = {
        "gstin": client_gstin,
        "ret_period": "042025",
        "sup_details": {
            "osup_det": {"txval": 92000, "iamt": 0, "camt": 8280, "samt": 8280, "csamt": 0},
            "osup_zero": {"txval": 50000, "iamt": 9000, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nil_exmp": {"txval": 0, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
            "isup_rev": {"txval": 10000, "iamt": 1800, "camt": 0, "samt": 0, "csamt": 0},
            "osup_nongst": {"txval": 0, "iamt": 0, "camt": 0, "samt": 0, "csamt": 0},
        },
        "itc_elg": {
            "itc_avl": [{"ty": "OTH", "iamt": 10800, "camt": 9000, "samt": 9000, "csamt": 0}],
            "itc_rev": [{"ty": "RUL", "iamt": 500, "camt": 0, "samt": 0, "csamt": 0}],
            "itc_net": {"iamt": 10300, "camt": 9000, "samt": 9000, "csamt": 0},
        },
    }

    gstr2b = {
        "data": {
            "gstin": client_gstin,
            "rtnprd": "042025",
            "docdata": {
                "b2b": [
                    {
                        "ctin": sup1,
                        "trdnm": "SteelCraft Suppliers",
                        "inv": [
                            {"inum": "SC/001", "dt": "04-04-2025", "txval": 100000, "igst": 0, "cgst": 9000, "sgst": 9000, "cess": 0, "itcavl": "Y"},
                            {"inum": "SC/002", "dt": "14-04-2025", "txval": 20000, "igst": 0, "cgst": 1800, "sgst": 1800, "cess": 0, "itcavl": "Y"},
                        ],
                    },
                    {
                        "ctin": sup2,
                        "trdnm": "Southern Freight",
                        "inv": [{"inum": "SF-889", "dt": "10-04-2025", "txval": 60000, "igst": 10800, "cgst": 0, "sgst": 0, "cess": 0, "itcavl": "Y"}],
                    },
                ]
            },
        }
    }

    (ROOT / f"gstr1_{client_gstin}_042025.json").write_text(json.dumps(gstr1, indent=2), encoding="utf-8")
    (ROOT / f"gstr3b_{client_gstin}_042025.json").write_text(json.dumps(gstr3b, indent=2), encoding="utf-8")
    (ROOT / f"gstr2b_{client_gstin}_042025.json").write_text(json.dumps(gstr2b, indent=2), encoding="utf-8")

    headers = ["Supplier GSTIN", "Supplier Name", "Invoice No", "Invoice Date", "Doc Type", "Supply Category", "ITC Eligibility", "Payment Status", "Taxable Value", "IGST", "CGST", "SGST", "Cess"]
    rows = [
        [sup1, "SteelCraft Suppliers", "SC/001", "04-04-2025", "INV", "INPUT", "ELIGIBLE", "PAID", 100000, 0, 9000, 9000, 0],
        [sup2, "Southern Freight", "SF/889", "10-04-2025", "INV", "INPUT_SERVICE", "ELIGIBLE", "PAID", 62000, 11160, 0, 0, 0],
    ]

    with open(ROOT / "purchase_register_042025.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "PurchaseRegister"
    ws.append(headers)
    for r in rows:
        ws.append(r)
    wb.save(ROOT / "purchase_register_042025.xlsx")

    with zipfile.ZipFile(ROOT / "sample_gst_bundle_042025.zip", "w") as zf:
        zf.writestr("gstr1_042025.json", json.dumps(gstr1))
        zf.writestr("gstr3b_042025.json", json.dumps(gstr3b))
        zf.writestr("gstr2b_042025.json", json.dumps(gstr2b))

    print(f"Generated sample fixtures for GSTIN {client_gstin}")


if __name__ == "__main__":
    main()
