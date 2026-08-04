import axios from "axios";

const BASE = import.meta.env.VITE_API_BASE_URL ?? "";
const API_KEY = import.meta.env.VITE_API_KEY ?? "";

export const api = axios.create({
  baseURL: BASE,
  headers: API_KEY ? { "X-Api-Key": API_KEY } : {},
});

// ── Types ────────────────────────────────────────────────────

export interface InspectionResult {
  id: number;
  device_id: string;
  camera_id: string;
  line_id: string;
  timestamp_captured: string | null;
  timestamp_inferred: string;
  result: "OK" | "NG";
  defect_class: string;
  confidence: number;
  needs_review: boolean;
  created_at: string;
}

export interface LineStats {
  line_id: string;
  total_count: number;
  ng_count: number;
  ng_rate_pct: number;
  last_inspected_at: string;
}

export interface CameraStats {
  camera_id: string;
  line_id: string;
  total_count: number;
  ng_count: number;
  ng_rate_pct: number;
  avg_confidence: number | null;
  needs_review_count: number;
  last_inspected_at: string;
}

export interface Stats {
  total: number;
  ok: number;
  ng: number;
  ng_rate: number;
  needs_review: number;
}

export interface PagedResponse<T> {
  total: number;
  page: number;
  size: number;
  items: T[];
}

// ── API calls ────────────────────────────────────────────────

export async function fetchInspections(params: {
  page?: number;
  page_size?: number;
  result?: "OK" | "NG";
  line_id?: string;
  needs_review?: boolean;
}): Promise<InspectionResult[]> {
  const { page = 1, page_size: size = 30, ...rest } = params;
  const { data } = await api.get<PagedResponse<InspectionResult>>(
    "/api/inspections",
    { params: { page, size, ...rest } }
  );
  return data.items;
}

export async function fetchStats(): Promise<Stats> {
  const { data } = await api.get<Stats>("/api/stats");
  return data;
}

export async function fetchLineStats(): Promise<LineStats[]> {
  const { data } = await api.get<LineStats[]>("/api/stats/lines");
  return data;
}

export async function fetchCameraStats(): Promise<CameraStats[]> {
  const { data } = await api.get<CameraStats[]>("/api/stats/cameras");
  return data;
}

export async function triggerRetrain(): Promise<void> {
  await api.post("/api/retrain/trigger");
}

export async function fetchRetrainStatus(): Promise<Record<string, unknown>> {
  const { data } = await api.get("/api/retrain/status");
  return data;
}
