import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, api } from "../lib/api";
import type { ModelMetrics, Overview, RunSummary, Segments } from "../lib/types";

export const SIMULATE_SESSIONS = 600;

const HEALTH_RETRY_MS = 3000;
const MAX_CONNECT_ATTEMPTS = 25;
const WAKING_BANNER_DELAY_MS = 1200;

export type ConnectionStatus = "connecting" | "waking" | "ready" | "unreachable";
export type Busy = "simulate" | "retrain" | null;

export interface Notice {
  kind: "success" | "error";
  text: string;
}

interface AnalyticsState {
  status: ConnectionStatus;
  overview: Overview | null;
  segments: Segments | null;
  metrics: ModelMetrics | null;
  busy: Busy;
  notice: Notice | null;
  lastRun: RunSummary | null;
  simulate: (sessions?: number) => Promise<boolean>;
  retrain: () => Promise<boolean>;
  reconnect: () => void;
  dismissNotice: () => void;
}

const AnalyticsContext = createContext<AnalyticsState | null>(null);

const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

function describe(error: unknown): string {
  if (error instanceof ApiError) {
    return error.status === 429 ? "You are sending requests too quickly. Wait a minute and try again." : error.message;
  }
  return "Something went wrong. Try again.";
}

export function AnalyticsProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<ConnectionStatus>("connecting");
  const [overview, setOverview] = useState<Overview | null>(null);
  const [segments, setSegments] = useState<Segments | null>(null);
  const [metrics, setMetrics] = useState<ModelMetrics | null>(null);
  const [busy, setBusy] = useState<Busy>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [lastRun, setLastRun] = useState<RunSummary | null>(null);
  const [attempt, setAttempt] = useState(0);

  const loadAll = useCallback(async () => {
    const [nextOverview, nextSegments, nextMetrics] = await Promise.all([
      api.overview(),
      api.segments(),
      api.modelMetrics(),
    ]);
    setOverview(nextOverview);
    setSegments(nextSegments);
    setMetrics(nextMetrics);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setStatus("connecting");
    const bannerTimer = setTimeout(() => {
      if (!cancelled) setStatus((current) => (current === "connecting" ? "waking" : current));
    }, WAKING_BANNER_DELAY_MS);

    (async () => {
      for (let tries = 0; tries < MAX_CONNECT_ATTEMPTS && !cancelled; tries += 1) {
        try {
          await api.health();
          await loadAll();
          if (!cancelled) setStatus("ready");
          return;
        } catch {
          await wait(HEALTH_RETRY_MS);
        }
      }
      if (!cancelled) setStatus("unreachable");
    })();

    return () => {
      cancelled = true;
      clearTimeout(bannerTimer);
    };
  }, [attempt, loadAll]);

  const runAction = useCallback(
    async (kind: Exclude<Busy, null>, action: () => Promise<RunSummary>, label: (run: RunSummary) => string): Promise<boolean> => {
      setBusy(kind);
      try {
        const run = await action();
        await loadAll();
        setLastRun(run);
        setNotice({ kind: "success", text: label(run) });
        return true;
      } catch (error) {
        setNotice({ kind: "error", text: describe(error) });
        return false;
      } finally {
        setBusy(null);
      }
    },
    [loadAll],
  );

  const simulate = useCallback(
    (sessions: number = SIMULATE_SESSIONS) =>
      runAction(
        "simulate",
        () => api.simulate(sessions),
        (run) =>
          `Generated ${run.sessions_generated ?? run.total_sessions} sessions. ROC-AUC ${run.roc_auc.toFixed(2)}, silhouette ${run.silhouette_score.toFixed(2)}.`,
      ),
    [runAction],
  );

  const retrain = useCallback(
    () =>
      runAction(
        "retrain",
        () => api.retrain(),
        (run) => `Retrained on ${run.total_sessions} sessions. ROC-AUC ${run.roc_auc.toFixed(2)}.`,
      ),
    [runAction],
  );

  const value = useMemo<AnalyticsState>(
    () => ({
      status,
      overview,
      segments,
      metrics,
      busy,
      notice,
      lastRun,
      simulate,
      retrain,
      reconnect: () => setAttempt((current) => current + 1),
      dismissNotice: () => setNotice(null),
    }),
    [status, overview, segments, metrics, busy, notice, lastRun, simulate, retrain],
  );

  return <AnalyticsContext.Provider value={value}>{children}</AnalyticsContext.Provider>;
}

export function useAnalytics(): AnalyticsState {
  const context = useContext(AnalyticsContext);
  if (!context) throw new Error("useAnalytics must be used inside AnalyticsProvider");
  return context;
}
