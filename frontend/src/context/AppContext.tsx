import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, clearStoredTokens, getStoredToken, setStoredTokens } from "../api/client";
import type { Client, ClientGstin, ReconciliationRun, User } from "../types";

export interface TaxPeriodOption {
  value: string;
  label: string;
  shortLabel: string;
}

const FY_MONTHS: Array<{ month: string; short: string }> = [
  { month: "04", short: "Apr" },
  { month: "05", short: "May" },
  { month: "06", short: "Jun" },
  { month: "07", short: "Jul" },
  { month: "08", short: "Aug" },
  { month: "09", short: "Sep" },
  { month: "10", short: "Oct" },
  { month: "11", short: "Nov" },
  { month: "12", short: "Dec" },
  { month: "01", short: "Jan" },
  { month: "02", short: "Feb" },
  { month: "03", short: "Mar" },
];

export function getTaxPeriodOptions(fy: string): TaxPeriodOption[] {
  const m = /^(\d{4})-(\d{2})$/.exec((fy || "2025-26").trim());
  const startYear = m ? Number(m[1]) : 2025;
  return FY_MONTHS.map(({ month, short }) => {
    const yr = Number(month) >= 4 ? startYear : startYear + 1;
    const val = `${month}${yr}`;
    return {
      value: val,
      label: `${short} ${yr} (${val})`,
      shortLabel: `${short} ${yr}`,
    };
  });
}

export function formatTaxPeriodsSummary(periods: string[], fy: string): string {
  const opts = getTaxPeriodOptions(fy);
  const byVal = new Map(opts.map((o, idx) => [o.value, { ...o, idx }]));
  const ordered = periods.filter((p) => byVal.has(p));
  if (ordered.length === 0) return opts[0]?.label || periods[0] || "";
  if (ordered.length === 1) {
    return byVal.get(ordered[0])?.label || ordered[0];
  }
  const indices = ordered.map((p) => byVal.get(p)!.idx).sort((a, b) => a - b);
  const isContiguous = indices.every((v, i) => i === 0 || v === indices[i - 1] + 1);
  if (isContiguous) {
    const first = opts[indices[0]];
    const last = opts[indices[indices.length - 1]];
    return `${first.shortLabel} – ${last.shortLabel} (${indices.length} mos)`;
  }
  if (ordered.length <= 3) {
    return ordered.map((p) => byVal.get(p)?.shortLabel.split(" ")[0] || p).join(", ");
  }
  return `${ordered.length} months selected`;
}

export interface RegisterPayload {
  full_name: string;
  email: string;
  password: string;
  legal_name?: string;
  gstin?: string;
  default_fy?: string;
}

