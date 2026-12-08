import { titleCase } from "../lib/format";
import type { SectionStat } from "../lib/types";

export const SAMPLE_SECTIONS: SectionStat[] = [
  { section: "hero", avg_attention_pct: 24.1, reach_rate: 0.96, drop_off_rate: 0.12, conversion_rate_when_reached: 0.2 },
  { section: "features", avg_attention_pct: 21.3, reach_rate: 0.78, drop_off_rate: 0.1, conversion_rate_when_reached: 0.24 },
  { section: "pricing", avg_attention_pct: 16.8, reach_rate: 0.61, drop_off_rate: 0.34, conversion_rate_when_reached: 0.27 },
  { section: "testimonials", avg_attention_pct: 9.4, reach_rate: 0.4, drop_off_rate: 0.18, conversion_rate_when_reached: 0.3 },
  { section: "faq", avg_attention_pct: 7.7, reach_rate: 0.33, drop_off_rate: 0.22, conversion_rate_when_reached: 0.28 },
  { section: "checkout", avg_attention_pct: 5.9, reach_rate: 0.29, drop_off_rate: 0.31, conversion_rate_when_reached: 0.7 },
];

export function AttentionStrip({ sections, isSample }: { sections: SectionStat[]; isSample: boolean }) {
  const peak = Math.max(...sections.map((row) => row.avg_attention_pct), 1);
  const worst = sections.reduce((a, b) => (b.drop_off_rate > a.drop_off_rate ? b : a));
  const summary = `Average attention share by section. ${sections
    .map((row) => `${row.section} ${row.avg_attention_pct}%`)
    .join(", ")}. Highest drop-off: ${worst.section}.`;

  return (
    <figure className="glass p-6 sm:p-8" aria-label={summary}>
      <figcaption className="mb-6 flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-display text-lg font-semibold">Where attention goes on a page</span>
        <span className="text-sm text-muted-strong">
          {isSample ? "Sample data. Simulate traffic to see yours." : "Average share of session time per section."}
        </span>
      </figcaption>

      <div className="grid grid-cols-6 items-end gap-2 sm:gap-4" role="img" aria-label={summary}>
        {sections.map((row, index) => {
          const height = Math.max((row.avg_attention_pct / peak) * 100, 7);
          const flagged = row.section === worst.section;
          return (
            <div key={row.section} className="flex flex-col items-center gap-2">
              <div className="flex h-44 w-full flex-col justify-end sm:h-52">
                {flagged && (
                  <span className="mb-2 self-center rounded-full bg-coral/15 px-2 py-0.5 text-center text-[11px] font-semibold leading-tight text-[#a8382d]">
                    Most drop-off
                  </span>
                )}
                <div
                  className="w-full origin-bottom animate-rise rounded-t-2xl rounded-b-md"
                  style={{
                    height: `${height}%`,
                    animationDelay: `${index * 110}ms`,
                    background: flagged
                      ? "linear-gradient(180deg, #e0675a 0%, #f2a79f 100%)"
                      : "linear-gradient(180deg, #5b9bf8 0%, #a9c9fb 100%)",
                  }}
                />
              </div>
              <div className="text-center">
                <div className="text-xs font-semibold sm:text-sm">{titleCase(row.section)}</div>
                <div className="text-xs text-muted-strong">{row.avg_attention_pct.toFixed(1)}%</div>
              </div>
            </div>
          );
        })}
      </div>
    </figure>
  );
}
