import React, { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useApp } from "../context/AppContext";

export const SettingsPage: React.FC = () => {
  const { user } = useApp();
  const [rules, setRules] = useState<any[]>([]);
  const [profiles, setProfiles] = useState<any[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);

  useEffect(() => {
    apiRequest("/settings/rules").then(setRules).catch(() => {});
    apiRequest("/settings/mapping-profiles").then(setProfiles).catch(() => {});
    if (user?.role === "admin" || user?.role === "reviewer") {
      apiRequest("/settings/audit-logs?limit=50").then(setAuditLogs).catch(() => {});
    }
  }, [user?.role]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-navy-900">GST Rules, Table Mappings & Audit Trail</h1>
        <p className="text-xs text-slate-500">Versioned, effective-dated GST rule configurations, column mappings, and immutable security/audit logs.</p>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3">
        <h2 className="text-sm font-semibold text-navy-900">Active GST Rule Versions & Table Mappings</h2>
        {rules.map((r) => (
          <div key={r.id} className="p-3 border border-slate-200 rounded-lg bg-slate-50 space-y-1.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-bold text-navy-900">{r.version_code} — {r.name}</span>
              <span className="font-mono text-slate-600">Effective from {r.effective_from}</span>
            </div>
            <div className="text-slate-600">Source Reference: {r.source_reference}</div>
            <pre className="p-2 bg-white border border-slate-200 rounded text-[11px] overflow-x-auto max-h-60">
              {JSON.stringify(r.config_json, null, 2)}
            </pre>
          </div>
        ))}
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3">
        <h2 className="text-sm font-semibold text-navy-900">Configured Tabular Mapping Profiles</h2>
        {profiles.map((p) => (
          <div key={p.id} className="p-3 border border-slate-200 rounded-lg text-xs space-y-1">
            <div className="font-semibold text-navy-900">{p.name} ({p.return_type})</div>
            <pre className="p-2 bg-slate-50 rounded text-[11px] overflow-x-auto">
              {JSON.stringify(p.column_map_json, null, 2)}
            </pre>
          </div>
        ))}
      </div>

      {(user?.role === "admin" || user?.role === "reviewer") && (
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200">
            <h2 className="text-sm font-semibold text-navy-900">Immutable Audit Logs (Latest 50)</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
                <tr>
                  <th className="px-3 py-2 text-left">Timestamp</th>
                  <th className="px-3 py-2 text-left">Action</th>
                  <th className="px-3 py-2 text-left">Entity</th>
                  <th className="px-3 py-2 text-left">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditLogs.map((l) => (
                  <tr key={l.id}>
                    <td className="px-3 py-2 text-slate-500 whitespace-nowrap">{new Date(l.created_at).toLocaleString()}</td>
                    <td className="px-3 py-2 font-mono font-medium">{l.action}</td>
                    <td className="px-3 py-2">{l.entity_type} #{l.entity_id}</td>
                    <td className="px-3 py-2">{l.summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
