import React, { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  BarChart3,
  Building2,
  Calculator,
  ChevronLeft,
  ChevronRight,
  FileCheck2,
  FileSpreadsheet,
  GitCompare,
  History,
  Layers,
  LayoutDashboard,
  LogOut,
  PlayCircle,
  Settings,
  ShieldAlert,
  UploadCloud,
  Users,
} from "lucide-react";
import { useApp } from "../context/AppContext";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/clients", label: "Clients", icon: Building2 },
  { to: "/gstins", label: "GSTIN Management", icon: Layers },
  { to: "/uploads", label: "Upload Centre", icon: UploadCloud },
  { to: "/reconciliation", label: "Reconciliation Workspace", icon: PlayCircle },
  { to: "/reconciliation/1-vs-3b", label: "GSTR-1 vs 3B", icon: GitCompare },
  { to: "/reconciliation/2b-vs-pr", label: "GSTR-2B vs Purchase", icon: FileCheck2 },
  { to: "/reconciliation/itc", label: "ITC Reconciliation", icon: Calculator },
  { to: "/reconciliation/gstr9", label: "GSTR-9 Annual", icon: BarChart3 },
  { to: "/exceptions", label: "Exception Centre", icon: AlertTriangle },
  { to: "/reports", label: "Reports", icon: FileSpreadsheet },
  { to: "/history", label: "History", icon: History },
  { to: "/team", label: "Team Management", icon: Users },
  { to: "/settings", label: "Settings", icon: Settings },
];

const TAX_PERIOD_OPTIONS = [
  { value: "042025", label: "Apr 2025 (042025)" },
  { value: "052025", label: "May 2025 (052025)" },
  { value: "062025", label: "Jun 2025 (062025)" },
  { value: "072025", label: "Jul 2025 (072025)" },
  { value: "082025", label: "Aug 2025 (082025)" },
  { value: "092025", label: "Sep 2025 (092025)" },
  { value: "102025", label: "Oct 2025 (102025)" },
  { value: "112025", label: "Nov 2025 (112025)" },
  { value: "122025", label: "Dec 2025 (122025)" },
  { value: "012026", label: "Jan 2026 (012026)" },
  { value: "022026", label: "Feb 2026 (022026)" },
  { value: "032026", label: "Mar 2026 (032026)" },
];

export const Layout: React.FC = () => {
  const [collapsed, setCollapsed] = useState(false);
  const navigate = useNavigate();
  const {
    user,
    clients,
    selectedClient,
    selectedGstin,
    financialYear,
    taxPeriod,
    setSelectedClientId,
    setSelectedGstinId,
    setFinancialYear,
    setTaxPeriod,
    logout,
  } = useApp();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside
        className={`${
          collapsed ? "w-16" : "w-64"
        } bg-navy-900 text-slate-100 flex flex-col transition-all duration-200 shrink-0 border-r border-navy-800`}
      >
        <div className="h-14 flex items-center justify-between px-3 border-b border-navy-800">
          {!collapsed && (
            <div className="flex items-center gap-2 overflow-hidden">
              <div className="w-7 h-7 rounded bg-blue-600 flex items-center justify-center font-bold text-xs text-white shrink-0">
                CA
              </div>
              <div className="truncate">
                <div className="text-sm font-semibold leading-tight">GST Audit Pro</div>
                <div className="text-[10px] text-slate-300 uppercase tracking-wider">Reconciliation Suite</div>
              </div>
            </div>
          )}
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="p-1.5 rounded hover:bg-navy-800 text-slate-300 hover:text-white"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto py-3 space-y-0.5 px-2">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/reconciliation"}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-2.5 py-2 rounded-md text-xs font-medium transition-colors ${
                  isActive
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-navy-800 hover:text-white"
                }`
              }
              title={collapsed ? label : undefined}
            >
              <Icon className="w-4 h-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t border-navy-800 text-xs">
          {!collapsed && user && (
            <div className="mb-2">
              <div className="font-medium text-white truncate">{user.full_name}</div>
              <div className="text-[11px] text-blue-300 uppercase tracking-wide">{user.role}</div>
            </div>
          )}
          <button
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-2.5 py-1.5 rounded bg-navy-800 hover:bg-navy-700 text-slate-200 text-xs font-medium"
          >
            <LogOut className="w-3.5 h-3.5" />
            {!collapsed && <span>Sign Out</span>}
          </button>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Engagement Context Bar */}
        <header className="bg-white border-b border-slate-200 px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <div>
              <label className="block text-[10px] font-semibold uppercase text-slate-500">Client Workspace</label>
              <select
                aria-label="Active Client"
                value={selectedClient?.id ?? ""}
                onChange={(e) => setSelectedClientId(e.target.value ? Number(e.target.value) : null)}
                className="text-xs border border-slate-300 rounded px-2.5 py-1.5 bg-white font-medium min-w-[210px]"
              >
                {clients.length === 0 && <option value="">No clients assigned</option>}
                {clients.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.is_demo ? `[DEMO] ${c.legal_name}` : c.legal_name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[10px] font-semibold uppercase text-slate-500">GSTIN</label>
              <select
                aria-label="Active GSTIN"
                value={selectedGstin?.id ?? ""}
                onChange={(e) => setSelectedGstinId(e.target.value ? Number(e.target.value) : null)}
                className="text-xs border border-slate-300 rounded px-2.5 py-1.5 bg-white font-mono min-w-[200px]"
              >
                {!selectedClient?.gstins.length && <option value="">No GSTINs</option>}
                {selectedClient?.gstins.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.gstin} ({g.state_name})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[10px] font-semibold uppercase text-slate-500">Financial Year</label>
              <select
                aria-label="Financial Year"
                value={financialYear}
                onChange={(e) => setFinancialYear(e.target.value)}
                className="text-xs border border-slate-300 rounded px-2.5 py-1.5 bg-white"
              >
                <option value="2024-25">FY 2024-25</option>
                <option value="2025-26">FY 2025-26</option>
                <option value="2026-27">FY 2026-27</option>
              </select>
            </div>

            <div>
              <label className="block text-[10px] font-semibold uppercase text-slate-500">Tax Period</label>
              <select
                aria-label="Tax Period"
                value={taxPeriod}
                onChange={(e) => setTaxPeriod(e.target.value)}
                className="text-xs border border-slate-300 rounded px-2.5 py-1.5 bg-white"
              >
                {TAX_PERIOD_OPTIONS.map((p) => (
                  <option key={p.value} value={p.value}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {selectedClient?.is_demo && (
            <div className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-100 border border-amber-300 text-amber-900 text-xs font-semibold">
              <ShieldAlert className="w-3.5 h-3.5" />
              DEMO MODE — Sample Data Only
            </div>
          )}
        </header>

        <main className="flex-1 p-5 overflow-y-auto">
          <Outlet />
        </main>

        <footer className="bg-white border-t border-slate-200 px-5 py-2 text-[11px] text-slate-500 flex flex-wrap justify-between gap-2">
          <span>
            Disclaimer: This platform assists reconciliation and audit working preparation; it does not replace CA professional judgment or GST portal filing validation.
          </span>
          <span>Decimal Precision Engine • Client-Isolated Vault</span>
        </footer>
      </div>
    </div>
  );
};
