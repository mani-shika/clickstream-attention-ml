import { useState } from "react";
import { PageHeader } from "../components/DataGate";
import { API_BASE } from "../lib/api";
import { count } from "../lib/format";
import { SIMULATE_SESSIONS, useAnalytics } from "../state/AnalyticsContext";

const ATTRIBUTES = [
  ["data-cs-section", "Put on a container to name its page section, for example pricing or checkout."],
  ["data-cs-conversion", "Put on the button or link that completes a purchase or signup."],
  ["data-cs-ignore", "Put on anything the tracker should skip entirely."],
];

const EXTENSION_STEPS = [
  "Open chrome://extensions and turn on Developer mode.",
  "Choose Load unpacked and select the tracker folder from the repository.",
  "Open your site on localhost. The extension tracks localhost pages and sends events to http://localhost:8000.",
  "To use a deployed API, open the extension's service worker console and run chrome.storage.sync.set({ endpoint: 'https://your-api.onrender.com/api/ingest' }).",
  "Browse for a while, then press Retrain from live events below.",
];

function CopyBlock({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="relative">
      <pre className="overflow-x-auto rounded-2xl border border-white/70 bg-white/70 p-4 pr-24 font-mono text-[13px] leading-relaxed">
        <code>{text}</code>
      </pre>
      <button type="button" className="btn-primary absolute right-3 top-3 px-4 py-1.5" onClick={() => void copy()}>
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

function Simulator() {
  const { simulate, retrain, busy, overview, lastRun, status } = useAnalytics();
  const [sessions, setSessions] = useState(SIMULATE_SESSIONS);
  const sources = overview?.data_sources ?? {};
  const disabled = busy !== null || status !== "ready";

  return (
    <section className="glass p-6" aria-labelledby="sim-title">
      <h2 id="sim-title" className="text-xl font-semibold">
        Simulator and retraining
      </h2>
      <p className="mt-1 text-sm text-muted-strong">
        Generate sample sessions, or rebuild features, retrain both models and refresh the analyst index from every stored event.
      </p>

      <div className="mt-5">
        <label htmlFor="sessions" className="flex justify-between text-sm font-medium">
          <span>Sessions to simulate</span>
          <span className="tabular-nums">{sessions}</span>
        </label>
        <input
          id="sessions"
          type="range"
          min={100}
          max={1000}
          step={50}
          value={sessions}
          onChange={(event) => setSessions(Number(event.target.value))}
          className="mt-2 w-full accent-brand-deep"
        />
      </div>

      <div className="mt-5 flex flex-wrap gap-3">
        <button type="button" className="btn-primary" disabled={disabled} onClick={() => void simulate(sessions)}>
          {busy === "simulate" ? "Simulating..." : `Simulate ${sessions} sessions`}
        </button>
        <button type="button" className="btn-glass" disabled={disabled} onClick={() => void retrain()}>
          {busy === "retrain" ? "Retraining..." : "Retrain from live events"}
        </button>
      </div>

      <dl className="mt-6 grid gap-3 text-sm sm:grid-cols-2">
        <div className="rounded-2xl border border-white/70 bg-white/55 p-4">
          <dt className="text-muted-strong">Simulated events stored</dt>
          <dd className="mt-1 font-display text-2xl font-semibold tabular-nums">{count(sources.simulated ?? 0)}</dd>
        </div>
        <div className="rounded-2xl border border-white/70 bg-white/55 p-4">
          <dt className="text-muted-strong">Live events stored</dt>
          <dd className="mt-1 font-display text-2xl font-semibold tabular-nums">{count(sources.live ?? 0)}</dd>
        </div>
      </dl>

      {lastRun && (
        <p className="mt-4 text-sm text-muted-strong">
          Last run: {count(lastRun.total_sessions)} sessions, ROC-AUC {lastRun.roc_auc.toFixed(3)}, silhouette{" "}
          {lastRun.silhouette_score.toFixed(3)}, {lastRun.index_documents} documents in the analyst index.
        </p>
      )}
    </section>
  );
}

export function LiveSetup() {
  const snippet = `<script src="${window.location.origin}/clickstream-sdk.js" data-endpoint="${API_BASE}/api/ingest" async></script>`;

  return (
    <>
      <PageHeader title="Live setup">
        Add the tracker to a site, or load the Chrome extension for local testing. Then retrain to see your own data.
      </PageHeader>

      <div className="grid gap-6 xl:grid-cols-2">
        <div className="space-y-6">
          <section className="glass p-6" aria-labelledby="embed-title">
            <h2 id="embed-title" className="text-xl font-semibold">
              Embed the tracker
            </h2>
            <p className="mt-1 text-sm text-muted-strong">Paste this before the closing body tag of any page you own.</p>
            <div className="mt-4">
              <CopyBlock text={snippet} />
            </div>
            <dl className="mt-5 space-y-3 text-sm">
              {ATTRIBUTES.map(([name, text]) => (
                <div key={name}>
                  <dt className="font-mono text-[13px] font-medium">{name}</dt>
                  <dd className="text-muted-strong">{text}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section className="glass p-6" aria-labelledby="ext-title">
            <h2 id="ext-title" className="text-xl font-semibold">
              Chrome extension
            </h2>
            <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm leading-relaxed text-muted-strong marker:font-semibold marker:text-ink">
              {EXTENSION_STEPS.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
          </section>
        </div>

        <Simulator />
      </div>
    </>
  );
}
