from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.models.rules import GstRuleVersion, MappingProfile

DEFAULT_RULE_CONFIG = {
    "disclaimer": (
        "This application assists CA and audit teams in GST reconciliation and working preparation. "
        "It does not replace professional judgment, legal interpretation, or GST portal filing validation."
    ),
    "rounding": {
        "mode": "ROUND_HALF_UP",
        "decimal_places": 2,
    },
    "matching_tolerances": {
        "taxable_abs_tolerance": "1.00",
        "tax_abs_tolerance": "1.00",
        "pct_tolerance": "0.50",
        "date_tolerance_days": 3,
        "probable_amount_tolerance": "10.00",
        "strip_invoice_special_chars": True,
        "strip_invoice_leading_zeros": True,
    },
    "gstr1_to_3b_mappings": [
        {
            "key": "OUTWARD_TAXABLE",
            "label": "Outward Taxable Supplies (other than zero-rated, nil, exempt)",
            "gstr1_sections": ["B2B", "B2CL", "B2CS", "CDNR", "CDNUR", "B2BA", "CDNRA"],
            "gstr1_tables_display": "4A, 4B, 5, 7, 9B, 9A/9C (excl. Zero-Rated & RCM)",
            "gstr3b_table": "3.1(a)",
            "exclude_reverse_charge": True,
        },
        {
            "key": "OUTWARD_ZERO_RATED",
            "label": "Outward Taxable Supplies (Zero-Rated / Exports & SEZ)",
            "gstr1_sections": ["EXP", "EXPA"],
            "gstr1_tables_display": "6A, 6B, 6C, 9A(EXP)",
            "gstr3b_table": "3.1(b)",
            "exclude_reverse_charge": False,
        },
        {
            "key": "OUTWARD_NIL_EXEMPT",
            "label": "Other Outward Supplies (Nil Rated, Exempted)",
            "gstr1_sections": ["NIL_EXEMPT"],
            "gstr1_tables_display": "8 (Nil & Exempt)",
            "gstr3b_table": "3.1(c)",
            "exclude_reverse_charge": False,
        },
        {
            "key": "INWARD_RCM",
            "label": "Inward Supplies liable to Reverse Charge (Disclosure check only vs GSTR-1 RCM flags)",
            "gstr1_sections": ["RCM"],
            "gstr1_tables_display": "4B (Outward RCM flag — informational only; 3.1(d) comes from Inward RCM)",
            "gstr3b_table": "3.1(d)",
            "exclude_reverse_charge": False,
            "informational_only": True,
        },
        {
            "key": "NON_GST_OUTWARD",
            "label": "Non-GST Outward Supplies",
            "gstr1_sections": ["NON_GST"],
            "gstr1_tables_display": "8 (Non-GST)",
            "gstr3b_table": "3.1(e)",
            "exclude_reverse_charge": False,
        },
    ],
    "itc_rules": {
        "rule37_payment_days": 180,
        "rule42_d2_common_credit_pct": "5.00",
        "rule43_capital_goods_useful_life_months": 60,
        "blocked_credit_section_ref": "Section 17(5) CGST Act (Requires CA human review — never auto-determined from invoice presence)",
    },
    "gstr9_table_mappings": {
        "Table 4": "Outward supplies on which tax is payable (from GSTR-1 B2B/B2C/EXP/CDNR/Amendments)",
        "Table 5": "Outward supplies on which tax is not payable (Nil/Exempt/Non-GST/RCM outward)",
        "Table 6": "Details of ITC availed during the financial year (GSTR-3B 4A + Books classification)",
        "Table 7": "Details of ITC reversed and ineligible ITC (Rule 37, 42, 43, Sec 17(5), GSTR-3B 4B)",
        "Table 8": "Other ITC related information (GSTR-2B vs GSTR-3B comparison)",
        "Table 9": "Details of tax paid as declared in returns filed (GSTR-3B outward & RCM tax)",
        "Tables 10-13": "Particulars of transactions for the FY declared in returns of next FY (Amendments/CDNs referencing prior FY)",
    },
}

