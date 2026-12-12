import React, { useState } from "react";
import { Layers, Plus } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";

export const GstinManagementPage: React.FC = () => {
  const { selectedClient, refreshClients, setSelectedGstinId, user } = useApp();
  const [gstin, setGstin] = useState("");
  const [regType, setRegType] = useState("Regular");
  const [freq, setFreq] = useState("Monthly");
  const [isPrimary, setIsPrimary] = useState(false);
  const [verifyChecksum, setVerifyChecksum] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const canEdit = user?.role === "admin" || user?.role === "preparer";

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedClient) return;
    setSaving(true);
    setError(null);
    try {
      const created = await apiRequest(`/clients/${selectedClient.id}/gstins`, {
        method: "POST",
        body: JSON.stringify({
          gstin: gstin.trim().toUpperCase(),
          registration_type: regType,
          filing_frequency: freq,
          is_primary: isPrimary,
          verify_checksum: verifyChecksum,
        }),
      });
      setGstin("");
      setIsPrimary(false);
      await refreshClients();
      setSelectedGstinId(created.id);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  if (!selectedClient) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-sm text-slate-500">Select or create a client first.</div>;
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-navy-900">GSTIN Management — {selectedClient.legal_name}</h1>
        <p className="text-xs text-slate-500">Manage multiple state registrations per client with automatic GSTIN format, state code & Mod-36 checksum validation.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {canEdit && (
          <form onSubmit={handleAdd} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3 h-fit">
            <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
              <Plus className="w-4 h-4 text-blue-600" /> Register Client GSTIN
            </h2>
            {error && <div className="p-2 bg-red-50 border border-red-200 text-xs text-red-700 rounded">{error}</div>}
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">15-Character GSTIN *</label>
              <input
                required
                minLength={15}
                maxLength={15}
                value={gstin}
                onChange={(e) => setGstin(e.target.value.toUpperCase())}
                className="w-full border border-slate-300 rounded px-2.5 py-1.5 text-xs font-mono"
                placeholder="27AABCU9603R1ZM"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Registration Type</label>
                <select value={regType} onChange={(e) => setRegType(e.target.value)} className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs bg-white">
                  <option value="Regular">Regular</option>
                  <option value="SEZ">SEZ</option>
                  <option value="Composition">Composition</option>
                  <option value="ISD">ISD</option>
                  <option value="Casual">Casual</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Filing Frequency</label>
                <select value={freq} onChange={(e) => setFreq(e.target.value)} className="w-full border border-slate-300 rounded px-2 py-1.5 text-xs bg-white">
                  <option value="Monthly">Monthly</option>
                  <option value="QRMP">QRMP</option>
                </select>
              </div>
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input type="checkbox" checked={isPrimary} onChange={(e) => setIsPrimary(e.target.checked)} />
              Set as primary GSTIN
            </label>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input type="checkbox" checked={verifyChecksum} onChange={(e) => setVerifyChecksum(e.target.checked)} />
              Enforce Mod-36 check-digit validation
            </label>
            <button type="submit" disabled={saving} className="w-full bg-navy-900 hover:bg-navy-800 text-white text-xs font-medium py-2 rounded-lg">
              {saving ? "Validating & Saving..." : "Add GSTIN"}
            </button>
          </form>
        )}

        <div className={`${canEdit ? "lg:col-span-2" : "lg:col-span-3"} bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden`}>
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
              <tr>
                <th className="px-4 py-2.5 text-left">GSTIN</th>
                <th className="px-3 py-2.5 text-left">State</th>
                <th className="px-3 py-2.5 text-left">Registration</th>
                <th className="px-3 py-2.5 text-left">Frequency</th>
                <th className="px-3 py-2.5 text-left">Primary</th>
                <th className="px-3 py-2.5 text-right">Select</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {selectedClient.gstins.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                    No GSTINs registered for this client yet.
                  </td>
                </tr>
              ) : (
                selectedClient.gstins.map((g) => (
                  <tr key={g.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 font-mono font-semibold text-navy-900 flex items-center gap-2">
                      <Layers className="w-3.5 h-3.5 text-blue-600" />
                      {g.gstin}
                    </td>
                    <td className="px-3 py-2.5">
                      {g.state_code} — {g.state_name}
                    </td>
                    <td className="px-3 py-2.5">{g.registration_type}</td>
                    <td className="px-3 py-2.5">{g.filing_frequency}</td>
                    <td className="px-3 py-2.5">{g.is_primary ? <StatusBadge value="PRIMARY" /> : "-"}</td>
                    <td className="px-3 py-2.5 text-right">
                      <button onClick={() => setSelectedGstinId(g.id)} className="text-blue-700 hover:underline font-medium">
                        Switch Active
                      </button>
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
