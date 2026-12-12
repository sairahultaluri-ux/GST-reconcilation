import React, { useState } from "react";
import { FileDown, FileSpreadsheet } from "lucide-react";
import { downloadAuthorizedFile } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";

export const ReportsPage: React.FC = () => {
  const { runs, selectedClient, selectedGstin } = useApp();
  const [downloading, setDownloading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleDownload = async (runId: number, kind: "excel" | "pdf", period: string, num: number) => {
    setError(null);
    setDownloading(`${runId}-${kind}`);
    try {
      const ext = kind === "excel" ? "xlsx" : "pdf";
      await downloadAuthorizedFile(`/reports/runs/${runId}/${kind}`, `GST_Recon_Run${num}_${period}.${ext}`);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setDownloading(null);
    }
  };

  if (!selectedClient) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-sm text-slate-500">Select a Client first.</div>;
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-navy-900">Audit Reports & Exports</h1>
        <p className="text-xs text-slate-500">
          Download multi-sheet Excel workbooks (Executive Summary, 1 vs 3B, Matched/Mismatched/Missing, Tax Components, ITC, GSTR-9, Exception Register & Source References) or formal PDF sign-off reports for {selectedClient.legal_name} ({selectedGstin?.gstin}).
        </p>
      </div>

      {error && <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-700">{error}</div>}

      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
            <tr>
              <th className="px-4 py-2.5 text-left">Run</th>
              <th className="px-3 py-2.5 text-left">FY / Period</th>
              <th className="px-3 py-2.5 text-left">Scope</th>
              <th className="px-3 py-2.5 text-left">Status</th>
              <th className="px-3 py-2.5 text-left">Generated At</th>
              <th className="px-4 py-2.5 text-right">Exports</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {runs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  No completed reconciliation runs available to export yet.
                </td>
              </tr>
            ) : (
              runs.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-semibold text-navy-900">Run #{r.run_number}</td>
                  <td className="px-3 py-2.5 font-mono">{r.financial_year} • {r.tax_period}</td>
                  <td className="px-3 py-2.5">{r.run_type}</td>
                  <td className="px-3 py-2.5"><StatusBadge value={r.status} /></td>
                  <td className="px-3 py-2.5 text-slate-500">{new Date(r.created_at).toLocaleString()}</td>
                  <td className="px-4 py-2.5 text-right space-x-2">
                    <button
                      onClick={() => handleDownload(r.id, "excel", r.tax_period, r.run_number)}
                      disabled={downloading === `${r.id}-excel`}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-emerald-700 hover:bg-emerald-800 text-white font-medium"
                    >
                      <FileSpreadsheet className="w-3.5 h-3.5" />
                      {downloading === `${r.id}-excel` ? "Building..." : "Excel (.xlsx)"}
                    </button>
                    <button
                      onClick={() => handleDownload(r.id, "pdf", r.tax_period, r.run_number)}
                      disabled={downloading === `${r.id}-pdf`}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-navy-900 hover:bg-navy-800 text-white font-medium"
                    >
                      <FileDown className="w-3.5 h-3.5" />
                      {downloading === `${r.id}-pdf` ? "Building..." : "PDF Report"}
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
