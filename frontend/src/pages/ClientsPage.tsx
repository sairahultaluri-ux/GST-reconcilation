import React, { useState } from "react";
import { Building2, Plus, Search } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";

export const ClientsPage: React.FC = () => {
  const { clients, refreshClients, setSelectedClientId, user } = useApp();
  const [search, setSearch] = useState("");
  const [legalName, setLegalName] = useState("");
  const [tradeName, setTradeName] = useState("");
  const [pan, setPan] = useState("");
  const [defaultFy, setDefaultFy] = useState("2025-26");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);

  const canEdit = user?.role === "admin" || user?.role === "preparer";

  const filtered = clients.filter(
    (c) =>
      c.legal_name.toLowerCase().includes(search.toLowerCase()) ||
      (c.pan || "").toLowerCase().includes(search.toLowerCase())
  );

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (editingId) {
        await apiRequest(`/clients/${editingId}`, {
          method: "PATCH",
          body: JSON.stringify({ legal_name: legalName, trade_name: tradeName || null, pan: pan || null, default_fy: defaultFy, notes: notes || null }),
        });
      } else {
        const created = await apiRequest("/clients", {
          method: "POST",
          body: JSON.stringify({ legal_name: legalName, trade_name: tradeName || null, pan: pan || null, default_fy: defaultFy, notes: notes || null }),
        });
        setSelectedClientId(created.id);
      }
      setLegalName("");
      setTradeName("");
      setPan("");
      setNotes("");
      setEditingId(null);
      await refreshClients();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900">Client Master</h1>
          <p className="text-xs text-slate-500">Tenant-isolated client workspaces with PAN, Financial Year, and multi-GSTIN support.</p>
        </div>
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-2.5 top-2" />
          <input
            type="text"
            placeholder="Search legal name or PAN..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-8 pr-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white w-64"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {canEdit && (
          <form onSubmit={handleSave} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3 h-fit">
            <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
              <Plus className="w-4 h-4 text-blue-600" />
              {editingId ? "Edit Client" : "Add New Client"}
            </h2>
            {error && <div className="p-2 bg-red-50 border border-red-200 text-xs text-red-700 rounded">{error}</div>}
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Legal Name *</label>
              <input
                required
                value={legalName}
                onChange={(e) => setLegalName(e.target.value)}
                className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs"
                placeholder="e.g. Bharat Components Pvt Ltd"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Trade Name</label>
              <input
                value={tradeName}
                onChange={(e) => setTradeName(e.target.value)}
                className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">PAN</label>
                <input
                  maxLength={10}
                  value={pan}
                  onChange={(e) => setPan(e.target.value.toUpperCase())}
                  className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs font-mono"
                  placeholder="AABCU9603R"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Default FY</label>
                <select
                  value={defaultFy}
                  onChange={(e) => setDefaultFy(e.target.value)}
                  className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs bg-white"
                >
                  <option value="2024-25">2024-25</option>
                  <option value="2025-26">2025-26</option>
                  <option value="2026-27">2026-27</option>
                </select>
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Engagement Notes</label>
              <textarea
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs"
              />
            </div>
            <div className="flex gap-2">
              <button
                type="submit"
                disabled={saving}
                className="flex-1 bg-navy-900 hover:bg-navy-800 text-white text-xs font-medium py-2 rounded-lg"
              >
                {saving ? "Saving..." : editingId ? "Update Client" : "Create Client"}
              </button>
              {editingId && (
                <button
                  type="button"
                  onClick={() => {
                    setEditingId(null);
                    setLegalName("");
                    setTradeName("");
                    setPan("");
                    setNotes("");
                  }}
                  className="px-3 py-2 border border-slate-300 rounded-lg text-xs"
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        )}

        <div className={`${canEdit ? "lg:col-span-2" : "lg:col-span-3"} bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden`}>
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
              <tr>
                <th className="px-4 py-2.5 text-left">Legal / Trade Name</th>
                <th className="px-3 py-2.5 text-left">PAN</th>
                <th className="px-3 py-2.5 text-left">Default FY</th>
                <th className="px-3 py-2.5 text-center">GSTINs</th>
                <th className="px-3 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-400">
                    No clients found. Create a client or load Demo Mode from Dashboard.
                  </td>
                </tr>
              ) : (
                filtered.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <div className="font-semibold text-navy-900 flex items-center gap-2">
                        <Building2 className="w-3.5 h-3.5 text-slate-400" />
                        {c.legal_name}
                        {c.is_demo && <StatusBadge value="DEMO" />}
                      </div>
                      {c.trade_name && <div className="text-[11px] text-slate-500 ml-5">{c.trade_name}</div>}
                    </td>
                    <td className="px-3 py-2.5 font-mono">{c.pan || "-"}</td>
                    <td className="px-3 py-2.5">{c.default_fy}</td>
                    <td className="px-3 py-2.5 text-center font-semibold">{c.gstins.length}</td>
                    <td className="px-3 py-2.5 text-right space-x-2">
                      <button
                        onClick={() => setSelectedClientId(c.id)}
                        className="text-blue-700 hover:underline font-medium"
                      >
                        Select
                      </button>
                      {canEdit && (
                        <button
                          onClick={() => {
                            setEditingId(c.id);
                            setLegalName(c.legal_name);
                            setTradeName(c.trade_name || "");
                            setPan(c.pan || "");
                            setDefaultFy(c.default_fy);
                            setNotes(c.notes || "");
                          }}
                          className="text-slate-600 hover:underline"
                        >
                          Edit
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
