import React, { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  BarChart3,
  Building2,
  Calculator,
  Calendar,
  Check,
  ChevronDown,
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
import { formatTaxPeriodsSummary, getTaxPeriodOptions, useApp } from "../context/AppContext";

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

export const Layout: React.FC = () => {
  const [collapsed, setCollapsed] = useState(false);
  const [periodMenuOpen, setPeriodMenuOpen] = useState(false);
  const periodMenuRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const {
    user,
    clients,
    selectedClient,
    selectedGstin,
    financialYear,
    selectedTaxPeriods,
    setSelectedClientId,
    setSelectedGstinId,
    setFinancialYear,
    setTaxPeriod,
    setSelectedTaxPeriods,
    toggleTaxPeriod,
    logout,
  } = useApp();

  const periodOptions = getTaxPeriodOptions(financialYear);
  const periodSummary = formatTaxPeriodsSummary(selectedTaxPeriods, financialYear);

  useEffect(() => {
    if (!periodMenuOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (periodMenuRef.current && !periodMenuRef.current.contains(e.target as Node)) {
        setPeriodMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [periodMenuOpen]);

  const applySlice = (startIdx: number, endIdx: number) => {
    setSelectedTaxPeriods(periodOptions.slice(startIdx, endIdx).map((o) => o.value));
  };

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

            <div className="relative" ref={periodMenuRef}>
              <label className="block text-[10px] font-semibold uppercase text-slate-500">Tax Period(s)</label>
              <button
                type="button"
                aria-label="Tax Period"
                onClick={() => setPeriodMenuOpen((o) => !o)}
                className="text-xs border border-slate-300 rounded px-2.5 py-1.5 bg-white hover:bg-slate-50 flex items-center justify-between gap-2 min-w-[205px] font-medium text-slate-800"
              >
                <span className="flex items-center gap-1.5 truncate">
                  <Calendar className="w-3.5 h-3.5 text-blue-600 shrink-0" />
                  <span className="truncate">{periodSummary}</span>
                </span>
                <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
              </button>

              {periodMenuOpen && (
                <div className="absolute left-0 mt-1 w-72 bg-white border border-slate-200 rounded-xl shadow-lg z-50 p-3 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold uppercase text-slate-500">
                      Select 1 or More Months ({financialYear})
                    </span>
                    <button
                      type="button"
                      onClick={() => setPeriodMenuOpen(false)}
                      className="text-[11px] text-blue-700 font-semibold hover:underline"
                    >
                      Done
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-1">
                    {[
                      { label: "Q1 (Apr–Jun)", s: 0, e: 3 },
                      { label: "Q2 (Jul–Sep)", s: 3, e: 6 },
                      { label: "Apr–Sep (H1)", s: 0, e: 6 },
                      { label: "Q3 (Oct–Dec)", s: 6, e: 9 },
                      { label: "Q4 (Jan–Mar)", s: 9, e: 12 },
                      { label: "All 12 Mos", s: 0, e: 12 },
                    ].map((preset) => (
                      <button
                        key={preset.label}
                        type="button"
                        onClick={() => applySlice(preset.s, preset.e)}
                        className="px-2 py-1 text-[11px] font-medium rounded border border-slate-200 bg-slate-50 hover:bg-blue-50 hover:border-blue-300 text-slate-700"
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>

                  <div className="max-h-60 overflow-y-auto divide-y divide-slate-100 border border-slate-100 rounded-lg">
                    {periodOptions.map((opt) => {
                      const checked = selectedTaxPeriods.includes(opt.value);
                      return (
                        <div
                          key={opt.value}
                          className={`flex items-center justify-between px-2.5 py-1.5 text-xs ${
                            checked ? "bg-blue-50/60" : "hover:bg-slate-50"
                          }`}
                        >
                          <button
                            type="button"
                            onClick={() => toggleTaxPeriod(opt.value)}
                            className="flex items-center gap-2 flex-1 text-left"
                          >
                            <span
                              className={`w-4 h-4 rounded border flex items-center justify-center ${
                                checked
                                  ? "bg-blue-600 border-blue-600 text-white"
                                  : "border-slate-300 bg-white"
                              }`}
                            >
                              {checked && <Check className="w-3 h-3" />}
                            </span>
                            <span className="font-medium text-slate-800">{opt.label}</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setTaxPeriod(opt.value);
                              setPeriodMenuOpen(false);
                            }}
                            className="text-[10px] text-slate-400 hover:text-blue-700 font-semibold px-1.5 py-0.5 rounded hover:bg-blue-50"
                            title={`Select only ${opt.shortLabel}`}
                          >
                            Only
                          </button>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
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
