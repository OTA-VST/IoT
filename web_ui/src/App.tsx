import { Routes, Route, NavLink } from "react-router-dom";
import Dashboard from "./pages/Dashboard";
import InspectionList from "./pages/InspectionList";
import ReviewQueue from "./pages/ReviewQueue";
import LineStats from "./pages/LineStats";

export default function App() {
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
    </>
  );
}
