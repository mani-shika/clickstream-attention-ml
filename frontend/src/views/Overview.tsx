import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DataGate, PageHeader } from "../components/DataGate";
import { count, pct, titleCase } from "../lib/format";
import type { FunnelStage, Overview as OverviewData, SectionStat } from "../lib/types";
import { useAnalytics } from "../state/AnalyticsContext";

const AXIS = { fill: "#475569", fontSize: 12 };
const GRID = "rgba(15, 23, 42, 0.08)";
const BRAND = "#5b9bf8";
const CORAL = "#e0675a";

type Metric = "attention" | "dropoff";

function KpiCard({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className="glass p-5">
      <div className="text-sm font-medium text-muted-strong">{label}</div>
      <div className="mt-2 font-display text-4xl font-semibold tracking-tight">{value}</div>
      <div className="mt-1 text-sm text-muted-strong">{hint}</div>
    </div>
  );
}

function SectionTip({ active, payload }: { active?: boolean; payload?: ReadonlyArray<{ payload: SectionStat }> }) {
  const row = active ? payload?.[0]?.payload : undefined;
  if (!row) return null;
  return (
    <div className="glass-strong rounded-xl px-4 py-3 text-sm">
      <div className="font-display font-semibold">{titleCase(row.section)}</div>
      <div className="mt-1 text-muted-strong">Attention share: {row.avg_attention_pct}%</div>
      <div className="text-muted-strong">Reached by {pct(row.reach_rate)} of sessions</div>
      <div className="text-muted-strong">Drop-off: {pct(row.drop_off_rate)}</div>
      <div className="text-muted-strong">Converts when reached: {pct(row.conversion_rate_when_reached)}</div>
    </div>
  );
}

function SectionChart({ sections }: { sections: SectionStat[] }) {
  const [metric, setMetric] = useState<Metric>("attention");
  const worst = useMemo(() => sections.reduce((a, b) => (b.drop_off_rate > a.drop_off_rate ? b : a)), [sections]);
  const data = sections.map((row) => ({
    ...row,
    label: titleCase(row.section),
    value: metric === "attention" ? row.avg_attention_pct : Number((row.drop_off_rate * 100).toFixed(1)),
  }));

  return (
    <section className="glass p-6" aria-labelledby="section-chart-title">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 id="section-chart-title" className="text-xl font-semibold">
          Page section {metric === "attention" ? "attention" : "drop-off"}
        </h2>
        <div className="flex gap-1 rounded-full bg-white/50 p-1" role="group" aria-label="Chart metric">
          {(
            [
              ["attention", "Attention share"],
              ["dropoff", "Drop-off rate"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              aria-pressed={metric === id}
              onClick={() => setMetric(id)}
              className={`rounded-full px-3 py-1.5 text-sm font-medium ${metric === id ? "bg-white shadow-sm" : "text-muted-strong"}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={false} />
            <YAxis tick={AXIS} tickLine={false} axisLine={false} unit="%" />
            <Tooltip content={<SectionTip />} cursor={{ fill: "rgba(255,255,255,0.4)" }} />
            <Bar dataKey="value" radius={[10, 10, 0, 0]}>
              {data.map((row) => (
                <Cell key={row.section} fill={metric === "dropoff" && row.section === worst.section ? CORAL : BRAND} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 text-sm text-muted-strong">
        Highest drop-off: <strong className="text-ink">{titleCase(worst.section)}</strong> at {pct(worst.drop_off_rate)} of the sessions
        that reached it.
      </p>
    </section>
  );
}

function FunnelChart({ funnel }: { funnel: FunnelStage[] }) {
  const data = funnel.map((stage) => ({ ...stage, label: titleCase(stage.stage) }));
  const steps = funnel.slice(1);
  const biggest = steps.reduce((a, b) => (b.drop_off_from_previous > a.drop_off_from_previous ? b : a));
  const previous = funnel[funnel.indexOf(biggest) - 1];

  return (
    <section className="glass p-6" aria-labelledby="funnel-title">
      <h2 id="funnel-title" className="mb-4 text-xl font-semibold">
        Conversion funnel
      </h2>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 56, bottom: 0, left: 8 }}>
            <XAxis type="number" hide domain={[0, "dataMax"]} />
            <YAxis type="category" dataKey="label" tick={AXIS} tickLine={false} axisLine={false} width={84} />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.4)" }}
              formatter={(value) => [count(Number(value)), "Sessions"]}
              contentStyle={{ borderRadius: 12, border: "1px solid rgba(255,255,255,0.7)", background: "rgba(255,255,255,0.9)" }}
            />
            <Bar dataKey="sessions" radius={[0, 10, 10, 0]} barSize={30}>
              {data.map((stage) => (
                <Cell key={stage.stage} fill={stage.stage === "converted" ? "#2f6fd6" : BRAND} />
              ))}
              <LabelList dataKey="sessions" position="right" formatter={(value: unknown) => count(Number(value))} fill="#0f172a" fontSize={12} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-3 text-sm text-muted-strong">
        Largest step loss: <strong className="text-ink">{titleCase(previous.stage)}</strong> to{" "}
        <strong className="text-ink">{biggest.stage}</strong>, where {pct(biggest.drop_off_from_previous)} of sessions fall away.
      </p>
    </section>
  );
}

function Body({ overview }: { overview: OverviewData }) {
  const { kpis, data_sources: sources } = overview;
  const simulated = sources.simulated ?? 0;
  const live = sources.live ?? 0;

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="Total sessions" value={count(kpis.total_sessions)} hint={`${kpis.avg_session_seconds}s average length`} />
        <KpiCard label="Conversion rate" value={pct(kpis.conversion_rate)} hint="Sessions with a completed conversion" />
        <KpiCard label="Avg engagement score" value={kpis.avg_engagement_score.toFixed(1)} hint="Out of 100" />
        <KpiCard
          label="Friction alerts"
          value={count(kpis.friction_alerts)}
          hint={`${pct(kpis.friction_alerts / Math.max(kpis.total_sessions, 1), 0)} of sessions score 4 or higher`}
        />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <SectionChart sections={overview.section_attention} />
        <FunnelChart funnel={overview.funnel} />
      </div>
      <p className="text-sm text-muted-strong">
        Built from {count(simulated)} simulated and {count(live)} live events.
      </p>
    </div>
  );
}

export function Overview() {
  const { overview } = useAnalytics();
  return (
    <>
      <PageHeader title="Overview">Where visitors spend their attention, where they leave, and how many convert.</PageHeader>
      <DataGate>{overview && <Body overview={overview} />}</DataGate>
    </>
  );
}
