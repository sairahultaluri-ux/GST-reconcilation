import React, { useEffect, useState } from "react";
import { Download, FileCheck, UploadCloud } from "lucide-react";
import { apiRequest, downloadAuthorizedFile } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { formatTaxPeriodsSummary, useApp } from "../context/AppContext";
import type { UploadedFile } from "../types";

export const UploadCentrePage: React.FC = () => {
  const { selectedClient, selectedGstin, financialYear, taxPeriod, selectedTaxPeriods, user } = useApp();
  const [returnType, setReturnType] = useState("GSTR1");
  const [file, setFile] = useState<File | null>(null);
  const [uploads, setUploads] = useState<UploadedFile[]>([]);
  const [profiles, setProfiles] = useState<any[]>([]);
  const [profileId, setProfileId] = useState<string>("");
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedLogFile, setSelectedLogFile] = useState<UploadedFile | null>(null);

  const canUpload = user?.role === "admin" || user?.role === "preparer";

  const loadUploads = async () => {
    if (!selectedClient) return;
    const params = new URLSearchParams({ client_id: String(selectedClient.id) });
    if (selectedGstin) params.set("gstin_id", String(selectedGstin.id));
    const data = await apiRequest<UploadedFile[]>(`/uploads?${params.toString()}`);
    setUploads(data);
  };

  useEffect(() => {
    loadUploads().catch(() => {});
    apiRequest("/settings/mapping-profiles").then(setProfiles).catch(() => {});
  }, [selectedClient?.id, selectedGstin?.id]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedClient || !selectedGstin || !file) return;
    setUploading(true);
    setError(null);
    setMessage(null);
    try {
      const fd = new FormData();
      fd.append("client_id", String(selectedClient.id));
      fd.append("gstin_id", String(selectedGstin.id));
      fd.append("return_type", returnType);
      fd.append("tax_period", taxPeriod);
      if (selectedTaxPeriods.length > 0) {
        fd.append("tax_periods", selectedTaxPeriods.join(","));
      }
      if (profileId) fd.append("mapping_profile_id", profileId);
      fd.append("file", file);

      const res = await apiRequest<UploadedFile[]>("/uploads", { method: "POST", body: fd });
      const summary = res
        .map((r) => `${r.original_filename} (${r.tax_period}): ${r.status} (${r.row_count} rows)`)
        .join(" | ");
      setMessage(summary);
      setFile(null);
      await loadUploads();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  if (!selectedClient || !selectedGstin) {
    return <div className="p-6 bg-white rounded-xl border border-slate-200 text-sm text-slate-500">Select a Client and GSTIN to upload return files.</div>;
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-navy-900">Upload Centre</h1>
        <p className="text-xs text-slate-500">
          Supported formats: GSTN Portal JSON (GSTR-1, GSTR-3B, GSTR-2B), Excel (.xlsx), CSV (.csv), and ZIP archives of supported files. Originals are preserved immutably with SHA-256 duplicate detection.
        </p>
      </div>

      {canUpload && (
        <form onSubmit={handleUpload} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Return / Source Type</label>
              <select
                value={returnType}
                onChange={(e) => setReturnType(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs bg-white"
              >
                <option value="GSTR1">GSTR-1 (JSON / XLSX / CSV / ZIP)</option>
                <option value="GSTR3B">GSTR-3B (JSON / XLSX / CSV / ZIP)</option>
                <option value="GSTR2B">GSTR-2B (JSON / XLSX / CSV / ZIP)</option>
                <option value="PURCHASE_REGISTER">Purchase Register (XLSX / CSV / ZIP)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Column Mapping Profile (Tabular)</label>
              <select
                value={profileId}
                onChange={(e) => setProfileId(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-2.5 py-2 text-xs bg-white"
              >
                <option value="">Default GST/ERP Mapping</option>
                {profiles.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Select File (.json, .xlsx, .csv, .zip)</label>
              <input
                type="file"
                accept=".json,.xlsx,.csv,.zip"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="w-full text-xs border border-slate-300 rounded-lg px-2 py-1.5 bg-slate-50"
              />
            </div>

            <button
              type="submit"
              disabled={!file || uploading}
              className="bg-navy-900 hover:bg-navy-800 disabled:opacity-50 text-white text-xs font-semibold px-4 py-2.5 rounded-lg flex items-center justify-center gap-2"
            >
              <UploadCloud className="w-4 h-4" />
              {uploading
                ? "Validating & Parsing..."
                : `Upload (${formatTaxPeriodsSummary(selectedTaxPeriods, financialYear)})`}
            </button>
          </div>

          {selectedTaxPeriods.length > 1 && (
            <div className="p-2.5 rounded-lg bg-blue-50 border border-blue-200 text-[11px] text-blue-900">
              <strong>Multi-month mode ({selectedTaxPeriods.length} months):</strong> Consolidated Purchase Register files will be split automatically across{" "}
              <span className="font-mono">{selectedTaxPeriods.join(", ")}</span> by invoice date, and portal JSON/ZIP returns will route to matching selected months.
            </div>
          )}

          {message && <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">{message}</div>}
          {error && <div className="p-2.5 rounded bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>}
        </form>
      )}

      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-navy-900">Upload History & Processing Logs ({selectedGstin.gstin})</h2>
          <span className="text-xs text-slate-500">{uploads.length} files</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
              <tr>
                <th className="px-3 py-2 text-left">ID</th>
                <th className="px-3 py-2 text-left">Filename</th>
                <th className="px-3 py-2 text-left">Type</th>
                <th className="px-3 py-2 text-left">Period</th>
                <th className="px-3 py-2 text-left">Format</th>
                <th className="px-3 py-2 text-right">Rows</th>
                <th className="px-3 py-2 text-left">Status</th>
                <th className="px-3 py-2 text-left">SHA-256</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {uploads.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-slate-400">
                    No files uploaded for this GSTIN yet.
                  </td>
                </tr>
              ) : (
                uploads.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-mono">#{u.id}</td>
                    <td className="px-3 py-2 font-medium text-navy-900">{u.original_filename}</td>
                    <td className="px-3 py-2">{u.return_type}</td>
                    <td className="px-3 py-2 font-mono">{u.tax_period}</td>
                    <td className="px-3 py-2">{u.file_format}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{u.row_count}</td>
                    <td className="px-3 py-2">
                      <StatusBadge value={u.status} />
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px] text-slate-500">{u.sha256_hash.slice(0, 12)}…</td>
                    <td className="px-3 py-2 text-right space-x-2 whitespace-nowrap">
                      <button
                        onClick={() => setSelectedLogFile(u)}
                        className="text-blue-700 hover:underline font-medium"
                      >
                        Logs
                      </button>
                      <button
                        onClick={() => downloadAuthorizedFile(`/uploads/${u.id}/download`, u.original_filename)}
                        className="inline-flex items-center gap-1 text-slate-600 hover:underline"
                      >
                        <Download className="w-3 h-3" /> Original
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selectedLogFile && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
              <FileCheck className="w-4 h-4 text-blue-600" /> Processing Log — {selectedLogFile.original_filename}
            </h3>
            <button onClick={() => setSelectedLogFile(null)} className="text-xs text-slate-500 hover:text-slate-800">
              Close
            </button>
          </div>
          {selectedLogFile.validation_errors_json.length > 0 && (
            <div className="p-2.5 bg-red-50 border border-red-200 rounded text-xs text-red-800 space-y-1">
              <div className="font-semibold">Validation Errors / Warnings:</div>
              {selectedLogFile.validation_errors_json.map((e, i) => (
                <div key={i}>• {e}</div>
              ))}
            </div>
          )}
          <div className="p-2.5 bg-slate-50 border border-slate-200 rounded text-xs text-slate-700 space-y-1">
            <div className="font-semibold">Processing Steps:</div>
            {selectedLogFile.processing_logs_json.map((l, i) => (
              <div key={i}>• {l}</div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