interface AppContextValue {
  user: User | null;
  loadingAuth: boolean;
  clients: Client[];
  selectedClient: Client | null;
  selectedGstin: ClientGstin | null;
  financialYear: string;
  taxPeriod: string;
  selectedTaxPeriods: string[];
  runs: ReconciliationRun[];
  selectedRun: ReconciliationRun | null;
  setSelectedClientId: (id: number | null) => void;
  setSelectedGstinId: (id: number | null) => void;
  setFinancialYear: (fy: string) => void;
  setTaxPeriod: (tp: string) => void;
  setSelectedTaxPeriods: (periods: string[]) => void;
  toggleTaxPeriod: (tp: string) => void;
  setSelectedRunId: (id: number | null) => void;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: () => Promise<void>;
  refreshClients: () => Promise<Client[]>;
  refreshRuns: () => Promise<ReconciliationRun[]>;
  activateDemoMode: () => Promise<void>;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loadingAuth, setLoadingAuth] = useState(true);
  const [clients, setClients] = useState<Client[]>([]);
  const [selectedClientId, setSelectedClientId] = useState<number | null>(null);
  const [selectedGstinId, setSelectedGstinId] = useState<number | null>(null);
  const [financialYear, setFinancialYearState] = useState<string>("2025-26");
  const [selectedTaxPeriods, setSelectedTaxPeriodsState] = useState<string[]>(["042025"]);
  const taxPeriod = selectedTaxPeriods[0] || "042025";

  const sortToFyOrder = useCallback((periods: string[], fy: string): string[] => {
    const opts = getTaxPeriodOptions(fy);
    const order = new Map(opts.map((o, idx) => [o.value, idx]));
    const unique = Array.from(new Set(periods)).filter((p) => order.has(p));
    unique.sort((a, b) => (order.get(a) ?? 0) - (order.get(b) ?? 0));
    return unique.length > 0 ? unique : [opts[0].value];
  }, []);

  const setFinancialYear = useCallback(
    (newFy: string) => {
      setFinancialYearState(newFy);
      const newOpts = getTaxPeriodOptions(newFy);
      const validSet = new Set(newOpts.map((o) => o.value));
      setSelectedTaxPeriodsState((prev) => {
        if (prev.length > 0 && prev.every((p) => validSet.has(p))) return prev;
        const m = /^(\d{4})-(\d{2})$/.exec(newFy.trim());
        const startYear = m ? Number(m[1]) : 2025;
        const remapped = prev.map((p) => {
          const mo = p.slice(0, 2);
          const yr = Number(mo) >= 4 ? startYear : startYear + 1;
          return `${mo}${yr}`;
        });
        return sortToFyOrder(remapped, newFy);
      });
    },
    [sortToFyOrder]
  );

  const setSelectedTaxPeriods = useCallback(
    (periods: string[]) => {
      setSelectedTaxPeriodsState(sortToFyOrder(periods, financialYear));
    },
    [financialYear, sortToFyOrder]
  );

  const setTaxPeriod = useCallback(
    (tp: string) => {
      setSelectedTaxPeriodsState(sortToFyOrder([tp], financialYear));
    },
    [financialYear, sortToFyOrder]
  );

  const toggleTaxPeriod = useCallback(
    (tp: string) => {
      setSelectedTaxPeriodsState((prev) => {
        if (prev.includes(tp)) {
          if (prev.length <= 1) return prev;
          return sortToFyOrder(
            prev.filter((p) => p !== tp),
            financialYear
          );
        }
        return sortToFyOrder([...prev, tp], financialYear);
      });
    },
    [financialYear, sortToFyOrder]
  );
  const [runs, setRuns] = useState<ReconciliationRun[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);

  const refreshClients = useCallback(async (): Promise<Client[]> => {
    const list = await apiRequest<Client[]>("/clients");
    setClients(list);
    setSelectedClientId((prev) => {
      if (prev && list.some((c) => c.id === prev)) return prev;
      return list[0]?.id ?? null;
    });
    return list;
  }, []);

  const selectedClient = clients.find((c) => c.id === selectedClientId) ?? null;

  useEffect(() => {
    if (!selectedClient) {
      setSelectedGstinId(null);
      return;
    }
    const gstins = selectedClient.gstins || [];
    setSelectedGstinId((prev) => {
      if (prev && gstins.some((g) => g.id === prev)) return prev;
      const primary = gstins.find((g) => g.is_primary) ?? gstins[0];
      return primary?.id ?? null;
    });
    if (selectedClient.default_fy) {
      setFinancialYear(selectedClient.default_fy);
    }
  }, [selectedClient]);

  const selectedGstin = selectedClient?.gstins.find((g) => g.id === selectedGstinId) ?? null;

  const refreshRuns = useCallback(async (): Promise<ReconciliationRun[]> => {
    if (!selectedClientId) {
      setRuns([]);
      setSelectedRunId(null);
      return [];
    }
    const params = new URLSearchParams({ client_id: String(selectedClientId) });
    if (selectedGstinId) params.set("gstin_id", String(selectedGstinId));
    const list = await apiRequest<ReconciliationRun[]>(`/reconciliation/runs?${params.toString()}`);
    setRuns(list);
    setSelectedRunId((prev) => {
      if (prev && list.some((r) => r.id === prev)) return prev;
      return list[0]?.id ?? null;
    });
    return list;
  }, [selectedClientId, selectedGstinId]);

  useEffect(() => {
    if (user && selectedClientId) {
      refreshRuns().catch(() => {});
    } else {
      setRuns([]);
      setSelectedRunId(null);
    }
  }, [user, selectedClientId, selectedGstinId, refreshRuns]);

  useEffect(() => {
    const init = async () => {
      if (!getStoredToken()) {
        setLoadingAuth(false);
        return;
      }
      try {
        const me = await apiRequest<User>("/auth/me");
        setUser(me);
        await refreshClients();
      } catch {
        clearStoredTokens();
        setUser(null);
      } finally {
        setLoadingAuth(false);
      }
    };
    init();
  }, [refreshClients]);

  const login = async (email: string, password: string) => {
    const res = await apiRequest<{ access_token: string; refresh_token: string; user: User }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setStoredTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    await refreshClients();
  };

  const register = async (payload: RegisterPayload) => {
    const res = await apiRequest<{ access_token: string; refresh_token: string; user: User }>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setStoredTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    await refreshClients();
  };

  const logout = async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    clearStoredTokens();
    setUser(null);
    setClients([]);
    setSelectedClientId(null);
    setSelectedGstinId(null);
    setRuns([]);
  };

  const activateDemoMode = async () => {
    const demoClient = await apiRequest<Client>("/settings/demo-seed", { method: "POST" });
    await refreshClients();
    setSelectedClientId(demoClient.id);
    if (demoClient.gstins[0]) {
      setSelectedGstinId(demoClient.gstins[0].id);
    }
    setTaxPeriod("042025");
    setFinancialYear("2025-26");
  };

  const selectedRun = runs.find((r) => r.id === selectedRunId) ?? null;

  return (
    <AppContext.Provider
      value={{
        user,
        loadingAuth,
        clients,
        selectedClient,
        selectedGstin,
        financialYear,
        taxPeriod,
        selectedTaxPeriods,
        runs,
        selectedRun,
        setSelectedClientId,
        setSelectedGstinId,
        setFinancialYear,
        setTaxPeriod,
        setSelectedTaxPeriods,
        toggleTaxPeriod,
        setSelectedRunId,
        login,
        register,
        logout,
        refreshClients,
        refreshRuns,
        activateDemoMode,
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
