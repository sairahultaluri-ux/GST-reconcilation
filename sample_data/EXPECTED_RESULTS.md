# Sample Test Files & Expected Results

Use GSTIN `27AABCS8899M1ZB` (PAN `AABCS8899M`, State `27 - Maharashtra`, FY `2025-26`, Period `042025`) when creating a client to upload these files.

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
