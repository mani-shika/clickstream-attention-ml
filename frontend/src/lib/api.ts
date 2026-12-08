import type { AskResponse, ModelMetrics, Overview, RunSummary, Segments } from "./types";

export const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");

const QUICK_TIMEOUT_MS = 20_000;
const HEAVY_TIMEOUT_MS = 120_000;

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = QUICK_TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${API_BASE}${path}`, { ...init, signal: controller.signal });
    if (!response.ok) {
      throw new ApiError(await readError(response), response.status);
    }
    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("The server took too long to respond.", 0);
    }
    throw new ApiError("Could not reach the analytics server.", 0);
  } finally {
    clearTimeout(timer);
  }
}

async function readError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return body.detail;
  } catch {
    return `Request failed with status ${response.status}.`;
  }
  return `Request failed with status ${response.status}.`;
}

function post<T>(path: string, body?: unknown, timeoutMs?: number): Promise<T> {
  return request<T>(
    path,
    {
      method: "POST",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    timeoutMs,
  );
}

export const api = {
  health: () => request<{ status: string }>("/health", {}, 10_000),
  overview: () => request<Overview>("/api/overview"),
  segments: () => request<Segments>("/api/segments"),
  modelMetrics: () => request<ModelMetrics>("/api/model-metrics"),
  simulate: (sessions: number) => post<RunSummary>(`/api/simulate?n_sessions=${sessions}`, undefined, HEAVY_TIMEOUT_MS),
  retrain: () => post<RunSummary>("/api/retrain", undefined, HEAVY_TIMEOUT_MS),
  ask: (question: string) => post<AskResponse>("/api/ask", { question }, 60_000),
};