DEFAULT_PR_COLUMN_MAP = {
    "supplier_gstin": [
        "supplier_gstin", "gstin", "gstin_uin", "vendor_gstin",
        "gstin_of_supplier", "party_gstin", "supplier_gstin_uin", "gstin_no",
    ],
    "supplier_name": [
        "supplier_name", "vendor_name", "party_name", "legal_name",
        "trade_name", "trade_legal_name", "supplier", "particulars", "party",
    ],
    "invoice_number": [
        "invoice_number", "invoice_no", "supplier_invoice_no", "supplier_inv_no",
        "inv_no", "bill_no", "supplier_bill_no", "document_no", "doc_no",
    ],
    "invoice_date": [
        "invoice_date", "supplier_invoice_date", "supplier_inv_date",
        "inv_date", "bill_date", "document_date", "doc_date", "date",
    ],
    "voucher_no": ["voucher_no", "voucher_number", "vch_no"],
    "doc_type": ["doc_type", "document_type", "voucher_type", "vch_type", "type", "invoice_type"],
    "supply_category": ["supply_category", "category", "itc_type", "nature_of_supply"],
    "itc_eligibility_books": ["itc_eligibility_books", "itc_eligibility", "eligibility", "itc_status"],
    "payment_status": ["payment_status", "paid_status", "settlement_status"],
    "payment_due_date": ["payment_due_date", "due_date"],
    "taxable_value": [
        "taxable_value", "taxable_amt", "taxable_amount", "base_amount",
        "assessable_value", "value", "taxable_val", "basic_value",
    ],
    "igst": [
        "igst", "igst_amount", "integrated_tax", "input_tax_credit_igst_eligible",
        "input_tax_credit_igst", "input_igst", "igst_input",
    ],
    "cgst": [
        "cgst", "cgst_amount", "central_tax", "input_tax_credit_cgst_eligible",
        "input_tax_credit_cgst", "input_cgst", "cgst_input",
    ],
    "sgst": [
        "sgst", "sgst_amount", "state_tax", "utgst", "state_ut_tax",
        "input_tax_credit_sgst_eligible", "input_tax_credit_sgst", "input_sgst", "sgst_input",
    ],
    "cess": ["cess", "cess_amount", "input_tax_credit_cess"],
    "is_rcm": ["is_rcm", "reverse_charge", "rcm"],
}


def ensure_default_rules(db: Session) -> GstRuleVersion:
    existing = db.query(GstRuleVersion).filter(GstRuleVersion.is_active.is_(True)).first()
    if existing:
        return existing
    rule = GstRuleVersion(
        version_code="GST-RULES-FY2025-26-V1",
        name="Standard Indian GST Reconciliation Rules (FY 2024-25 / 2025-26)",
        effective_from=date(2024, 4, 1),
        effective_to=None,
        source_reference="CGST Act 2017 & CGST Rules 2017 (Rule 36(4), Rule 37, Rule 42, Rule 43, GSTR-1/2B/3B/9 Instructions)",
        description="Configurable rule set with effective dates, tolerance defaults, and return table mappings.",
        config_json=DEFAULT_RULE_CONFIG,
        is_active=True,
    )
    db.add(rule)
    db.flush()

    default_profile = MappingProfile(
        client_id=None,
        return_type="PURCHASE_REGISTER",
        name="Standard Tally / ERP Purchase Register Mapping",
        column_map_json=DEFAULT_PR_COLUMN_MAP,
        is_default=True,
    )
    db.add(default_profile)
    db.flush()
    return rule


def get_effective_rule(db: Session, as_of_date: Optional[date] = None) -> GstRuleVersion:
    target_date = as_of_date or date.today()
    rules = (
        db.query(GstRuleVersion)
        .filter(GstRuleVersion.is_active.is_(True), GstRuleVersion.effective_from <= target_date)
        .order_by(GstRuleVersion.effective_from.desc(), GstRuleVersion.id.desc())
        .all()
    )
    for r in rules:
        if r.effective_to is None or r.effective_to >= target_date:
            return r
    return ensure_default_rules(db)
