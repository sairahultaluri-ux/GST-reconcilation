import React, { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { StatusBadge, formatInr } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";

export const Gstr1Vs3bPage: React.FC = () => {
  const { selectedRun } = useApp();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRun) return;
    apiRequest(`/reconciliation/runs/${selectedRun.id}/gstr1-vs-3b`)
      .then(setData)
      .catch((e) => setError(e.message));
  }, [selectedRun?.id]);

  if (!selectedRun) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-sm text-slate-500">Select or run a reconciliation first.</div>;
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-navy-900">GSTR-1 vs GSTR-3B Summary Reconciliation</h1>
        <p className="text-xs text-slate-500">
          Run #{selectedRun.run_number} • Period {selectedRun.tax_period} • {data?.disclaimer || "Summary-level comparison only (GSTR-3B has no invoice-level data)."}
        </p>
      </div>

      {error && <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-700">{error}</div>}

      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
            <tr>
              <th className="px-3 py-2.5 text-left">Supply Category & Tables</th>
              <th className="px-3 py-2.5 text-right">GSTR-1 Taxable</th>
              <th className="px-3 py-2.5 text-right">GSTR-3B Taxable</th>
              <th className="px-3 py-2.5 text-right">Diff Taxable (% )</th>
              <th className="px-3 py-2.5 text-right">Diff IGST</th>
              <th className="px-3 py-2.5 text-right">Diff CGST</th>
              <th className="px-3 py-2.5 text-right">Diff SGST</th>
              <th className="px-3 py-2.5 text-right">Diff Cess</th>
              <th className="px-3 py-2.5 text-left">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 tabular-nums">
            {(data?.items ?? []).length === 0 ? (
              <tr>
                <td colSpan={9} className="px-4 py-8 text-center text-slate-400">
                  No GSTR-1 vs 3B results in this run.
                </td>
              </tr>
            ) : (
              data.items.map((r: any) => (
                <React.Fragment key={r.id}>
                  <tr className="hover:bg-slate-50">
                    <td className="px-3 py-2.5">
                      <div className="font-semibold text-navy-900">{r.category_label}</div>
                      <div className="text-[11px] text-slate-500">
                        GSTR-1 [{r.gstr1_tables}] vs GSTR-3B [{r.gstr3b_table}]
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-right">{formatInr(r.gstr1_taxable)}</td>
                    <td className="px-3 py-2.5 text-right">{formatInr(r.gstr3b_taxable)}</td>
                    <td className="px-3 py-2.5 text-right font-semibold">
                      {formatInr(r.diff_taxable)} ({r.pct_diff_taxable}%)
                    </td>
                    <td className="px-3 py-2.5 text-right">{formatInr(r.diff_igst)}</td>
                    <td className="px-3 py-2.5 text-right">{formatInr(r.diff_cgst)}</td>
                    <td className="px-3 py-2.5 text-right">{formatInr(r.diff_sgst)}</td>
                    <td className="px-3 py-2.5 text-right">{formatInr(r.diff_cess)}</td>
                    <td className="px-3 py-2.5">
                      <StatusBadge value={r.status} />
                    </td>
                  </tr>
                  <tr className="bg-slate-50/50">
                    <td colSpan={9} className="px-3 py-1.5 text-[11px] text-slate-600">
                      {r.explanation}
                    </td>
                  </tr>
                </React.Fragment>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
