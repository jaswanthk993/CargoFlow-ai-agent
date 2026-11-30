import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import { AuthProvider, useAuth } from '@/context/AuthContext';
import { AgentActivityPage } from '@/pages/AgentActivityPage';
import { ApprovalsPage } from '@/pages/ApprovalsPage';
import { AuditLogsPage } from '@/pages/AuditLogsPage';
import { CorrectiveActionsPage } from '@/pages/CorrectiveActionsPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { DocumentsPage } from '@/pages/DocumentsPage';
import { ExceptionDetailPage } from '@/pages/ExceptionDetailPage';
import { ExceptionsPage } from '@/pages/ExceptionsPage';
import { LoginPage } from '@/pages/LoginPage';
import { SettingsPage } from '@/pages/SettingsPage';
import { ShipmentDetailPage } from '@/pages/ShipmentDetailPage';
import { ShipmentsPage } from '@/pages/ShipmentsPage';

const queryClient = new QueryClient();

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
        Verifying session...
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return <>{children}</>;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <AppShell />
                </ProtectedRoute>
              }
            >
              <Route index element={<Navigate to="/dashboard" replace />} />
              <Route path="dashboard" element={<DashboardPage />} />
              <Route path="shipments" element={<ShipmentsPage />} />
              <Route path="shipments/:shipmentId" element={<ShipmentDetailPage />} />
              <Route path="documents" element={<DocumentsPage />} />
              <Route path="exceptions" element={<ExceptionsPage />} />
              <Route path="exceptions/:exceptionId" element={<ExceptionDetailPage />} />
              <Route path="agents" element={<AgentActivityPage />} />
              <Route path="approvals" element={<ApprovalsPage />} />
              <Route path="actions" element={<CorrectiveActionsPage />} />
              <Route path="audit" element={<AuditLogsPage />} />
              <Route path="settings" element={<SettingsPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
