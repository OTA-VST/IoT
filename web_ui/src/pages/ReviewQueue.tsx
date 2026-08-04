import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchInspections } from "../api";
import { format } from "date-fns";

const PAGE_SIZE = 20;

export default function ReviewQueue() {
  const [page, setPage] = useState(1);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["review-queue", page],
    queryFn: () => fetchInspections({ needs_review: true, page, page_size: PAGE_SIZE }),
  });

  return (
    <div className="page">
      <h1 style={{ marginBottom: "1rem" }}>レビューキュー</h1>
      <p style={{ color: "#555", marginBottom: "1rem" }}>
        信頼度が低く人による確認が必要な検査結果
      </p>

      <div className="card">
        {isLoading && <div className="loading">読み込み中…</div>}
        {isError && <div className="error">取得に失敗しました</div>}
        {data && data.length === 0 && (
          <div className="loading" style={{ color: "#43a047" }}>
            レビュー待ち件数: 0 ✓
          </div>
        )}
        {data && data.length > 0 && (
          <>
            <table>
              <thead>
                <tr>
                  <th>ID</th><th>デバイス</th><th>ライン</th>
                  <th>結果</th><th>欠陥種別</th><th>信頼度</th><th>推論日時</th>
                </tr>
              </thead>
              <tbody>
                {data.map((r) => (
                  <tr key={r.id} style={{ background: "#fff8f0" }}>
                    <td>{r.id}</td>
                    <td>{r.device_id}</td>
                    <td>{r.line_id}</td>
                    <td><span className={`badge ${r.result.toLowerCase()}`}>{r.result}</span></td>
                    <td>{r.defect_class}</td>
                    <td style={{ color: "#e65100", fontWeight: 600 }}>
                      {(r.confidence * 100).toFixed(1)}%
                    </td>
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
