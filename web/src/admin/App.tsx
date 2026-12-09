import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./lib/context";
import { AdminShell } from "./layout/AdminShell";
import { LoginPage } from "./pages/Login";
import { HostsPage } from "./pages/Hosts";
import { ApprovalsPage } from "./pages/Approvals";
import { ApiKeysPage } from "./pages/ApiKeys";
import { SettingsPage } from "./pages/Settings";
import { AuditPage } from "./pages/Audit";

export default function App() {
  const { session, loading } = useAuth();

  if (loading || !session) {
    return <div className="admin-boot">正在校验管理会话…</div>;
  }

  if (!session.authenticated) {
    return <LoginPage />;
  }

  return (
    <Routes>
      <Route element={<AdminShell />}>
        <Route index element={<Navigate to="/hosts" replace />} />
        <Route path="hosts" element={<HostsPage />} />
        <Route path="approvals" element={<ApprovalsPage />} />
        <Route path="api-keys" element={<ApiKeysPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="*" element={<Navigate to="/hosts" replace />} />
      </Route>
    </Routes>
  );
}
