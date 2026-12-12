import React, { useState } from "react";
import { GitCompare } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useApp } from "../context/AppContext";

export const HistoryPage: React.FC = () => {
  const { runs, setSelectedRunId } = useApp();
  const [runA, setRunA] = useState<string>("");
  const [runB, setRunB] = useState<string>("");
  const [comparison, setComparison] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  const handleCompare = async () => {
    if (!runA || !runB) return;
    setError(null);
    try {
      const res = await apiRequest(`/reconciliation/runs/compare?run_a_id=${runA}&run_b_id=${runB}`);
      setComparison(res);
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-navy-900">Run History & Version Comparison</h1>
        <p className="text-xs text-slate-500">Every reconciliation run is preserved immutably without silent overwriting. Compare runs to inspect changed source files and variance deltas.</p>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm flex flex-wrap items-end gap-3">
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Baseline Run (A)</label>
          <select value={runA} onChange={(e) => setRunA(e.target.value)} className="border border-slate-300 rounded px-2.5 py-1.5 text-xs bg-white">
            <option value="">Select Run A</option>
            {runs.map((r) => (
              <option key={r.id} value={r.id}>Run #{r.run_number} ({r.tax_period} • {r.run_type})</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Comparison Run (B)</label>
          <select value={runB} onChange={(e) => setRunB(e.target.value)} className="border border-slate-300 rounded px-2.5 py-1.5 text-xs bg-white">
            <option value="">Select Run B</option>
            {runs.map((r) => (
              <option key={r.id} value={r.id}>Run #{r.run_number} ({r.tax_period} • {r.run_type})</option>
            ))}
          </select>
        </div>
        <button
          onClick={handleCompare}
          disabled={!runA || !runB}
          className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-navy-900 text-white text-xs font-semibold disabled:opacity-50"
        >
          <GitCompare className="w-3.5 h-3.5" /> Compare Runs
        </button>
      </div>

      {error && <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-700">{error}</div>}

      {comparison && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3">
          <h2 className="text-sm font-semibold text-navy-900">
            Comparison: Run #{comparison.run_a_number} vs Run #{comparison.run_b_number}
          </h2>
          <div className="text-xs">
            <strong>Changed Source Files:</strong>{" "}
            {comparison.changed_source_files.length === 0
              ? "Identical source file hashes."
              : JSON.stringify(comparison.changed_source_files)}
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">
            {Object.entries(comparison.metric_deltas).map(([k, v]: any) => (
              <div key={k} className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                <div className="text-slate-500">{k.replace(/_/g, " ")}</div>
                <div className="font-semibold">A: {v.run_a} → B: {v.run_b}</div>
                <div className="text-[11px] text-blue-700">Delta: {v.delta}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-600 uppercase text-[11px]">
            <tr>
              <th className="px-4 py-2.5 text-left">Run</th>
              <th className="px-3 py-2.5 text-left">Period</th>
              <th className="px-3 py-2.5 text-left">Type</th>
              <th className="px-3 py-2.5 text-left">Status</th>
              <th className="px-3 py-2.5 text-left">Source Files Snapshot</th>
              <th className="px-3 py-2.5 text-left">Timestamp</th>
              <th className="px-3 py-2.5 text-right">Load</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {runs.map((r) => (
              <tr key={r.id} className="hover:bg-slate-50">
                <td className="px-4 py-2.5 font-semibold">Run #{r.run_number}</td>
                <td className="px-3 py-2.5 font-mono">{r.tax_period}</td>
                <td className="px-3 py-2.5">{r.run_type}</td>
                <td className="px-3 py-2.5"><StatusBadge value={r.status} /></td>
                <td className="px-3 py-2.5 text-[11px] text-slate-600">
                  {Object.entries(r.input_files_snapshot_json || {})
                    .map(([rt, fl]: any) => `${rt}: ${fl.map((x: any) => x.filename).join(", ")}`)
                    .join(" | ") || "None"}
                </td>
                <td className="px-3 py-2.5 text-slate-500">{new Date(r.created_at).toLocaleString()}</td>
                <td className="px-3 py-2.5 text-right">
                  <button onClick={() => setSelectedRunId(r.id)} className="text-blue-700 hover:underline font-medium">
                    Set Active
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
