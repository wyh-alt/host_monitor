import { Navigate, Route, Routes } from "react-router-dom";
import { TopBar } from "../shared/shell";
import { useLiveOverview } from "../shared/hooks";
import { OverviewPage } from "./pages/Overview";
import { HostDetailPage } from "./pages/HostDetail";

export default function App() {
  const live = useLiveOverview();
  return (
    <>
      <TopBar connected={live.connected} />
      <main className="page">
        <Routes>
          <Route path="/" element={<OverviewPage live={live} />} />
          <Route path="/host/:id" element={<HostDetailPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </>
  );
}
