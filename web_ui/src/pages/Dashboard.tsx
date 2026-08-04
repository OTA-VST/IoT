import { useQuery } from "@tanstack/react-query";
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer,
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Legend,
} from "recharts";
import { fetchStats, fetchInspections, triggerRetrain } from "../api";
import { formatDistanceToNow } from "date-fns";
import { ja } from "date-fns/locale";

const COLORS = { OK: "#43a047", NG: "#e53935" };

export default function Dashboard() {
  const stats = useQuery({ queryKey: ["stats"], queryFn: fetchStats });
  const recent = useQuery({
    queryKey: ["recent-inspections"],
    queryFn: () => fetchInspections({ page_size: 20 }),
  });

  const handleRetrain = async () => {
    if (!confirm("再学習をトリガーしますか？")) return;
    try {
      await triggerRetrain();
      alert("再学習トリガーを送信しました");
    } catch {
      alert("送信に失敗しました");
    }
  };

  return (
    <div className="page">
      <h1 style={{ marginBottom: "1rem" }}>ダッシュボード</h1>

      {/* KPI cards */}
      <div className="stat-grid">
        <div className="stat-card ok">
          <div className="label">合計検査数</div>
          <div className="value">{stats.data?.total ?? "…"}</div>
        </div>
        <div className="stat-card ok">
          <div className="label">OK</div>
          <div className="value">{stats.data?.ok ?? "…"}</div>
        </div>
        <div className={`stat-card ${(stats.data?.ng_rate ?? 0) > 0.1 ? "danger" : "warning"}`}>
          <div className="label">NG</div>
          <div className="value">{stats.data?.ng ?? "…"}</div>
        </div>
        <div className={`stat-card ${(stats.data?.ng_rate ?? 0) > 0.1 ? "danger" : "ok"}`}>
          <div className="label">NG率</div>
          <div className="value">
            {stats.data ? `${(stats.data.ng_rate * 100).toFixed(1)}%` : "…"}
          </div>
        </div>
        <div className={`stat-card ${(stats.data?.needs_review ?? 0) > 10 ? "warning" : "ok"}`}>
          <div className="label">要レビュー</div>
          <div className="value">{stats.data?.needs_review ?? "…"}</div>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem" }}>
        {/* Pie chart */}
        <div className="card">
          <h2>OK / NG 比率</h2>
          {stats.data && (
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie
                  data={[
                    { name: "OK", value: stats.data.ok },
                    { name: "NG", value: stats.data.ng },
                  ]}
                  cx="50%" cy="50%" outerRadius={80}
                  dataKey="value" label={({ name, percent }) =>
                    `${name} ${(percent * 100).toFixed(0)}%`}
                >
                  {["OK", "NG"].map((key) => (
                    <Cell key={key} fill={COLORS[key as keyof typeof COLORS]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Recent defect bar chart */}
        <div className="card">
          <h2>直近 20 件 - 欠陥分布</h2>
          {recent.data && (() => {
            const counts: Record<string, number> = {};
            for (const r of recent.data) {
              counts[r.defect_class] = (counts[r.defect_class] ?? 0) + 1;
            }
            const data = Object.entries(counts).map(([name, count]) => ({ name, count }));
            return (
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={data}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#1a73e8" />
                </BarChart>
              </ResponsiveContainer>
            );
          })()}
        </div>
      </div>

      {/* Retrain button */}
      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>再学習</h2>
        <button onClick={handleRetrain} style={{ background: "#1a73e8", color: "#fff", border: "none", padding: "0.5rem 1.25rem", borderRadius: "4px" }}>
          手動トリガー
        </button>
      </div>

      {/* Recent inspections */}
      <div className="card">
        <h2>直近の検査結果</h2>
        {recent.isLoading && <div className="loading">読み込み中…</div>}
        {recent.data && (
          <table>
            <thead>
              <tr>
                <th>ID</th><th>ライン</th><th>結果</th><th>欠陥</th>
                <th>信頼度</th><th>推論日時</th>
              </tr>
            </thead>
            <tbody>
              {recent.data.map((r) => (
                <tr key={r.id}>
                  <td>{r.id}</td>
                  <td>{r.line_id}</td>
                  <td><span className={`badge ${r.result.toLowerCase()}`}>{r.result}</span></td>
                  <td>{r.defect_class}</td>
                  <td>{(r.confidence * 100).toFixed(1)}%</td>
                  <td title={r.timestamp_inferred}>
                    {formatDistanceToNow(new Date(r.timestamp_inferred), { addSuffix: true, locale: ja })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
