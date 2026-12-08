import { useState } from "react";
import { AttentionStrip, SAMPLE_SECTIONS } from "../components/AttentionStrip";
import type { RouteId } from "../lib/route";
import { SIMULATE_SESSIONS, useAnalytics } from "../state/AnalyticsContext";

const EVENT_TYPES = [
  "Clicks",
  "Double clicks",
  "Right clicks",
  "Hover dwell",
  "Mouse speed",
  "Scroll depth",
  "Text selection",
  "Copy and paste",
  "Form focus",
  "Form abandon",
  "Keystroke counts",
  "Tab switches",
  "Rage clicks",
];

const PERSONAS = [
  ["High-Intent Buyer", "Heads straight for pricing and checkout."],
  ["Deep Reader", "Reads closely and scrolls far, but rarely buys."],
  ["Friction / Confused", "Rage clicks, abandoned forms, tab hopping."],
  ["Quick Bounce", "Gone within seconds."],
];

const FAQ = [
  {
    question: "What does the tracker record?",
    answer:
      "Thirteen kinds of interaction: clicks, double and right clicks, hover dwell, mouse speed, scroll depth, text selection, copy and paste, form focus and abandonment, keystroke counts, tab switches, and rage clicks. Each event is labelled with the page section it happened in.",
  },
  {
    question: "Is visitor data kept private?",
    answer:
      "Field values are never read. Password, email, phone and card fields are skipped entirely, keystrokes are only counted, and selected text is reduced to its length. The tracker also honors Do Not Track by default, and any element marked data-cs-ignore is left out.",
  },
  {
    question: "How are visitors grouped into personas?",
    answer:
      "Session behavior (time on page, scroll depth, interactive clicks, friction, and attention on pricing and checkout) is clustered with K-Means into four groups. The ML & Eval page shows how cleanly the groups separate using the silhouette score.",
  },
  {
    question: "How does the AI Analyst avoid making things up?",
    answer:
      "It only sees aggregated summaries, never raw clicks. For each question it retrieves the most relevant summaries and is instructed to quote their exact numbers and to say when the data is not enough. Every answer lists the sources it used.",
  },
  {
    question: "Why does the first load take a minute?",
    answer:
      "The API runs on a free server that sleeps when idle. The first visit wakes it, and the page shows a status message until it is ready. After that, everything responds quickly.",
  },
  {
    question: "How do I analyze my own site?",
    answer:
      "Add the script tag from Live Setup, mark your sections with data-cs-section and your purchase or signup button with data-cs-conversion, browse the site for a while, then press Retrain from live events.",
  },
];

const STEPS = [
  {
    title: "Capture interactions",
    summary: "One script tag records how visitors actually behave on each section.",
  },
  {
    title: "Segment and predict",
    summary: "Personas and a conversion model turn sessions into patterns.",
  },
  {
    title: "Ask the RAG analyst",
    summary: "Plain-English questions, answered with the exact figures.",
  },
];

function StepPanel({ index, go }: { index: number; go: (route: RouteId) => void }) {
  if (index === 0) {
    return (
      <>
        <h3 className="text-2xl font-semibold">Capture interactions</h3>
        <p className="mt-2 max-w-prose leading-relaxed text-muted-strong">
          Add one script tag and the tracker records thirteen kinds of behavior, each labelled with the page section it
          happened in. Sensitive fields are skipped in the browser before anything is sent.
        </p>
        <ul className="mt-5 flex flex-wrap gap-2">
          {EVENT_TYPES.map((name) => (
            <li key={name} className="rounded-full border border-white/70 bg-white/60 px-3 py-1.5 text-sm">
              {name}
            </li>
          ))}
        </ul>
        <button type="button" className="btn-glass mt-6" onClick={() => go("setup")}>
          Open Live Setup
        </button>
      </>
    );
  }
  if (index === 1) {
    return (
      <>
        <h3 className="text-2xl font-semibold">Segment and predict</h3>
        <p className="mt-2 max-w-prose leading-relaxed text-muted-strong">
          Sessions are clustered into four personas, and a Random Forest scores how likely each session is to convert.
          You see which sections and behaviors drive the outcome.
        </p>
        <dl className="mt-5 grid gap-3 sm:grid-cols-2">
          {PERSONAS.map(([name, text]) => (
            <div key={name} className="rounded-2xl border border-white/70 bg-white/55 p-4">
              <dt className="font-display font-semibold">{name}</dt>
              <dd className="mt-1 text-sm text-muted-strong">{text}</dd>
            </div>
          ))}
        </dl>
        <button type="button" className="btn-glass mt-6" onClick={() => go("ml")}>
          See the model results
        </button>
      </>
    );
  }
  return (
    <>
      <h3 className="text-2xl font-semibold">Ask the RAG analyst</h3>
      <p className="mt-2 max-w-prose leading-relaxed text-muted-strong">
        Ask a business question. The analyst retrieves the matching summaries from your data and answers with the exact
        figures behind them.
      </p>
      <div className="mt-5 space-y-3" aria-label="Example conversation">
        <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-md border border-brand/30 bg-brand/15 px-4 py-3 text-sm">
          Which page section has the highest drop-off risk?
        </div>
        <div className="max-w-[90%] rounded-2xl rounded-bl-md border border-white/70 bg-white/65 px-4 py-3 text-sm leading-relaxed">
          Example: the analyst names the section, quotes its drop-off rate and reach rate from your dataset, and links the
          summaries it used.
        </div>
      </div>
      <button type="button" className="btn-primary mt-6" onClick={() => go("analyst")}>
        Open the AI Analyst
      </button>
    </>
  );
}

