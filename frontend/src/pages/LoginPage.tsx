import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Lock, ShieldCheck, UserPlus } from "lucide-react";
import { useApp } from "../context/AppContext";

interface LoginPageProps {
  initialMode?: "login" | "register";
}

export const LoginPage: React.FC<LoginPageProps> = ({ initialMode = "login" }) => {
  const { login, register } = useApp();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">(initialMode);

  // Sign-in state
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  // Registration state
  const [fullName, setFullName] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [legalName, setLegalName] = useState("");
  const [gstin, setGstin] = useState("");
  const [defaultFy, setDefaultFy] = useState("2025-26");

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setMode(initialMode);
    setError(null);
  }, [initialMode]);

  const switchMode = (next: "login" | "register") => {
    setMode(next);
    setError(null);
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate("/dashboard");
    } catch (err: any) {
      setError(err.message || "Sign-in failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegisterSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (regPassword.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }
    if (regPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    const cleanGstin = gstin.trim().toUpperCase();
    if (cleanGstin && cleanGstin.length !== 15) {
      setError("GSTIN must be exactly 15 characters when provided.");
      return;
    }

    setSubmitting(true);
    try {
      await register({
        full_name: fullName.trim(),
        email: regEmail.trim(),
        password: regPassword,
        legal_name: legalName.trim() || undefined,
        gstin: cleanGstin || undefined,
        default_fy: defaultFy,
      });
      navigate("/dashboard");
    } catch (err: any) {
      setError(err.message || "Registration failed");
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

        <div className="grid grid-cols-2 border-b border-slate-200 bg-slate-50/70">
          <button
            type="button"
            onClick={() => switchMode("login")}
            className={`py-3 text-xs font-semibold flex items-center justify-center gap-1.5 border-b-2 transition-colors ${
              mode === "login"
                ? "border-navy-900 text-navy-900 bg-white"
                : "border-transparent text-slate-500 hover:text-slate-700"
            }`}
          >
            <Lock className="w-3.5 h-3.5" />
            Sign In
          </button>
          <button
            type="button"
            onClick={() => switchMode("register")}
            className={`py-3 text-xs font-semibold flex items-center justify-center gap-1.5 border-b-2 transition-colors ${
              mode === "register"
                ? "border-navy-900 text-navy-900 bg-white"
                : "border-transparent text-slate-500 hover:text-slate-700"
            }`}
          >
            <UserPlus className="w-3.5 h-3.5" />
            Register
          </button>
        </div>

        {mode === "login" ? (
          <form onSubmit={handleLoginSubmit} className="p-6 space-y-4">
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
                placeholder="you@company.in"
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
                placeholder="Enter your password"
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

            <p className="text-center text-xs text-slate-600">
              New to the platform?{" "}
              <button
                type="button"
                onClick={() => switchMode("register")}
                className="text-blue-700 hover:underline font-semibold"
              >
                Create an account
              </button>
            </p>

            <div className="pt-3 border-t border-slate-100">
              <p className="text-[11px] font-semibold uppercase text-slate-400 mb-2">
                Sample Audit Team Accounts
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
        ) : (
          <form onSubmit={handleRegisterSubmit} className="p-6 space-y-3.5">
            {error && (
              <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700 font-medium">
                {error}
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
                placeholder="Rahul Sharma"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Work Email</label>
              <input
                type="email"
                required
                value={regEmail}
                onChange={(e) => setRegEmail(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
                placeholder="you@company.in"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={regPassword}
                  onChange={(e) => setRegPassword(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
                  placeholder="Min 8 chars"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Confirm Password</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
                  placeholder="Re-enter password"
                />
              </div>
            </div>

            <div className="pt-2 border-t border-slate-100 space-y-3">
              <p className="text-[11px] font-semibold uppercase text-slate-400">
                Workspace Setup (Optional)
              </p>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Business / Client Legal Name
                </label>
                <input
                  type="text"
                  value={legalName}
                  onChange={(e) => setLegalName(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-600"
                  placeholder="e.g. Acme Trading Pvt Ltd"
                />
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div className="col-span-2">
                  <div className="flex items-center justify-between mb-1">
                    <label className="block text-xs font-semibold text-slate-700">Primary GSTIN</label>
                    <span className="text-[10px] text-slate-400">{gstin.length}/15</span>
                  </div>
                  <input
                    type="text"
                    maxLength={15}
                    value={gstin}
                    onChange={(e) => setGstin(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""))}
                    className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm font-mono uppercase focus:outline-none focus:ring-2 focus:ring-blue-600"
                    placeholder="27AAAAA0000A1Z5"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Default FY</label>
                  <select
                    value={defaultFy}
                    onChange={(e) => setDefaultFy(e.target.value)}
                    className="w-full border border-slate-300 rounded-lg px-2 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-600"
                  >
                    <option value="2024-25">2024-25</option>
                    <option value="2025-26">2025-26</option>
                    <option value="2026-27">2026-27</option>
                  </select>
                </div>
              </div>
              <p className="text-[11px] text-slate-500">
                Leave GSTIN blank to set up clients later, or enter your 15-character GSTIN to create your isolated workspace right away.
              </p>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full bg-navy-900 hover:bg-navy-800 text-white font-medium text-sm py-2.5 rounded-lg flex items-center justify-center gap-2 disabled:opacity-60"
            >
              <UserPlus className="w-4 h-4" />
              {submitting ? "Creating account..." : "Create Account & Sign In"}
            </button>

            <p className="text-center text-xs text-slate-600">
              Already registered?{" "}
              <button
                type="button"
                onClick={() => switchMode("login")}
                className="text-blue-700 hover:underline font-semibold"
              >
                Sign in here
              </button>
            </p>
          </form>
        )}
      </div>
      <p className="mt-4 text-[11px] text-slate-500 text-center max-w-md">
        Assists GST reconciliation and working preparation only. Does not file returns or replace professional judgment.
      </p>
    </div>
  );
};
