import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchInspections } from "../api";
import { format } from "date-fns";

const PAGE_SIZE = 30;

export default function InspectionList() {
  const [page, setPage] = useState(1);
  const [filterResult, setFilterResult] = useState<"" | "OK" | "NG">("");
  const [filterLine, setFilterLine] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["inspections", page, filterResult, filterLine],
    queryFn: () =>
      fetchInspections({
        page,
        page_size: PAGE_SIZE,
        result: filterResult || undefined,
        line_id: filterLine || undefined,
      }),
  });

  return (
    <div className="page">
      <h1 style={{ marginBottom: "1rem" }}>検査履歴</h1>

      {/* Filters */}
      <div className="card" style={{ display: "flex", gap: "1rem", alignItems: "center" }}>
        <label>
          結果：
          <select value={filterResult} onChange={(e) => { setFilterResult(e.target.value as "" | "OK" | "NG"); setPage(1); }}
            style={{ marginLeft: "0.4rem", padding: "0.25rem" }}>
            <option value="">すべて</option>
            <option value="OK">OK</option>
            <option value="NG">NG</option>
          </select>
        </label>
        <label>
          ライン：
          <input value={filterLine} onChange={(e) => { setFilterLine(e.target.value); setPage(1); }}
            placeholder="例: line1" style={{ marginLeft: "0.4rem", padding: "0.25rem 0.5rem" }} />
        </label>
      </div>

      <div className="card">
        {isLoading && <div className="loading">読み込み中…</div>}
        {isError && <div className="error">取得に失敗しました</div>}
        {data && (
          <>
            <table>
              <thead>
                <tr>
                  <th>ID</th><th>デバイス</th><th>ライン</th>
                  <th>結果</th><th>欠陥種別</th><th>信頼度</th>
                  <th>要レビュー</th><th>推論日時</th>
                </tr>
              </thead>
              <tbody>
                {data.map((r) => (
                  <tr key={r.id}>
                    <td>{r.id}</td>
                    <td>{r.device_id}</td>
                    <td>{r.line_id}</td>
                    <td><span className={`badge ${r.result.toLowerCase()}`}>{r.result}</span></td>
                    <td>{r.defect_class}</td>
                    <td>{(r.confidence * 100).toFixed(1)}%</td>
                    <td>{r.needs_review ? <span className="badge review">要</span> : "–"}</td>
                    <td>{format(new Date(r.timestamp_inferred), "MM/dd HH:mm:ss")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="pagination">
              <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page === 1}>
                ← 前
              </button>
              <span>ページ {page}</span>
              <button onClick={() => setPage((p) => p + 1)} disabled={(data.length ?? 0) < PAGE_SIZE}>
                次 →
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
