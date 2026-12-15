import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, FileSpreadsheet, PlayCircle, Sparkles, UploadCloud } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge, formatInr } from "../components/StatusBadge";
import { formatTaxPeriodsSummary, useApp } from "../context/AppContext";

export const DashboardPage: React.FC = () => {
  const { user, selectedClient, selectedGstin, financialYear, selectedTaxPeriods, activateDemoMode } = useApp();
  const [scopeFilter, setScopeFilter] = useState<"selected" | "all">("selected");
  const [periodFilter, setPeriodFilter] = useState<"selected" | "all">("all");
  const [summary, setSummary] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchSummary = async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (scopeFilter === "selected" && selectedClient) {
        params.set("client_id", String(selectedClient.id));
        if (selectedGstin) params.set("gstin_id", String(selectedGstin.id));
      }
      if (financialYear) params.set("financial_year", financialYear);
      if (periodFilter === "selected" && selectedTaxPeriods.length > 0) {
        params.set("tax_period", selectedTaxPeriods.join(","));
      }
      const data = await apiRequest(`/dashboard/summary?${params.toString()}`);
      setSummary(data);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const periodKey = selectedTaxPeriods.join(",");
  useEffect(() => {
    fetchSummary();
  }, [selectedClient?.id, selectedGstin?.id, financialYear, periodKey, scopeFilter, periodFilter]);

  const handleDemoSeed = async () => {
    setSeeding(true);
    try {
      await activateDemoMode();
      await fetchSummary();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSeeding(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900">Executive Reconciliation Dashboard</h1>
          <p className="text-xs text-slate-500">
            Client-wise and GSTIN-wise reconciliation coverage, tax variances, and unresolved high-risk exceptions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={scopeFilter}
            onChange={(e) => setScopeFilter(e.target.value as any)}
            className="text-xs border border-slate-300 rounded-md px-2.5 py-1.5 bg-white"
          >
            <option value="selected">Active Client & GSTIN</option>
            <option value="all">All Authorized Clients</option>
          </select>
          <select
            value={periodFilter}
            onChange={(e) => setPeriodFilter(e.target.value as any)}
            className="text-xs border border-slate-300 rounded-md px-2.5 py-1.5 bg-white"
          >
            <option value="all">All Periods in FY {financialYear}</option>
            <option value="selected">Selected: {formatTaxPeriodsSummary(selectedTaxPeriods, financialYear)}</option>
          </select>
          {user?.role === "admin" && (
            <button
              onClick={handleDemoSeed}
              disabled={seeding}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-amber-50 hover:bg-amber-100 border border-amber-300 text-amber-900 text-xs font-semibold"
            >
              <Sparkles className="w-3.5 h-3.5" />
              {seeding ? "Loading Demo..." : "Load Demo Workspace"}
            </button>
          )}
        </div>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Authorized Scope</div>
          <div className="mt-1 text-2xl font-bold text-navy-900 tabular-nums">
            {summary?.clients_count ?? 0} <span className="text-sm font-normal text-slate-500">Clients</span>
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {summary?.gstins_count ?? 0} GSTINs • {summary?.uploads_count ?? 0} Uploads • {summary?.runs_count ?? 0} Runs
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">2B vs Purchase Match Health</div>
          <div className="mt-1 text-2xl font-bold text-emerald-700 tabular-nums">
            {summary?.matched_count ?? 0} <span className="text-sm font-normal text-slate-500">Matched</span>
          </div>
          <div className="mt-1 text-xs text-slate-600">
            <span className="text-rose-600 font-medium">{summary?.mismatched_count ?? 0} Mismatched</span> •{" "}
            <span className="text-red-600 font-medium">{summary?.missing_count ?? 0} Missing</span>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Total Value & Tax Variance</div>
          <div className="mt-1 text-2xl font-bold text-navy-900 tabular-nums">₹ {formatInr(summary?.tax_diff_total)}</div>
          <div className="mt-1 text-xs text-slate-500 tabular-nums">
            Taxable Diff: ₹ {formatInr(summary?.taxable_diff_total)}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">Unresolved High-Risk Exceptions</div>
          <div className="mt-1 text-2xl font-bold text-red-700 tabular-nums flex items-center gap-2">
            {summary?.unresolved_high_risk ?? 0}
            {(summary?.unresolved_high_risk ?? 0) > 0 && <AlertTriangle className="w-5 h-5 text-red-600" />}
          </div>
          <Link to="/exceptions" className="mt-1 inline-block text-xs text-blue-700 hover:underline font-medium">
            Review Exception Centre →
          </Link>
        </div>
      </div>

      {/* Quick Actions */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Link
          to="/uploads"
          className="bg-white border border-slate-200 hover:border-blue-400 rounded-xl p-4 flex items-center gap-3 transition-colors"
        >
          <div className="w-10 h-10 rounded-lg bg-blue-50 text-blue-700 flex items-center justify-center">
            <UploadCloud className="w-5 h-5" />
          </div>
          <div>
            <div className="text-sm font-semibold text-navy-900">Upload Return / Books</div>
            <div className="text-xs text-slate-500">JSON, Excel, CSV or portal ZIP</div>
          </div>
        </Link>
        <Link
          to="/reconciliation"
          className="bg-white border border-slate-200 hover:border-blue-400 rounded-xl p-4 flex items-center gap-3 transition-colors"
        >
          <div className="w-10 h-10 rounded-lg bg-emerald-50 text-emerald-700 flex items-center justify-center">
            <PlayCircle className="w-5 h-5" />
          </div>
          <div>
            <div className="text-sm font-semibold text-navy-900">Run Reconciliation</div>
            <div className="text-xs text-slate-500">1 vs 3B, 2B vs PR, ITC & GSTR-9</div>
          </div>
        </Link>
        <Link
          to="/reports"
          className="bg-white border border-slate-200 hover:border-blue-400 rounded-xl p-4 flex items-center gap-3 transition-colors"
        >
          <div className="w-10 h-10 rounded-lg bg-indigo-50 text-indigo-700 flex items-center justify-center">
            <FileSpreadsheet className="w-5 h-5" />
          </div>
          <div>
            <div className="text-sm font-semibold text-navy-900">Download Audit Packs</div>
            <div className="text-xs text-slate-500">Multi-sheet Excel & Sign-off PDF</div>
          </div>
        </Link>
      </div>

      {/* Trends & Recent Runs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-navy-900">Period Variance Trends</h2>
            {loading && <span className="text-xs text-slate-400">Refreshing...</span>}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="px-3 py-2 text-left">Period</th>
                  <th className="px-3 py-2 text-right">Matched</th>
                  <th className="px-3 py-2 text-right">Mismatched</th>
                  <th className="px-3 py-2 text-right">Missing</th>
                  <th className="px-3 py-2 text-right">Tax Diff (₹)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums">
                {(summary?.period_trends ?? []).length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                      No reconciliation trends available yet for the selected filter.
                    </td>
                  </tr>
                ) : (
                  summary.period_trends.map((t: any, idx: number) => (
                    <tr key={idx} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-mono font-medium">{t.tax_period}</td>
                      <td className="px-3 py-2 text-right text-emerald-700 font-medium">{t.matched}</td>
                      <td className="px-3 py-2 text-right text-rose-600">{t.mismatched}</td>
                      <td className="px-3 py-2 text-right text-red-600">{t.missing}</td>
                      <td className="px-3 py-2 text-right font-medium">{formatInr(t.tax_diff)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-navy-900">Recent Reconciliation Runs</h2>
            <Link to="/history" className="text-xs text-blue-700 hover:underline font-medium">
              Full History →
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="px-3 py-2 text-left">Run</th>
                  <th className="px-3 py-2 text-left">Period</th>
                  <th className="px-3 py-2 text-left">Type</th>
                  <th className="px-3 py-2 text-left">Status</th>
                  <th className="px-3 py-2 text-right">Exceptions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(summary?.recent_runs ?? []).length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                      No runs executed yet. Upload files and launch a reconciliation run.
                    </td>
                  </tr>
                ) : (
                  summary.recent_runs.map((r: any) => (
                    <tr key={r.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-medium">Run #{r.run_number}</td>
                      <td className="px-3 py-2 font-mono">{r.tax_period}</td>
                      <td className="px-3 py-2">{r.run_type}</td>
                      <td className="px-3 py-2">
                        <StatusBadge value={r.status} />
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">{r.summary?.exceptions_total ?? 0}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
