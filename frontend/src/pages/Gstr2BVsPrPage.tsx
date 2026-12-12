import React, { useEffect, useState } from "react";
import { Link2, Search } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge, formatInr } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";

const STATUS_FILTERS = [
  "ALL",
  "EXACT",
  "TOLERANCE_MATCH",
  "MANUAL_MATCHED",
  "PROBABLE",
  "VALUE_MISMATCH",
  "TAX_MISMATCH",
  "MISSING_IN_BOOKS",
  "MISSING_IN_2B",
  "DUPLICATE",
];

export const Gstr2bVsPrPage: React.FC = () => {
  const { selectedRun, user } = useApp();
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<any>({ total: 0, items: [] });
  const [pick2b, setPick2b] = useState<number | null>(null);
  const [pickPr, setPickPr] = useState<number | null>(null);
  const [note, setNote] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const canEdit = user?.role === "admin" || user?.role === "preparer" || user?.role === "reviewer";

  const load = async () => {
    if (!selectedRun) return;
    const params = new URLSearchParams({
      match_status: statusFilter,
      page: String(page),
      page_size: "25",
    });
    if (search.trim()) params.set("search", search.trim());
    const res = await apiRequest(`/reconciliation/runs/${selectedRun.id}/gstr2b-vs-pr?${params.toString()}`);
    setData(res);
  };

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, [selectedRun?.id, statusFilter, page, search]);

  const handleManualMatch = async () => {
    if (!pick2b || !pickPr) return;
    setError(null);
    setMessage(null);
    try {
      await apiRequest("/reconciliation/2b-vs-pr/manual-match", {
        method: "POST",
        body: JSON.stringify({ match_id_2b_only: pick2b, match_id_pr_only: pickPr, reviewer_note: note || "Manual pair" }),
      });
      setPick2b(null);
      setPickPr(null);
      setNote("");
      setMessage("Selected 2B and Purchase Register records manually matched.");
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  if (!selectedRun) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-sm text-slate-500">Select or run a reconciliation first.</div>;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900">GSTR-2B vs Purchase Register</h1>
          <p className="text-xs text-slate-500">
            Invoice-wise matching across GSTIN, normalized invoice no, date, taxable value & IGST/CGST/SGST/Cess ({data.total} total records).
          </p>
        </div>
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-2.5 top-2" />
          <input
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search GSTIN, supplier, invoice..."
            className="pl-8 pr-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white w-64"
          />
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {STATUS_FILTERS.map((st) => (
          <button
            key={st}
            onClick={() => {
              setPage(1);
              setStatusFilter(st);
            }}
            className={`px-2.5 py-1 rounded-full text-xs font-medium border ${
              statusFilter === st
                ? "bg-navy-900 text-white border-navy-900"
                : "bg-white text-slate-600 border-slate-300 hover:bg-slate-50"
            }`}
          >
            {st.replace(/_/g, " ")}
          </button>
        ))}
      </div>

      {canEdit && (pick2b || pickPr) && (
        <div className="p-3 bg-blue-50 border border-blue-200 rounded-xl flex flex-wrap items-center justify-between gap-3 text-xs">
          <div>
            <strong>Manual Match Builder:</strong> 2B-Only ID: <code>{pick2b ?? "Select one"}</code> • PR-Only ID:{" "}
            <code>{pickPr ?? "Select one"}</code>
          </div>
          <div className="flex items-center gap-2">
            <input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Reviewer note..."
              className="border border-blue-300 rounded px-2 py-1 bg-white"
            />
            <button
              onClick={handleManualMatch}
              disabled={!pick2b || !pickPr}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-blue-700 text-white font-semibold disabled:opacity-50"
            >
              <Link2 className="w-3.5 h-3.5" /> Pair Records
            </button>
            <button
              onClick={() => {
                setPick2b(null);
                setPickPr(null);
              }}
              className="px-2 py-1 text-slate-600 hover:underline"
            >
              Clear
            </button>
          </div>
        </div>
      )}

      {message && <div className="p-2.5 bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 rounded">{message}</div>}
      {error && <div className="p-2.5 bg-red-50 border border-red-200 text-xs text-red-700 rounded">{error}</div>}

      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
            <tr>
              <th className="px-3 py-2 text-left">Status</th>
              <th className="px-3 py-2 text-left">Supplier</th>
              <th className="px-3 py-2 text-left">2B Invoice / Date</th>
              <th className="px-3 py-2 text-left">PR Invoice / Date</th>
              <th className="px-3 py-2 text-right">2B Taxable</th>
              <th className="px-3 py-2 text-right">PR Taxable</th>
              <th className="px-3 py-2 text-right">Diff Taxable</th>
              <th className="px-3 py-2 text-right">Diff Tax (I/C/S)</th>
              <th className="px-3 py-2 text-left">Rule</th>
              <th className="px-3 py-2 text-right">Pair</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 tabular-nums">
            {data.items.length === 0 ? (
              <tr>
                <td colSpan={10} className="px-4 py-8 text-center text-slate-400">
                  No matching records found.
                </td>
              </tr>
            ) : (
              data.items.map((m: any) => (
                <tr key={m.id} className="hover:bg-slate-50">
                  <td className="px-3 py-2">
                    <StatusBadge value={m.match_status} />
                  </td>
                  <td className="px-3 py-2">
                    <div className="font-mono font-medium">{m.supplier_gstin || "IMPORT/BOE"}</div>
                    <div className="text-[11px] text-slate-500 truncate max-w-[160px]">{m.supplier_name || "-"}</div>
                  </td>
                  <td className="px-3 py-2">
                    <div className="font-mono">{m.invoice_number_2b || "-"}</div>
                    <div className="text-[11px] text-slate-500">{m.invoice_date_2b || ""}</div>
                  </td>
                  <td className="px-3 py-2">
                    <div className="font-mono">{m.invoice_number_pr || "-"}</div>
                    <div className="text-[11px] text-slate-500">{m.invoice_date_pr || ""}</div>
                  </td>
                  <td className="px-3 py-2 text-right">{formatInr(m.taxable_2b)}</td>
                  <td className="px-3 py-2 text-right">{formatInr(m.taxable_pr)}</td>
                  <td className="px-3 py-2 text-right font-semibold">{formatInr(m.diff_taxable)}</td>
                  <td className="px-3 py-2 text-right text-[11px]">
                    {formatInr(m.diff_igst)} / {formatInr(m.diff_cgst)} / {formatInr(m.diff_sgst)}
                  </td>
                  <td className="px-3 py-2 max-w-[200px] text-[11px] text-slate-600">{m.match_rule}</td>
                  <td className="px-3 py-2 text-right">
                    {m.match_status === "MISSING_IN_BOOKS" && (
                      <button onClick={() => setPick2b(m.id)} className="text-blue-700 hover:underline text-[11px]">
                        Pick 2B
                      </button>
                    )}
                    {m.match_status === "MISSING_IN_2B" && (
                      <button onClick={() => setPickPr(m.id)} className="text-blue-700 hover:underline text-[11px]">
                        Pick PR
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-xs text-slate-600">
        <span>
          Page {page} of {Math.max(1, Math.ceil(data.total / 25))}
        </span>
        <div className="space-x-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="px-3 py-1 border border-slate-300 rounded bg-white disabled:opacity-50"
          >
            Previous
          </button>
          <button
            disabled={page * 25 >= data.total}
            onClick={() => setPage((p) => p + 1)}
            className="px-3 py-1 border border-slate-300 rounded bg-white disabled:opacity-50"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
};
