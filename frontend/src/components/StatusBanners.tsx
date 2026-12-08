import { useEffect } from "react";
import { useAnalytics } from "../state/AnalyticsContext";

const NOTICE_MS = 7000;

export function WakingBanner() {
  const { status, reconnect } = useAnalytics();

  if (status === "waking") {
    return (
      <div role="status" className="glass-strong mx-auto mb-6 flex max-w-xl items-center gap-3 rounded-full px-5 py-3 text-sm">
        <span className="flex gap-1" aria-hidden="true">
          {[0, 1, 2].map((index) => (
            <span
              key={index}
              className="h-2 w-2 animate-dot rounded-full bg-brand-deep"
              style={{ animationDelay: `${index * 160}ms` }}
            />
          ))}
        </span>
        <span>
          <strong className="font-semibold">Waking up analytics engine...</strong>{" "}
          <span className="text-muted-strong">The free server sleeps when idle and usually needs under a minute.</span>
        </span>
      </div>
    );
  }

  if (status === "unreachable") {
    return (
      <div role="alert" className="glass-strong mx-auto mb-6 flex max-w-xl flex-wrap items-center justify-between gap-3 rounded-3xl px-5 py-3 text-sm">
        <span>
          <strong className="font-semibold">The analytics server is not responding.</strong>{" "}
          <span className="text-muted-strong">Check that the API is running, then retry.</span>
        </span>
        <button type="button" className="btn-primary" onClick={reconnect}>
          Retry connection
        </button>
      </div>
    );
  }

  return null;
}

export function Toast() {
  const { notice, dismissNotice } = useAnalytics();

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(dismissNotice, NOTICE_MS);
    return () => clearTimeout(timer);
  }, [notice, dismissNotice]);

  if (!notice) return null;
  const isError = notice.kind === "error";

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-6 z-50 flex justify-center px-4">
      <div
        role={isError ? "alert" : "status"}
        className={`glass-strong pointer-events-auto flex max-w-xl items-center gap-3 rounded-full py-2.5 pl-5 pr-2 text-sm ${
          isError ? "border-coral/50" : ""
        }`}
      >
        <span className={`h-2 w-2 shrink-0 rounded-full ${isError ? "bg-coral" : "bg-brand-deep"}`} aria-hidden="true" />
        <span>{notice.text}</span>
        <button type="button" className="btn-glass px-3 py-1.5" onClick={dismissNotice}>
          Dismiss
        </button>
      </div>
    </div>
  );
}
