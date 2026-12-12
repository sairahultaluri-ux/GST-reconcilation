import React, { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge, formatInr } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";
import type { ExceptionItem, User } from "../types";

export const ExceptionCentrePage: React.FC = () => {
  const { selectedClient, selectedGstin, selectedRun, user } = useApp();
  const [items, setItems] = useState<ExceptionItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [moduleFilter, setModuleFilter] = useState("ALL");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [riskFilter, setRiskFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<ExceptionItem | null>(null);
  const [comment, setComment] = useState("");
  const [assignedTo, setAssignedTo] = useState<string>("");
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    if (!selectedClient) return;
    const params = new URLSearchParams({
      client_id: String(selectedClient.id),
      page: String(page),
      page_size: "25",
      module: moduleFilter,
      category: categoryFilter,
      risk_level: riskFilter,
      status: statusFilter,
    });
    if (selectedGstin) params.set("gstin_id", String(selectedGstin.id));
    if (selectedRun) params.set("run_id", String(selectedRun.id));
    if (search.trim()) params.set("search", search.trim());

    const res = await apiRequest<{ total: number; items: ExceptionItem[] }>(`/exceptions?${params.toString()}`);
    setItems(res.items);
    setTotal(res.total);
  };

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, [selectedClient?.id, selectedGstin?.id, selectedRun?.id, page, moduleFilter, categoryFilter, riskFilter, statusFilter, search]);

  useEffect(() => {
    apiRequest<User[]>("/users").then(setUsers).catch(() => {});
  }, []);

  const handleTransition = async (newStatus: string) => {
    if (!selected) return;
    setError(null);
    try {
      const updated = await apiRequest<ExceptionItem>(`/exceptions/${selected.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          status: newStatus,
          comment: comment || undefined,
          assigned_to_id: assignedTo ? Number(assignedTo) : undefined,
        }),
      });
      setSelected(updated);
      setComment("");
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  if (!selectedClient) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-sm text-slate-500">Select a Client first.</div>;
  }

  const isReviewerOrAdmin = user?.role === "reviewer" || user?.role === "admin";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900">Exception Centre</h1>
          <p className="text-xs text-slate-500">Categorized audit exceptions with source references, risk scoring, workflow transitions, and immutable history ({total} found).</p>
        </div>
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-2.5 top-2" />
          <input
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search exception title or reason..."
            className="pl-8 pr-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white w-64"
          />
        </div>
      </div>

      <div className="flex flex-wrap gap-2 text-xs">
        <select value={moduleFilter} onChange={(e) => { setPage(1); setModuleFilter(e.target.value); }} className="border border-slate-300 rounded px-2.5 py-1.5 bg-white">
          <option value="ALL">All Modules</option>
          <option value="GSTR1_3B">GSTR-1 vs 3B</option>
          <option value="GSTR2B_PR">GSTR-2B vs PR</option>
          <option value="ITC">ITC</option>
        </select>
        <select value={categoryFilter} onChange={(e) => { setPage(1); setCategoryFilter(e.target.value); }} className="border border-slate-300 rounded px-2.5 py-1.5 bg-white">
          <option value="ALL">All Categories</option>
          <option value="MISMATCHED">Mismatched</option>
          <option value="MISSING">Missing</option>
          <option value="DUPLICATE">Duplicate</option>
          <option value="MANUAL_REVIEW">Manual Review</option>
          <option value="NOT_APPLICABLE">Not Applicable</option>
        </select>
        <select value={riskFilter} onChange={(e) => { setPage(1); setRiskFilter(e.target.value); }} className="border border-slate-300 rounded px-2.5 py-1.5 bg-white">
          <option value="ALL">All Risks</option>
          <option value="HIGH">High Risk</option>
          <option value="MEDIUM">Medium Risk</option>
          <option value="LOW">Low Risk</option>
        </select>
        <select value={statusFilter} onChange={(e) => { setPage(1); setStatusFilter(e.target.value); }} className="border border-slate-300 rounded px-2.5 py-1.5 bg-white">
          <option value="ALL">All Statuses</option>
          <option value="OPEN">Open</option>
          <option value="IN_REVIEW">In Review</option>
          <option value="ACCEPTED">Accepted</option>
          <option value="REJECTED">Rejected</option>
          <option value="RESOLVED">Resolved</option>
          <option value="REOPENED">Reopened</option>
        </select>
      </div>

      {error && <div className="p-2.5 bg-red-50 border border-red-200 rounded text-xs text-red-700">{error}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className={`${selected ? "lg:col-span-2" : "lg:col-span-3"} bg-white border border-slate-200 rounded-xl shadow-sm overflow-x-auto`}>
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
              <tr>
                <th className="px-3 py-2 text-left">ID</th>
                <th className="px-3 py-2 text-left">Module</th>
                <th className="px-3 py-2 text-left">Category</th>
                <th className="px-3 py-2 text-left">Risk</th>
                <th className="px-3 py-2 text-left">Title</th>
                <th className="px-3 py-2 text-right">Tax Diff</th>
                <th className="px-3 py-2 text-left">Status</th>
                <th className="px-3 py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 tabular-nums">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-400">No exceptions match the current filters.</td>
                </tr>
              ) : (
                items.map((ex) => (
                  <tr key={ex.id} className={`hover:bg-slate-50 ${selected?.id === ex.id ? "bg-blue-50/50" : ""}`}>
                    <td className="px-3 py-2 font-mono">#{ex.id}</td>
                    <td className="px-3 py-2">{ex.module}</td>
                    <td className="px-3 py-2"><StatusBadge value={ex.category} /></td>
                    <td className="px-3 py-2"><StatusBadge value={ex.risk_level} /></td>
                    <td className="px-3 py-2 font-medium text-navy-900 max-w-[240px] truncate">{ex.title}</td>
                    <td className="px-3 py-2 text-right font-semibold">₹ {formatInr(ex.tax_diff)}</td>
                    <td className="px-3 py-2"><StatusBadge value={ex.status} /></td>
                    <td className="px-3 py-2 text-right">
                      <button
                        onClick={() => {
                          setSelected(ex);
                          setAssignedTo(ex.assigned_to_id ? String(ex.assigned_to_id) : "");
                        }}
                        className="text-blue-700 hover:underline font-medium"
                      >
                        Review
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {selected && (
          <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3 h-fit">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-xs font-mono text-slate-500">Exception #{selected.id}</div>
                <h3 className="text-sm font-bold text-navy-900">{selected.title}</h3>
              </div>
              <button onClick={() => setSelected(null)} className="text-xs text-slate-500 hover:text-slate-800">Close</button>
            </div>
            <div className="flex gap-1.5 flex-wrap">
              <StatusBadge value={selected.category} />
              <StatusBadge value={selected.risk_level} />
              <StatusBadge value={selected.status} />
            </div>
            <p className="text-xs text-slate-700 bg-slate-50 p-2.5 rounded border border-slate-200">{selected.reason}</p>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="p-2 bg-slate-50 rounded">
                <div className="text-slate-500">Taxable Diff</div>
                <div className="font-semibold">₹ {formatInr(selected.amount_diff)}</div>
              </div>
              <div className="p-2 bg-slate-50 rounded">
                <div className="text-slate-500">Tax Diff</div>
                <div className="font-semibold">₹ {formatInr(selected.tax_diff)}</div>
              </div>
            </div>
            <div className="text-[11px] text-slate-500 font-mono bg-slate-50 p-2 rounded overflow-x-auto">
              Source Refs: {JSON.stringify(selected.source_refs_json)}
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Assign Reviewer / Preparer</label>
              <select value={assignedTo} onChange={(e) => setAssignedTo(e.target.value)} className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs bg-white">
                <option value="">Unassigned</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>{u.full_name} ({u.role})</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Resolution / Reviewer Comment</label>
              <textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs" placeholder="Enter audit remarks..." />
            </div>

            <div className="flex flex-wrap gap-1.5">
              <button onClick={() => handleTransition("IN_REVIEW")} className="px-2.5 py-1.5 rounded bg-sky-600 text-white text-xs font-medium">
                Send to Review
              </button>
              {isReviewerOrAdmin && (
                <>
                  <button onClick={() => handleTransition("ACCEPTED")} className="px-2.5 py-1.5 rounded bg-emerald-600 text-white text-xs font-medium">
                    Accept
                  </button>
                  <button onClick={() => handleTransition("RESOLVED")} className="px-2.5 py-1.5 rounded bg-navy-900 text-white text-xs font-medium">
                    Resolve
                  </button>
                  <button onClick={() => handleTransition("REJECTED")} className="px-2.5 py-1.5 rounded bg-rose-600 text-white text-xs font-medium">
                    Reject
                  </button>
                  <button onClick={() => handleTransition("REOPENED")} className="px-2.5 py-1.5 rounded bg-amber-600 text-white text-xs font-medium">
                    Reopen
                  </button>
                </>
              )}
            </div>

            <div className="pt-2 border-t border-slate-100 space-y-1">
              <div className="text-xs font-semibold text-slate-700">Resolution History</div>
              {selected.history.map((h) => (
                <div key={h.id} className="text-[11px] text-slate-600">
                  • <strong>{h.to_status}</strong> {h.comment ? `— ${h.comment}` : ""} ({new Date(h.created_at).toLocaleString()})
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
