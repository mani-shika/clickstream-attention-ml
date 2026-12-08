import { useState } from "react";
import { ROUTES, type RouteId } from "../lib/route";
import { SIMULATE_SESSIONS, useAnalytics } from "../state/AnalyticsContext";

function BrandMark() {
  return (
    <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#5B9BF8" />
      <rect x="6" y="7" width="4.5" height="18" rx="2.2" fill="#0F172A" />
      <rect x="13.7" y="12" width="4.5" height="13" rx="2.2" fill="#0F172A" opacity=".75" />
      <rect x="21.5" y="18" width="4.5" height="7" rx="2.2" fill="#0F172A" opacity=".5" />
    </svg>
  );
}

export function Navbar({ route }: { route: RouteId }) {
  const { simulate, busy, status } = useAnalytics();
  const [open, setOpen] = useState(false);
  const simulating = busy === "simulate";
  const label = simulating ? "Simulating..." : `Simulate ${SIMULATE_SESSIONS} Sessions`;

  return (
    <header className="fixed inset-x-0 top-4 z-40 px-4">
      <nav
        aria-label="Primary"
        className="glass-strong mx-auto flex max-w-5xl items-center justify-between gap-3 rounded-full py-2 pl-4 pr-2"
      >
        <a href="#/home" className="flex items-center gap-2.5 rounded-full" aria-label="Clickstream Attention home">
          <BrandMark />
          <span className="font-display text-base font-semibold tracking-tight">Clickstream</span>
        </a>

        <ul className="hidden items-center gap-1 lg:flex">
          {ROUTES.map((item) => (
            <li key={item.id}>
              <a
                href={`#/${item.id}`}
                aria-current={route === item.id ? "page" : undefined}
                className={`rounded-full px-3.5 py-2 text-sm font-medium transition-colors ${
                  route === item.id ? "bg-white text-ink shadow-sm" : "text-muted-strong hover:bg-white/60 hover:text-ink"
                }`}
              >
                {item.label}
              </a>
            </li>
          ))}
        </ul>

        <div className="flex items-center gap-2">
          <button
            type="button"
            className="btn-primary"
            onClick={() => void simulate()}
            disabled={simulating || status !== "ready"}
          >
            <span className="hidden sm:inline">{label}</span>
            <span className="sm:hidden">{simulating ? "Simulating..." : "Simulate"}</span>
          </button>
          <button
            type="button"
            className="btn-glass px-3 lg:hidden"
            aria-expanded={open}
            aria-controls="mobile-menu"
            aria-label="Menu"
            onClick={() => setOpen((value) => !value)}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              {open ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
            </svg>
          </button>
        </div>
      </nav>

      {open && (
        <ul id="mobile-menu" className="glass-strong mx-auto mt-2 max-w-5xl rounded-3xl p-2 lg:hidden">
          {ROUTES.map((item) => (
            <li key={item.id}>
              <a
                href={`#/${item.id}`}
                onClick={() => setOpen(false)}
                aria-current={route === item.id ? "page" : undefined}
                className={`block rounded-2xl px-4 py-3 text-sm font-medium ${
                  route === item.id ? "bg-white text-ink" : "text-muted-strong hover:bg-white/60"
                }`}
              >
                {item.label}
              </a>
            </li>
          ))}
        </ul>
      )}
    </header>
  );
}
