import React, { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { StatusBadge, formatInr } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";

export const ItcReconciliationPage: React.FC = () => {
  const { selectedRun, user } = useApp();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    if (!selectedRun) return;
    const res = await apiRequest(`/reconciliation/runs/${selectedRun.id}/itc`);
    setData(res);
  };

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, [selectedRun?.id]);

  const handleReviewChange = async (itemId: number, reviewStatus: string) => {
    setError(null);
    try {
      await apiRequest(`/reconciliation/itc/${itemId}`, {
        method: "PATCH",
        body: JSON.stringify({ review_status: reviewStatus }),
      });
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  if (!selectedRun) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-sm text-slate-500">Select or run a reconciliation first.</div>;
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-navy-900">ITC Reconciliation & Rules 37 / 42 / 43</h1>
        <p className="text-xs text-slate-500">{data?.disclaimer}</p>
      </div>

      {error && <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-700">{error}</div>}

      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
            <tr>
              <th className="px-3 py-2 text-left">Classification</th>
              <th className="px-3 py-2 text-left">Particulars & Rule Reference</th>
              <th className="px-3 py-2 text-right">2B Tax (I/C/S)</th>
              <th className="px-3 py-2 text-right">Books Tax (I/C/S)</th>
              <th className="px-3 py-2 text-right">3B Tax (I/C/S)</th>
              <th className="px-3 py-2 text-right">Variance (I/C/S)</th>
              <th className="px-3 py-2 text-left">Human Review</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 tabular-nums">
            {(data?.items ?? []).map((it: any) => (
              <React.Fragment key={it.id}>
                <tr className="hover:bg-slate-50">
                  <td className="px-3 py-2.5">
                    <StatusBadge value={it.classification} />
                  </td>
                  <td className="px-3 py-2.5">
                    <div className="font-semibold text-navy-900">{it.particulars}</div>
                    <div className="text-[11px] text-slate-500">{it.rule_reference}</div>
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    {formatInr(it.itc_2b_igst)} / {formatInr(it.itc_2b_cgst)} / {formatInr(it.itc_2b_sgst)}
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    {formatInr(it.itc_books_igst)} / {formatInr(it.itc_books_cgst)} / {formatInr(it.itc_books_sgst)}
                  </td>
                  <td className="px-3 py-2.5 text-right">
                    {formatInr(it.itc_3b_igst)} / {formatInr(it.itc_3b_cgst)} / {formatInr(it.itc_3b_sgst)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-semibold">
                    {formatInr(it.variance_igst)} / {formatInr(it.variance_cgst)} / {formatInr(it.variance_sgst)}
                  </td>
                  <td className="px-3 py-2.5">
                    <div className="flex items-center gap-1.5">
                      <StatusBadge value={it.review_status} />
                      {(user?.role === "admin" || user?.role === "reviewer") && (
                        <select
                          value={it.review_status}
                          onChange={(e) => handleReviewChange(it.id, e.target.value)}
                          className="border border-slate-300 rounded px-1.5 py-0.5 text-[11px] bg-white"
                        >
                          <option value="PENDING_REVIEW">PENDING REVIEW</option>
                          <option value="APPROVED">APPROVED</option>
                          <option value="FLAGGED">FLAGGED</option>
                          <option value="REVERSED">REVERSED</option>
                        </select>
                      )}
                    </div>
                  </td>
                </tr>
                <tr className="bg-slate-50/60">
                  <td colSpan={7} className="px-3 py-1.5 text-[11px] text-slate-600 font-mono">
                    Working: {JSON.stringify(it.calculation)}
                  </td>
                </tr>
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
