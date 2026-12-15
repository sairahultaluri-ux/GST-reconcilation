import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AppProvider, useApp } from "./context/AppContext";
import { ClientsPage } from "./pages/ClientsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ExceptionCentrePage } from "./pages/ExceptionCentrePage";
import { GstinManagementPage } from "./pages/GstinManagementPage";
import { Gstr1Vs3bPage } from "./pages/Gstr1Vs3BPage";
import { Gstr2bVsPrPage } from "./pages/Gstr2BVsPrPage";
import { Gstr9Page } from "./pages/Gstr9Page";
import { HistoryPage } from "./pages/HistoryPage";
import { ItcReconciliationPage } from "./pages/ItcReconciliationPage";
import { LoginPage } from "./pages/LoginPage";
import { ReconciliationWorkspacePage } from "./pages/ReconciliationWorkspacePage";
import { ReportsPage } from "./pages/ReportsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TeamManagementPage } from "./pages/TeamManagementPage";
import { UploadCentrePage } from "./pages/UploadCentrePage";

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loadingAuth } = useApp();
  if (loadingAuth) {
    return <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading workspace...</div>;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<LoginPage initialMode="register" />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="clients" element={<ClientsPage />} />
            <Route path="gstins" element={<GstinManagementPage />} />
            <Route path="uploads" element={<UploadCentrePage />} />
            <Route path="reconciliation" element={<ReconciliationWorkspacePage />} />
            <Route path="reconciliation/1-vs-3b" element={<Gstr1Vs3bPage />} />
            <Route path="reconciliation/2b-vs-pr" element={<Gstr2bVsPrPage />} />
            <Route path="reconciliation/itc" element={<ItcReconciliationPage />} />
            <Route path="reconciliation/gstr9" element={<Gstr9Page />} />
            <Route path="exceptions" element={<ExceptionCentrePage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="history" element={<HistoryPage />} />
            <Route path="team" element={<TeamManagementPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
};

export default App;