function Faq() {
  const [open, setOpen] = useState<number | null>(0);
  return (
    <div className="glass divide-y divide-white/60 overflow-hidden">
      {FAQ.map((item, index) => {
        const expanded = open === index;
        return (
          <div key={item.question}>
            <h3>
              <button
                type="button"
                className="flex w-full items-center justify-between gap-4 px-6 py-5 text-left font-display text-lg font-semibold"
                aria-expanded={expanded}
                aria-controls={`faq-${index}`}
                onClick={() => setOpen(expanded ? null : index)}
              >
                {item.question}
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  className={`shrink-0 transition-transform ${expanded ? "rotate-45" : ""}`}
                  aria-hidden="true"
                >
                  <path d="M12 5v14M5 12h14" />
                </svg>
              </button>
            </h3>
            <div
              id={`faq-${index}`}
              role="region"
              className={`grid transition-[grid-template-rows] duration-300 ${expanded ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}
            >
              <div className="overflow-hidden">
                <p className="max-w-prose px-6 pb-5 leading-relaxed text-muted-strong">{item.answer}</p>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function Home({ navigate }: { navigate: (route: RouteId) => void }) {
  const { overview, simulate, busy, status } = useAnalytics();
  const [step, setStep] = useState(0);
  const live = overview?.has_data ? overview.section_attention : null;

  const trySample = async () => {
    if (await simulate()) navigate("overview");
  };

  return (
    <div className="space-y-24">
      <section data-cs-section="hero" className="space-y-6">
        <div className="glass-strong rounded-[2rem] px-6 py-12 sm:px-12 sm:py-16">
          <h1 className="max-w-4xl text-balance font-display text-[clamp(2.5rem,6.2vw,4.8rem)] font-bold leading-[1] tracking-[-0.035em]">
            <span className="block text-ink">Stop guessing.</span>
            <span className="block text-muted">See where attention drops.</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-muted-strong">
            Capture how visitors scroll, hover, click and hesitate. See which section loses them, which kind of visitor is
            about to leave, and ask questions about it in plain English.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <button type="button" className="btn-primary px-6 py-3 text-base" disabled={busy !== null || status !== "ready"} onClick={() => void trySample()}>
              {busy === "simulate" ? "Simulating..." : "Try it with sample traffic"}
            </button>
            <a className="btn-glass px-6 py-3 text-base" href="#/setup">
              Add it to your site
            </a>
          </div>
          <p className="mt-4 text-sm text-muted-strong">Sample traffic generates {SIMULATE_SESSIONS} sessions in a few seconds.</p>
        </div>
        <AttentionStrip sections={live ?? SAMPLE_SECTIONS} isSample={!live} />
      </section>

      <section data-cs-section="features" className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div>
          <h2 className="max-w-md text-4xl font-semibold leading-tight">From raw clicks to a clear answer</h2>
          <ol className="mt-8 space-y-3">
            {STEPS.map((item, index) => {
              const active = index === step;
              return (
                <li key={item.title}>
                  <button
                    type="button"
                    aria-current={active ? "step" : undefined}
                    onClick={() => setStep(index)}
                    className={`flex w-full items-start gap-5 rounded-2xl border p-5 text-left transition-colors ${
                      active ? "border-white bg-white/80 shadow-sm" : "border-white/50 bg-white/30 hover:bg-white/50"
                    }`}
                  >
                    <span className={`font-display text-3xl font-bold tabular-nums ${active ? "text-ink" : "text-muted"}`}>
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <span>
                      <span className="block font-display text-lg font-semibold">{item.title}</span>
                      <span className="mt-1 block text-sm text-muted-strong">{item.summary}</span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
        <div className="glass p-6 sm:p-8" aria-live="polite">
          <StepPanel index={step} go={navigate} />
        </div>
      </section>

      <section data-cs-section="faq" className="mx-auto max-w-3xl">
        <h2 className="mb-6 text-4xl font-semibold">Questions people ask</h2>
        <Faq />
      </section>
    </div>
  );
}
