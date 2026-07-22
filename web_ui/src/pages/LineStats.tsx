import { useQuery } from "@tanstack/react-query";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell,
} from "recharts";
import { fetchLineStats, fetchCameraStats } from "../api";
import { format } from "date-fns";

export default function LineStats() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["line-stats"],
    queryFn: fetchLineStats,
  });
  const cameraQuery = useQuery({
    queryKey: ["camera-stats"],
    queryFn: fetchCameraStats,
  });

  return (
    <div className="page">
      <h1 style={{ marginBottom: "1rem" }}>ライン統計（過去 24 時間）</h1>

      {isLoading && <div className="loading">読み込み中…</div>}
      {isError && <div className="error">取得に失敗しました（/api/stats/lines が未実装の可能性）</div>}

      {data && (
        <>
          {/* NG Rate bar chart */}
          <div className="card">
            <h2>ライン別 NG 率 (%)</h2>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data} layout="vertical" margin={{ left: 40 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" domain={[0, 100]} unit="%" />
                <YAxis type="category" dataKey="line_id" width={80} />
                <Tooltip formatter={(v: number) => `${v.toFixed(2)}%`} />
                <Bar dataKey="ng_rate_pct" name="NG率">
                  {data.map((entry) => (
                    <Cell
                      key={entry.line_id}
                      fill={entry.ng_rate_pct > 10 ? "#e53935" : entry.ng_rate_pct > 5 ? "#fb8c00" : "#43a047"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Summary table */}
          <div className="card">
            <h2>ライン一覧</h2>
            <table>
              <thead>
                <tr>
                  <th>ライン ID</th><th>合計</th><th>OK</th><th>NG</th>
                  <th>NG 率</th><th>最終検査</th>
                </tr>
              </thead>
              <tbody>
                {data.map((r) => (
                  <tr key={r.line_id}>
                    <td><strong>{r.line_id}</strong></td>
                    <td>{r.total_count}</td>
                    <td>{r.total_count - r.ng_count}</td>
                    <td>{r.ng_count}</td>
                    <td>
                      <span
                        style={{
                          color: r.ng_rate_pct > 10 ? "#c62828" : r.ng_rate_pct > 5 ? "#e65100" : "#2e7d32",
                          fontWeight: 600,
                        }}
                      >
                        {r.ng_rate_pct.toFixed(2)}%
                      </span>
                    </td>
                    <td>
                      {r.last_inspected_at
                        ? format(new Date(r.last_inspected_at), "MM/dd HH:mm:ss")
                        : "–"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {/* Camera breakdown — shown when multiple cameras are detected */}
      {cameraQuery.data && cameraQuery.data.length > 0 && (
        <div className="card">
          <h2>カメラ別 NG 率（過去 24 時間）</h2>
          <table>
            <thead>
              <tr>
                <th>ライン</th><th>カメラ</th><th>合計</th><th>NG</th>
                <th>NG 率</th><th>要レビュー</th><th>最終検査</th>
              </tr>
            </thead>
            <tbody>
              {cameraQuery.data.map((r) => (
                <tr key={`${r.line_id}-${r.camera_id}`}>
                  <td>{r.line_id}</td>
                  <td><strong>{r.camera_id}</strong></td>
                  <td>{r.total_count}</td>
                  <td>{r.ng_count}</td>
                  <td>
                    <span style={{
                      color: r.ng_rate_pct > 10 ? "#c62828" : r.ng_rate_pct > 5 ? "#e65100" : "#2e7d32",
                      fontWeight: 600,
                    }}>
                      {r.ng_rate_pct?.toFixed(2) ?? "–"}%
                    </span>
                  </td>
                  <td>{r.needs_review_count ?? 0}</td>
                  <td>
                    {r.last_inspected_at
                      ? format(new Date(r.last_inspected_at), "MM/dd HH:mm:ss")
                      : "–"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
