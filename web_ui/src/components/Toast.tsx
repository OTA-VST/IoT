import { useEffect, useState } from "react";

export type ToastItem = { id: number; message: string; kind: "info" | "warning" | "danger" };

let _setToasts: React.Dispatch<React.SetStateAction<ToastItem[]>> | null = null;

/** Call from anywhere to show a toast notification. */
export function showToast(message: string, kind: ToastItem["kind"] = "info"): void {
  _setToasts?.((prev) => [
    ...prev.slice(-4), // keep at most 5 at once
    { id: Date.now(), message, kind },
  ]);
}

export function ToastContainer() {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  _setToasts = setToasts;

  return (
    <div style={{ position: "fixed", bottom: "1.5rem", right: "1.5rem", zIndex: 9999, display: "flex", flexDirection: "column", gap: "0.5rem" }}>
      {toasts.map((t) => (
        <ToastBubble key={t.id} toast={t} onDone={() => setToasts((p) => p.filter((x) => x.id !== t.id))} />
      ))}
    </div>
  );
}

function ToastBubble({ toast, onDone }: { toast: ToastItem; onDone: () => void }) {
  useEffect(() => {
    const timer = setTimeout(onDone, 5000);
    return () => clearTimeout(timer);
  }, [onDone]);

  const bg = toast.kind === "danger" ? "#c62828" : toast.kind === "warning" ? "#e65100" : "#1a73e8";
  return (
    <div
      onClick={onDone}
      style={{
        background: bg, color: "#fff",
        padding: "0.6rem 1rem", borderRadius: "6px",
        boxShadow: "0 2px 8px rgba(0,0,0,.25)",
        cursor: "pointer", fontSize: "0.875rem",
        maxWidth: "320px", animation: "fadeIn .2s ease",
      }}
    >
      {toast.message}
    </div>
  );
}
