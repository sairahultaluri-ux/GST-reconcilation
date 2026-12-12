import React, { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { StatusBadge, formatInr } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";

export const Gstr9Page: React.FC = () => {
  const { selectedRun } = useApp();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRun) return;
    apiRequest(`/reconciliation/runs/${selectedRun.id}/gstr9`)
      .then(setData)
      .catch((e) => setError(e.message));
  }, [selectedRun?.id]);

  if (!selectedRun) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-sm text-slate-500">Select or run a reconciliation (Full or GSTR-9) first.</div>;
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-navy-900">GSTR-9 Annual Reconciliation Workings (FY {data?.financial_year || selectedRun.financial_year})</h1>
        <p className="text-xs text-slate-500">{data?.disclaimer}</p>
      </div>

      {error && <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-700">{error}</div>}

      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
            <tr>
              <th className="px-3 py-2 text-left">Table</th>
              <th className="px-3 py-2 text-left">Group</th>
              <th className="px-3 py-2 text-left">Description & Formula</th>
              <th className="px-3 py-2 text-right">Taxable (₹)</th>
              <th className="px-3 py-2 text-right">IGST (₹)</th>
              <th className="px-3 py-2 text-right">CGST (₹)</th>
              <th className="px-3 py-2 text-right">SGST (₹)</th>
              <th className="px-3 py-2 text-right">Comparison / Books</th>
              <th className="px-3 py-2 text-right">Variance</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 tabular-nums">
            {(data?.items ?? []).length === 0 ? (
              <tr>
                <td colSpan={9} className="px-4 py-8 text-center text-slate-400">
                  No GSTR-9 workings generated in this run. Trigger a FULL or GSTR9 run from Reconciliation Workspace.
                </td>
              </tr>
            ) : (
              data.items.map((g: any) => (
                <tr key={g.id} className="hover:bg-slate-50">
                  <td className="px-3 py-2.5 font-semibold text-navy-900 whitespace-nowrap">{g.gstr9_table}</td>
                  <td className="px-3 py-2.5">
                    <StatusBadge value={g.section_group} />
                  </td>
                  <td className="px-3 py-2.5">
                    <div className="font-medium text-slate-800">{g.description}</div>
                    <div className="text-[11px] text-slate-500">{g.formula_explanation}</div>
                  </td>
                  <td className="px-3 py-2.5 text-right">{formatInr(g.taxable_value)}</td>
                  <td className="px-3 py-2.5 text-right">{formatInr(g.igst)}</td>
                  <td className="px-3 py-2.5 text-right">{formatInr(g.cgst)}</td>
                  <td className="px-3 py-2.5 text-right">{formatInr(g.sgst)}</td>
                  <td className="px-3 py-2.5 text-right">{formatInr(g.books_value)}</td>
                  <td className="px-3 py-2.5 text-right font-semibold">{formatInr(g.variance)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
