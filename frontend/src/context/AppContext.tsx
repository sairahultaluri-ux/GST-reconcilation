import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, clearStoredTokens, getStoredToken, setStoredTokens } from "../api/client";
import type { Client, ClientGstin, ReconciliationRun, User } from "../types";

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
  runs: ReconciliationRun[];
  selectedRun: ReconciliationRun | null;
  setSelectedClientId: (id: number | null) => void;
  setSelectedGstinId: (id: number | null) => void;
  setFinancialYear: (fy: string) => void;
  setTaxPeriod: (tp: string) => void;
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
  const [financialYear, setFinancialYear] = useState<string>("2025-26");
  const [taxPeriod, setTaxPeriod] = useState<string>("042025");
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
        runs,
        selectedRun,
        setSelectedClientId,
        setSelectedGstinId,
        setFinancialYear,
        setTaxPeriod,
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
