import { Routes, Route, NavLink } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import Dashboard from "./pages/Dashboard";
import InspectionList from "./pages/InspectionList";
import ReviewQueue from "./pages/ReviewQueue";
import LineStats from "./pages/LineStats";
import { ToastContainer, showToast } from "./components/Toast";
import { useWebSocket, type WsEvent } from "./hooks/useWebSocket";

export default function App() {
  const queryClient = useQueryClient();

  useWebSocket((event: WsEvent) => {
    if (event.type === "inspection" && event.data) {
      const d = event.data as {
        result: string; defect_class: string; line_id: string; confidence: number;
      };
      // Invalidate queries so any open page refetches silently
      queryClient.invalidateQueries({ queryKey: ["stats"] });
      queryClient.invalidateQueries({ queryKey: ["recent-inspections"] });
      queryClient.invalidateQueries({ queryKey: ["inspections"] });

      if (d.result === "NG") {
        showToast(
          `🔴 NG 検出: ${d.defect_class} [${d.line_id}] (${(d.confidence * 100).toFixed(1)}%)`,
          "danger",
        );
      }
    }
  });

  return (
    <>
      <nav>
        <span className="brand">🔬 IoT 外観検査</span>
        <NavLink to="/" end className={({ isActive }) => isActive ? "active" : ""}>ダッシュボード</NavLink>
        <NavLink to="/inspections" className={({ isActive }) => isActive ? "active" : ""}>検査履歴</NavLink>
        <NavLink to="/review" className={({ isActive }) => isActive ? "active" : ""}>レビューキュー</NavLink>
        <NavLink to="/lines" className={({ isActive }) => isActive ? "active" : ""}>ライン統計</NavLink>
      </nav>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/inspections" element={<InspectionList />} />
        <Route path="/review" element={<ReviewQueue />} />
        <Route path="/lines" element={<LineStats />} />
      </Routes>
      <ToastContainer />
    </>
  );
}
