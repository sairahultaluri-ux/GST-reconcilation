import React, { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCheck, PlayCircle } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge, formatInr } from "../components/StatusBadge";
import { formatTaxPeriodsSummary, useApp } from "../context/AppContext";

export const ReconciliationWorkspacePage: React.FC = () => {
  const { selectedClient, selectedGstin, taxPeriod, selectedTaxPeriods, financialYear, runs, selectedRun, setSelectedRunId, refreshRuns, user } = useApp();
  const [runType, setRunType] = useState("FULL");
  const [taxableTol, setTaxableTol] = useState("1.00");
  const [taxTol, setTaxTol] = useState("1.00");
  const [pctTol, setPctTol] = useState("0.50");
  const [dateTol, setDateTol] = useState("3");
  const [exemptTurnover, setExemptTurnover] = useState("0");
  const [totalTurnover, setTotalTurnover] = useState("0");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const canRun = user?.role === "admin" || user?.role === "preparer";
  const canSignOff = user?.role === "admin" || user?.role === "reviewer";

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedClient || !selectedGstin) return;
    setRunning(true);
    setError(null);
    setSuccess(null);
    try {
      if (runType !== "GSTR9" && selectedTaxPeriods.length > 1) {
        const res = await apiRequest<{ runs: any[]; skipped: Array<{ tax_period: string; reason: string }> }>(
          "/reconciliation/runs/batch",
          {
            method: "POST",
            body: JSON.stringify({
              client_id: selectedClient.id,
              gstin_id: selectedGstin.id,
              tax_periods: selectedTaxPeriods,
              financial_year: financialYear,
              run_type: runType,
              tolerance_overrides: {
                taxable_abs_tolerance: taxableTol,
                tax_abs_tolerance: taxTol,
                pct_tolerance: pctTol,
                date_tolerance_days: Number(dateTol),
              },
              itc_params: {
                exempt_turnover: exemptTurnover,
                total_turnover: totalTurnover,
              },
            }),
          }
        );
        await refreshRuns();
        if (res.runs[0]) setSelectedRunId(res.runs[0].id);
        const skipNote = res.skipped?.length
          ? ` (${res.skipped.length} skipped: ${res.skipped.map((s) => s.tax_period).join(", ")})`
          : "";
        setSuccess(`Completed ${res.runs.length} reconciliation run(s) across selected months.${skipNote}`);
      } else {
        const created = await apiRequest("/reconciliation/runs", {
          method: "POST",
          body: JSON.stringify({
            client_id: selectedClient.id,
            gstin_id: selectedGstin.id,
            tax_period: runType === "GSTR9" ? "ANNUAL" : taxPeriod,
            financial_year: financialYear,
            run_type: runType,
            tolerance_overrides: {
              taxable_abs_tolerance: taxableTol,
              tax_abs_tolerance: taxTol,
              pct_tolerance: pctTol,
              date_tolerance_days: Number(dateTol),
            },
            itc_params: {
              exempt_turnover: exemptTurnover,
              total_turnover: totalTurnover,
            },
          }),
        });
        await refreshRuns();
        setSelectedRunId(created.id);
        setSuccess(`Reconciliation Run #${created.run_number} (${created.run_type}) completed.`);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  const handleSignOff = async () => {
    if (!selectedRun) return;
    setError(null);
    try {
      await apiRequest(`/reconciliation/runs/${selectedRun.id}/sign-off`, { method: "POST" });
      await refreshRuns();
      setSuccess(`Run #${selectedRun.run_number} signed off.`);
    } catch (err: any) {
      setError(err.message);
    }
  };

  if (!selectedClient || !selectedGstin) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-sm text-slate-500">Select a Client and GSTIN first.</div>;
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-navy-900">Reconciliation Workspace</h1>
        <p className="text-xs text-slate-500">
          Launch versioned, Decimal-accurate reconciliation runs for {selectedClient.legal_name} ({selectedGstin.gstin}). Previous runs are never overwritten.
        </p>
      </div>

      {error && <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700">{error}</div>}
      {success && <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-800">{success}</div>}

      {canRun && (
        <form onSubmit={handleRun} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
            <div className="col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Reconciliation Scope</label>
              <select value={runType} onChange={(e) => setRunType(e.target.value)} className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs bg-white">
                <option value="FULL">Full Suite (1v3B + 2BvPR + ITC + GSTR-9)</option>
                <option value="GSTR1_VS_3B">GSTR-1 vs GSTR-3B Only</option>
                <option value="GSTR2B_VS_PR">GSTR-2B vs Purchase Register Only</option>
                <option value="ITC">ITC & Rules 37/42/43 Only</option>
                <option value="GSTR9">GSTR-9 Annual Workings (FY {financialYear})</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Taxable Tol (₹)</label>
              <input value={taxableTol} onChange={(e) => setTaxableTol(e.target.value)} className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Tax Tol (₹)</label>
              <input value={taxTol} onChange={(e) => setTaxTol(e.target.value)} className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">% Tolerance</label>
              <input value={pctTol} onChange={(e) => setPctTol(e.target.value)} className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Date Tol (Days)</label>
              <input type="number" value={dateTol} onChange={(e) => setDateTol(e.target.value)} className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs" />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end pt-2 border-t border-slate-100">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Rule 42/43 Exempt Turnover (₹)</label>
              <input value={exemptTurnover} onChange={(e) => setExemptTurnover(e.target.value)} className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Rule 42/43 Total Turnover (₹)</label>
              <input value={totalTurnover} onChange={(e) => setTotalTurnover(e.target.value)} className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs" />
            </div>
            <button
              type="submit"
              disabled={running}
              className="bg-navy-900 hover:bg-navy-800 text-white text-xs font-semibold py-2.5 px-4 rounded-lg flex items-center justify-center gap-2"
            >
              <PlayCircle className="w-4 h-4" />
              {running
                ? "Executing Reconciliation..."
                : `Execute Run (${runType === "GSTR9" ? financialYear : formatTaxPeriodsSummary(selectedTaxPeriods, financialYear)})`}
            </button>
          </div>
        </form>
      )}

      {/* Active Run Selector & Summary */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <label className="text-xs font-semibold text-slate-700">Active Run:</label>
            <select
              value={selectedRun?.id ?? ""}
              onChange={(e) => setSelectedRunId(e.target.value ? Number(e.target.value) : null)}
              className="border border-slate-300 rounded-lg px-3 py-1.5 text-xs bg-white font-medium"
            >
              {runs.length === 0 && <option value="">No runs yet</option>}
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.run_number} — {r.tax_period} ({r.run_type}) [{r.status}]
                </option>
              ))}
            </select>
            {selectedRun && <StatusBadge value={selectedRun.status} />}
          </div>

          {selectedRun && canSignOff && selectedRun.status !== "SIGNED_OFF" && (
            <button
              onClick={handleSignOff}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold"
            >
              <CheckCheck className="w-3.5 h-3.5" /> Reviewer Sign-Off
            </button>
          )}
        </div>

        {selectedRun && (
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-xs">
            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
              <div className="text-slate-500">2B vs PR Matched</div>
              <div className="text-lg font-bold text-emerald-700 tabular-nums">{selectedRun.summary_metrics_json?.matched_count ?? 0}</div>
            </div>
            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
              <div className="text-slate-500">2B vs PR Mismatched</div>
              <div className="text-lg font-bold text-rose-700 tabular-nums">{selectedRun.summary_metrics_json?.mismatched_count ?? 0}</div>
            </div>
            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
              <div className="text-slate-500">2B vs PR Missing</div>
              <div className="text-lg font-bold text-red-700 tabular-nums">{selectedRun.summary_metrics_json?.missing_count ?? 0}</div>
            </div>
            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
              <div className="text-slate-500">Total Tax Diff</div>
              <div className="text-lg font-bold text-navy-900 tabular-nums">₹ {formatInr(selectedRun.summary_metrics_json?.total_tax_diff)}</div>
            </div>
            <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
              <div className="text-slate-500">Exceptions</div>
              <div className="text-lg font-bold text-amber-700 tabular-nums">{selectedRun.summary_metrics_json?.exceptions_total ?? 0}</div>
            </div>
          </div>
        )}

        <div className="flex flex-wrap gap-2 pt-2">
          <Link to="/reconciliation/1-vs-3b" className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium">
            Open GSTR-1 vs 3B →
          </Link>
          <Link to="/reconciliation/2b-vs-pr" className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium">
            Open GSTR-2B vs PR →
          </Link>
          <Link to="/reconciliation/itc" className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium">
            Open ITC & Rules 37/42/43 →
          </Link>
          <Link to="/reconciliation/gstr9" className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-medium">
            Open GSTR-9 Workings →
          </Link>
        </div>
      </div>
    </div>
  );
};
