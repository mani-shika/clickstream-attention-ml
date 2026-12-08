import { useEffect, useRef, useState, type FormEvent } from "react";
import { PageHeader } from "../components/DataGate";
import type { Chat, ChatMessage } from "../state/useChat";
import { useAnalytics } from "../state/AnalyticsContext";

const STARTERS = [
  "Which page section has the highest drop-off risk?",
  "What separates High-Intent Buyers from Friction users?",
  "What drives conversion the most?",
  "How accurate is the conversion model?",
];

function Sources({ message }: { message: ChatMessage }) {
  const sources = message.response?.sources ?? [];
  if (sources.length === 0) return null;
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer font-medium text-brand-deep">Sources ({sources.length})</summary>
      <ol className="mt-2 space-y-2">
        {sources.map((source) => (
          <li key={source.id} className="rounded-xl border border-white/70 bg-white/50 p-3">
            <div className="font-medium">
              [{source.id}] {source.title}
            </div>
            <p className="mt-1 text-muted-strong">{source.excerpt}</p>
          </li>
        ))}
      </ol>
    </details>
  );
}

function Bubble({ message }: { message: ChatMessage }) {
  if (message.role === "user") {
    return (
      <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-md border border-brand/30 bg-brand/15 px-4 py-3 text-[15px]">
        {message.text}
      </div>
    );
  }
  return (
    <div
      className={`max-w-[92%] rounded-2xl rounded-bl-md border px-4 py-3 text-[15px] ${
        message.failed ? "border-coral/40 bg-coral/10" : "border-white/70 bg-white/65"
      }`}
    >
      <p className="whitespace-pre-wrap leading-relaxed">{message.text}</p>
      {message.response?.notice && <p className="mt-2 text-sm text-muted-strong">{message.response.notice}</p>}
      <Sources message={message} />
    </div>
  );
}

function Typing() {
  return (
    <div className="flex w-16 items-center justify-center gap-1 rounded-2xl rounded-bl-md border border-white/70 bg-white/65 px-4 py-4" role="status" aria-label="The analyst is answering">
      {[0, 1, 2].map((index) => (
        <span key={index} className="h-2 w-2 animate-dot rounded-full bg-muted-strong" style={{ animationDelay: `${index * 160}ms` }} />
      ))}
    </div>
  );
}

export function Analyst({ chat }: { chat: Chat }) {
  const { overview, status } = useAnalytics();
  const [draft, setDraft] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const ready = status === "ready";
  const hasData = overview?.has_data ?? false;

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [chat.messages.length, chat.pending]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!draft.trim() || chat.pending || !ready) return;
    void chat.send(draft);
    setDraft("");
  };

  return (
    <>
      <PageHeader title="AI Analyst">
        Ask about sections, personas or the model. Answers come from summaries of your current data and cite the figures they use.
      </PageHeader>

      {ready && !hasData && (
        <p className="glass mb-4 max-w-3xl px-5 py-3 text-sm">
          There is no data to analyze yet. Use <strong>Simulate Sessions</strong> in the top bar first.
        </p>
      )}

      <div className="glass flex max-w-3xl flex-col">
        <div className="flex min-h-[22rem] flex-col gap-3 p-5" aria-live="polite">
          {chat.messages.length === 0 && (
            <div className="my-auto">
              <p className="mb-4 text-center text-muted-strong">Try one of these to start.</p>
              <ul className="flex flex-wrap justify-center gap-2">
                {STARTERS.map((question) => (
                  <li key={question}>
                    <button
                      type="button"
                      className="btn-glass text-left"
                      disabled={!ready || chat.pending}
                      onClick={() => void chat.send(question)}
                    >
                      {question}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {chat.messages.map((message) => (
            <Bubble key={message.id} message={message} />
          ))}
          {chat.pending && <Typing />}
          <div ref={end} />
        </div>

        <form onSubmit={submit} className="flex gap-2 border-t border-white/60 p-4">
          <label htmlFor="question" className="sr-only">
            Your question
          </label>
          <input
            id="question"
            className="field"
            placeholder="Ask about drop-off, personas or conversion drivers"
            value={draft}
            maxLength={500}
            onChange={(event) => setDraft(event.target.value)}
            autoComplete="off"
          />
          <button type="submit" className="btn-primary shrink-0" disabled={!draft.trim() || chat.pending || !ready}>
            Ask
          </button>
        </form>
      </div>
    </>
  );
}
