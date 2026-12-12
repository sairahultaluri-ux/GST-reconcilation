import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Lock, ShieldCheck } from "lucide-react";
import { useApp } from "../context/AppContext";

export const LoginPage: React.FC = () => {
  const { login } = useApp();
  const navigate = useNavigate();
  const [email, setEmail] = useState("admin@gstaudit.in");
  const [password, setPassword] = useState("Admin@1234");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/dashboard");
    } catch (err: any) {
      setError(err.message || "Sign-in failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col justify-center items-center p-4">
      <div className="w-full max-w-md bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <div className="bg-navy-900 px-6 py-5 text-white">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-blue-600 flex items-center justify-center">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold">GST Audit & Reconciliation</h1>
              <p className="text-xs text-slate-300">Multi-Client CA Practice Platform</p>
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700 font-medium">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Work Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
              placeholder="ca@firm.in"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full bg-navy-900 hover:bg-navy-800 text-white font-medium text-sm py-2.5 rounded-lg flex items-center justify-center gap-2 disabled:opacity-60"
          >
            <Lock className="w-4 h-4" />
            {submitting ? "Signing in..." : "Sign In"}
          </button>

          <div className="pt-3 border-t border-slate-100">
            <p className="text-[11px] font-semibold uppercase text-slate-400 mb-2">
              Local Seeded Accounts (Dev Testing)
            </p>
            <div className="grid grid-cols-3 gap-1.5 text-[11px]">
              {[
                { label: "Admin", e: "admin@gstaudit.in", p: "Admin@1234" },
                { label: "Preparer", e: "preparer@gstaudit.in", p: "Preparer@1234" },
                { label: "Reviewer", e: "reviewer@gstaudit.in", p: "Reviewer@1234" },
              ].map((cred) => (
                <button
                  key={cred.label}
                  type="button"
                  onClick={() => {
                    setEmail(cred.e);
                    setPassword(cred.p);
                  }}
                  className="px-2 py-1.5 rounded border border-slate-200 hover:bg-slate-50 text-slate-700 font-medium"
                >
                  {cred.label}
                </button>
              ))}
            </div>
          </div>
        </form>
      </div>
      <p className="mt-4 text-[11px] text-slate-500 text-center max-w-md">
        Assists GST reconciliation and working preparation only. Does not file returns or replace professional judgment.
      </p>
    </div>
  );
};
