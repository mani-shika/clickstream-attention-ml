import type { ReactNode } from "react";
import { SIMULATE_SESSIONS, useAnalytics } from "../state/AnalyticsContext";

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="mb-8 max-w-2xl">
      <h1 className="text-4xl font-semibold leading-tight text-ink sm:text-5xl">{title}</h1>
      {children && <p className="mt-3 text-base leading-relaxed text-muted-strong">{children}</p>}
    </header>
  );
}

function SkeletonBlock() {
  return (
    <div aria-busy="true" className="grid gap-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((index) => (
          <div key={index} className="glass h-28 animate-pulse" />
        ))}
      </div>
      <div className="glass h-72 animate-pulse" />
    </div>
  );
}

export function EmptyState() {
  const { simulate, busy } = useAnalytics();
  return (
    <div className="glass mx-auto max-w-xl p-8 text-center">
      <h2 className="text-2xl font-semibold">No sessions to show yet</h2>
      <p className="mt-2 text-muted-strong">
        Generate sample traffic to fill every chart, or add the tracker to your own site and retrain from live events.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        <button type="button" className="btn-primary" disabled={busy !== null} onClick={() => void simulate()}>
          {busy === "simulate" ? "Simulating..." : `Simulate ${SIMULATE_SESSIONS} sessions`}
        </button>
        <a className="btn-glass" href="#/setup">
          Set up the tracker
        </a>
      </div>
    </div>
  );
}

export function DataGate({ children, requireData = true }: { children: ReactNode; requireData?: boolean }) {
  const { status, overview } = useAnalytics();
  if (status === "connecting" || status === "waking") return <SkeletonBlock />;
  if (status === "unreachable") return null;
  if (requireData && !overview?.has_data) return <EmptyState />;
  return <>{children}</>;
}
