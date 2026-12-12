"""Initial GST Reconciliation Platform Schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-05 00:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"])

    op.create_table(
        "clients",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("legal_name", sa.String(length=255), nullable=False),
        sa.Column("trade_name", sa.String(length=255), nullable=True),
        sa.Column("pan", sa.String(length=10), nullable=True),
        sa.Column("default_fy", sa.String(length=16), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_clients_legal_name", "clients", ["legal_name"])
    op.create_index("ix_clients_pan", "clients", ["pan"])

    op.create_table(
        "user_client_access",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("can_edit", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("can_review", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "client_id", name="uq_user_client"),
    )
    op.create_index("ix_user_client_access_user_id", "user_client_access", ["user_id"])
    op.create_index("ix_user_client_access_client_id", "user_client_access", ["client_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="SET NULL"), nullable=True),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("before_json", sa.JSON(), nullable=True),
        sa.Column("after_json", sa.JSON(), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_client_id", "audit_logs", ["client_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    op.create_table(
        "client_gstins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin", sa.String(length=15), nullable=False, unique=True),
        sa.Column("state_code", sa.String(length=2), nullable=False),
        sa.Column("state_name", sa.String(length=64), nullable=False),
        sa.Column("registration_type", sa.String(length=32), nullable=False),
        sa.Column("filing_frequency", sa.String(length=16), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_client_gstins_client_id", "client_gstins", ["client_id"])
    op.create_index("ix_client_gstins_gstin", "client_gstins", ["gstin"])

    op.create_table(
        "gst_rule_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version_code", sa.String(length=64), nullable=False, unique=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("source_reference", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "mapping_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=True),
        sa.Column("return_type", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("column_map_json", sa.JSON(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "uploaded_files",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("return_type", sa.String(length=32), nullable=False),
        sa.Column("financial_year", sa.String(length=16), nullable=False),
        sa.Column("tax_period", sa.String(length=6), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_format", sa.String(length=16), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("stored_path", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("is_duplicate_of_id", sa.Integer(), sa.ForeignKey("uploaded_files.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parent_zip_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id", ondelete="SET NULL"), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("validation_errors_json", sa.JSON(), nullable=False),
        sa.Column("processing_logs_json", sa.JSON(), nullable=False),
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_uploaded_files_client_id", "uploaded_files", ["client_id"])
    op.create_index("ix_uploaded_files_gstin_id", "uploaded_files", ["gstin_id"])
    op.create_index("ix_uploaded_files_sha256", "uploaded_files", ["sha256_hash"])

    op.create_table(
        "raw_file_payloads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uploaded_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sheet_or_section", sa.String(length=128), nullable=False),
        sa.Column("raw_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "normalized_gstr1_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uploaded_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tax_period", sa.String(length=6), nullable=False),
        sa.Column("table_code", sa.String(length=32), nullable=False),
        sa.Column("section_type", sa.String(length=32), nullable=False),
        sa.Column("is_amendment", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("original_period", sa.String(length=6), nullable=True),
        sa.Column("original_invoice_no", sa.String(length=64), nullable=True),
        sa.Column("counterparty_gstin", sa.String(length=15), nullable=True),
        sa.Column("counterparty_name", sa.String(length=255), nullable=True),
        sa.Column("invoice_number", sa.String(length=64), nullable=True),
        sa.Column("invoice_number_norm", sa.String(length=64), nullable=True),
        sa.Column("invoice_date", sa.Date(), nullable=True),
        sa.Column("place_of_supply", sa.String(length=16), nullable=True),
        sa.Column("reverse_charge", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("note_type", sa.String(length=8), nullable=True),
        sa.Column("taxable_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("source_ref_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "normalized_gstr3b_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uploaded_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tax_period", sa.String(length=6), nullable=False),
        sa.Column("table_code", sa.String(length=32), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("taxable_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("source_ref_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "normalized_gstr2b_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uploaded_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tax_period", sa.String(length=6), nullable=False),
        sa.Column("table_code", sa.String(length=32), nullable=False),
        sa.Column("section_type", sa.String(length=32), nullable=False),
        sa.Column("is_amendment", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("original_period", sa.String(length=6), nullable=True),
        sa.Column("original_invoice_no", sa.String(length=64), nullable=True),
        sa.Column("supplier_gstin", sa.String(length=15), nullable=True),
        sa.Column("supplier_name", sa.String(length=255), nullable=True),
        sa.Column("invoice_number", sa.String(length=64), nullable=False),
        sa.Column("invoice_number_norm", sa.String(length=64), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=True),
        sa.Column("invoice_type", sa.String(length=16), nullable=True),
        sa.Column("note_type", sa.String(length=8), nullable=True),
        sa.Column("itc_availability", sa.String(length=16), nullable=False),
        sa.Column("reason_ineligible", sa.String(length=255), nullable=True),
        sa.Column("place_of_supply", sa.String(length=16), nullable=True),
        sa.Column("reverse_charge", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("taxable_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("is_duplicate_in_file", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("source_ref_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "normalized_purchase_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uploaded_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tax_period", sa.String(length=6), nullable=False),
        sa.Column("supplier_gstin", sa.String(length=15), nullable=True),
        sa.Column("supplier_name", sa.String(length=255), nullable=True),
        sa.Column("invoice_number", sa.String(length=64), nullable=False),
        sa.Column("invoice_number_norm", sa.String(length=64), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=True),
        sa.Column("voucher_no", sa.String(length=64), nullable=True),
        sa.Column("doc_type", sa.String(length=16), nullable=False),
        sa.Column("supply_category", sa.String(length=32), nullable=False),
        sa.Column("itc_eligibility_books", sa.String(length=24), nullable=False),
        sa.Column("payment_status", sa.String(length=16), nullable=False),
        sa.Column("payment_due_date", sa.Date(), nullable=True),
        sa.Column("taxable_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("is_rcm", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_duplicate_in_file", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("source_ref_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "reconciliation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("financial_year", sa.String(length=16), nullable=False),
        sa.Column("tax_period", sa.String(length=16), nullable=False),
        sa.Column("run_number", sa.Integer(), nullable=False),
        sa.Column("run_type", sa.String(length=32), nullable=False),
        sa.Column("rule_version_id", sa.Integer(), sa.ForeignKey("gst_rule_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("config_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("input_files_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("summary_metrics_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("triggered_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("signed_off_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("signed_off_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "gstr1_vs_3b_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tax_period", sa.String(length=6), nullable=False),
        sa.Column("comparison_key", sa.String(length=64), nullable=False),
        sa.Column("category_label", sa.String(length=255), nullable=False),
        sa.Column("gstr1_tables", sa.String(length=128), nullable=False),
        sa.Column("gstr3b_table", sa.String(length=64), nullable=False),
        sa.Column("gstr1_taxable", sa.Numeric(18, 2), nullable=False),
        sa.Column("gstr1_igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("gstr1_cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("gstr1_sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("gstr1_cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("gstr3b_taxable", sa.Numeric(18, 2), nullable=False),
        sa.Column("gstr3b_igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("gstr3b_cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("gstr3b_sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("gstr3b_cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_taxable", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("pct_diff_taxable", sa.Numeric(10, 2), nullable=False),
        sa.Column("pct_diff_total_tax", sa.Numeric(10, 2), nullable=False),
        sa.Column("amendment_impact_taxable", sa.Numeric(18, 2), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("source_refs_json", sa.JSON(), nullable=False),
    )

    op.create_table(
        "gstr2b_vs_pr_matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tax_period", sa.String(length=6), nullable=False),
        sa.Column("gstr2b_record_id", sa.Integer(), sa.ForeignKey("normalized_gstr2b_records.id", ondelete="SET NULL"), nullable=True),
        sa.Column("pr_record_id", sa.Integer(), sa.ForeignKey("normalized_purchase_records.id", ondelete="SET NULL"), nullable=True),
        sa.Column("match_status", sa.String(length=32), nullable=False),
        sa.Column("match_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("match_rule", sa.String(length=128), nullable=False),
        sa.Column("supplier_gstin", sa.String(length=15), nullable=True),
        sa.Column("supplier_name", sa.String(length=255), nullable=True),
        sa.Column("doc_type", sa.String(length=16), nullable=True),
        sa.Column("invoice_number_2b", sa.String(length=64), nullable=True),
        sa.Column("invoice_number_pr", sa.String(length=64), nullable=True),
        sa.Column("invoice_date_2b", sa.Date(), nullable=True),
        sa.Column("invoice_date_pr", sa.Date(), nullable=True),
        sa.Column("taxable_2b", sa.Numeric(18, 2), nullable=False),
        sa.Column("taxable_pr", sa.Numeric(18, 2), nullable=False),
        sa.Column("igst_2b", sa.Numeric(18, 2), nullable=False),
        sa.Column("igst_pr", sa.Numeric(18, 2), nullable=False),
        sa.Column("cgst_2b", sa.Numeric(18, 2), nullable=False),
        sa.Column("cgst_pr", sa.Numeric(18, 2), nullable=False),
        sa.Column("sgst_2b", sa.Numeric(18, 2), nullable=False),
        sa.Column("sgst_pr", sa.Numeric(18, 2), nullable=False),
        sa.Column("cess_2b", sa.Numeric(18, 2), nullable=False),
        sa.Column("cess_pr", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_taxable", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("diff_cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("source_refs_json", sa.JSON(), nullable=False),
        sa.Column("reviewer_note", sa.Text(), nullable=True),
    )

    op.create_table(
        "itc_reconciliation_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tax_period", sa.String(length=6), nullable=False),
        sa.Column("particulars", sa.String(length=255), nullable=False),
        sa.Column("classification", sa.String(length=32), nullable=False),
        sa.Column("itc_2b_igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_2b_cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_2b_sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_2b_cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_books_igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_books_cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_books_sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_books_cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_3b_igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_3b_cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_3b_sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("itc_3b_cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("variance_igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("variance_cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("variance_sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("variance_cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("rule_reference", sa.String(length=255), nullable=True),
        sa.Column("calculation_json", sa.JSON(), nullable=False),
        sa.Column("human_review_required", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("source_refs_json", sa.JSON(), nullable=False),
    )

    op.create_table(
        "gstr9_workings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("financial_year", sa.String(length=16), nullable=False),
        sa.Column("gstr9_table", sa.String(length=32), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("section_group", sa.String(length=32), nullable=False),
        sa.Column("taxable_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("igst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("sgst", sa.Numeric(18, 2), nullable=False),
        sa.Column("cess", sa.Numeric(18, 2), nullable=False),
        sa.Column("books_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("variance", sa.Numeric(18, 2), nullable=False),
        sa.Column("formula_explanation", sa.Text(), nullable=False),
        sa.Column("source_breakdown_json", sa.JSON(), nullable=False),
    )

    op.create_table(
        "exceptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gstin_id", sa.Integer(), sa.ForeignKey("client_gstins.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tax_period", sa.String(length=16), nullable=False),
        sa.Column("module", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("amount_diff", sa.Numeric(18, 2), nullable=False),
        sa.Column("tax_diff", sa.Numeric(18, 2), nullable=False),
        sa.Column("source_refs_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("assigned_to_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewer_comments", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "exception_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exception_id", sa.Integer(), sa.ForeignKey("exceptions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("exception_history")
    op.drop_table("exceptions")
    op.drop_table("gstr9_workings")
    op.drop_table("itc_reconciliation_items")
    op.drop_table("gstr2b_vs_pr_matches")
    op.drop_table("gstr1_vs_3b_results")
    op.drop_table("reconciliation_runs")
    op.drop_table("normalized_purchase_records")
    op.drop_table("normalized_gstr2b_records")
    op.drop_table("normalized_gstr3b_records")
    op.drop_table("normalized_gstr1_records")
    op.drop_table("raw_file_payloads")
    op.drop_table("uploaded_files")
    op.drop_table("mapping_profiles")
    op.drop_table("gst_rule_versions")
    op.drop_table("client_gstins")
    op.drop_table("audit_logs")
    op.drop_table("user_client_access")
    op.drop_table("clients")
    op.drop_table("users")
