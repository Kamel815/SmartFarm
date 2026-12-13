import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./contexts/AuthContext";
import { LanguageProvider } from "./contexts/LanguageContext";
import { RealtimeProvider } from "./contexts/RealtimeContext";
import { ToastProvider } from "./contexts/ToastContext";
import { AppShell } from "./layouts/AppShell";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { FarmsPlantsPage } from "./pages/FarmsPlantsPage";
import { PlantDetailsPage } from "./pages/PlantDetailsPage";
import { LiveSensorsPage } from "./pages/LiveSensorsPage";
import { RobotControlPage } from "./pages/RobotControlPage";
import { IrrigationPage } from "./pages/IrrigationPage";
import { ReportsAnalyticsPage } from "./pages/ReportsAnalyticsPage";
import { NotificationsSettingsPage } from "./pages/NotificationsSettingsPage";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 5000 } },
});

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F8FAFC] text-sm text-slate-500">
        Loading SmartFarm...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
};

const PublicOnlyRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (user) return <Navigate to="/" replace />;
  return <>{children}</>;
};

export const App: React.FC = () => (
  <QueryClientProvider client={queryClient}>
    <LanguageProvider>
      <ToastProvider>
        <AuthProvider>
          <RealtimeProvider>
            <BrowserRouter>
              <Routes>
                <Route
                  path="/login"
                  element={
                    <PublicOnlyRoute>
                      <LoginPage />
                    </PublicOnlyRoute>
                  }
                />
                <Route
                  path="/"
                  element={
                    <ProtectedRoute>
                      <AppShell />
                    </ProtectedRoute>
                  }
                >
                  <Route index element={<DashboardPage />} />
                  <Route path="farms" element={<FarmsPlantsPage />} />
                  <Route path="plants/:plantId" element={<PlantDetailsPage />} />
                  <Route path="sensors" element={<LiveSensorsPage />} />
                  <Route path="robot" element={<RobotControlPage />} />
                  <Route path="irrigation" element={<IrrigationPage />} />
                  <Route path="reports" element={<ReportsAnalyticsPage />} />
                  <Route path="notifications" element={<NotificationsSettingsPage />} />
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </BrowserRouter>
          </RealtimeProvider>
        </AuthProvider>
      </ToastProvider>
    </LanguageProvider>
  </QueryClientProvider>
);

export default App;
