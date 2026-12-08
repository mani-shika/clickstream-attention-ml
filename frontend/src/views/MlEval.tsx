import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DataGate, PageHeader } from "../components/DataGate";
import { count, featureLabel, pct } from "../lib/format";
import type { ConversionMetrics, Persona, SegmentationMetrics } from "../lib/types";
import { useAnalytics } from "../state/AnalyticsContext";

const AXIS = { fill: "#475569", fontSize: 12 };
const TOP_FEATURES = 10;

const PERSONA_NOTES: Record<string, string> = {
  "High-Intent Buyer": "Heads for pricing and checkout, and converts.",
  "Deep Reader": "Reads closely and scrolls far, converts less often.",
  "Friction / Confused": "Rage clicks, abandoned forms and tab hopping.",
  "Quick Bounce": "Leaves within seconds.",
};

function PersonaCard({ persona }: { persona: Persona }) {
  const rows: [string, string][] = [
    ["Sessions", `${count(persona.sessions)} (${pct(persona.share, 0)})`],
    ["Engagement", `${persona.avg_engagement_score} / 100`],
    ["Friction index", String(persona.avg_friction_index)],
    ["Session length", `${persona.avg_duration_s}s`],
    ["Scroll depth", `${persona.avg_scroll_depth}%`],
  ];
  return (
    <article className="glass flex flex-col p-5">
      <h3 className="text-lg font-semibold">{persona.persona}</h3>
      <p className="mt-1 min-h-10 text-sm text-muted-strong">{PERSONA_NOTES[persona.persona]}</p>
      <dl className="mt-4 space-y-1.5 text-sm">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-3">
            <dt className="text-muted-strong">{label}</dt>
            <dd className="font-medium tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-4">
        <div className="mb-1 flex justify-between text-sm">
          <span className="text-muted-strong">Conversion rate</span>
          <span className="font-semibold tabular-nums">{pct(persona.conversion_rate)}</span>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-white/60" aria-hidden="true">
          <div className="h-full rounded-full bg-brand" style={{ width: `${Math.min(persona.conversion_rate * 100, 100)}%` }} />
        </div>
      </div>
    </article>
  );
}

function Badge({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className="glass p-5">
      <div className="text-sm font-medium text-muted-strong">{label}</div>
      <div className="mt-1 font-display text-3xl font-semibold tabular-nums">{value}</div>
      <p className="mt-1 text-sm leading-snug text-muted-strong">{hint}</p>
    </div>
  );
}

function ConfusionMatrix({ matrix }: { matrix: number[][] }) {
  const cells = [
    ["True negatives", matrix[0][0], false],
    ["False positives", matrix[0][1], true],
    ["False negatives", matrix[1][0], true],
    ["True positives", matrix[1][1], false],
  ] as const;
  return (
    <div className="glass p-6">
      <h2 className="text-xl font-semibold">Confusion matrix</h2>
      <p className="mt-1 text-sm text-muted-strong">Predictions on the held-out test sessions.</p>
      <div className="mt-4 grid grid-cols-2 gap-3">
        {cells.map(([label, value, error]) => (
          <div
            key={label}
            className={`rounded-2xl border p-4 ${error ? "border-coral/30 bg-coral/10" : "border-brand/30 bg-brand/10"}`}
          >
            <div className="font-display text-3xl font-semibold tabular-nums">{value}</div>
            <div className="text-sm text-muted-strong">{label}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function Importances({ model }: { model: ConversionMetrics }) {
  const data = model.feature_importances.slice(0, TOP_FEATURES).map((item) => ({
    label: featureLabel(item.feature),
    value: Number((item.importance * 100).toFixed(1)),
  }));
  return (
    <section className="glass p-6" aria-labelledby="importance-title">
      <h2 id="importance-title" className="text-xl font-semibold">
        What drives conversion
      </h2>
      <p className="mt-1 text-sm text-muted-strong">Top {TOP_FEATURES} Random Forest feature importances, as a share of the total.</p>
      <div className="mt-4 h-96">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 24, bottom: 0, left: 8 }}>
            <CartesianGrid horizontal={false} stroke="rgba(15, 23, 42, 0.08)" />
            <XAxis type="number" tick={AXIS} tickLine={false} axisLine={false} unit="%" />
            <YAxis type="category" dataKey="label" tick={AXIS} tickLine={false} axisLine={false} width={150} />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.4)" }}
              formatter={(value) => [`${value}%`, "Importance"]}
              contentStyle={{ borderRadius: 12, border: "1px solid rgba(255,255,255,0.7)", background: "rgba(255,255,255,0.9)" }}
            />
            <Bar dataKey="value" radius={[0, 10, 10, 0]} barSize={20}>
              {data.map((row, index) => (
                <Cell key={row.label} fill={index === 0 ? "#2f6fd6" : "#5b9bf8"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

function Body() {
  const { segments, metrics } = useAnalytics();
  if (!segments || !metrics || !metrics.trained) return null;
  const model = metrics.conversion_model;
  const clusters: SegmentationMetrics = metrics.segmentation;
  const trained = new Date(metrics.trained_at).toLocaleString();

  return (
    <div className="space-y-8">
      <section aria-labelledby="persona-title">
        <h2 id="persona-title" className="mb-4 text-2xl font-semibold">
          Visitor personas
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {segments.segments.map((persona) => (
            <PersonaCard key={persona.persona} persona={persona} />
          ))}
        </div>
      </section>

      <section aria-labelledby="eval-title">
        <h2 id="eval-title" className="mb-4 text-2xl font-semibold">
          Model evaluation
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <Badge label="ROC-AUC" value={model.roc_auc.toFixed(3)} hint="How well converting sessions rank above the rest. 0.5 is chance, 1.0 is perfect." />
          <Badge label="Precision" value={model.precision.toFixed(3)} hint="Of sessions predicted to convert, the share that did." />
          <Badge label="Recall" value={model.recall.toFixed(3)} hint="Of sessions that converted, the share the model caught." />
          <Badge label="F1 score" value={model.f1.toFixed(3)} hint="The balance between precision and recall." />
          <Badge label="Silhouette" value={clusters.silhouette_score.toFixed(3)} hint="How distinct the personas are, from -1 to 1." />
        </div>
        <p className="mt-3 text-sm text-muted-strong">
          Scored on {model.n_test} held-out sessions (20 percent split, trained on {model.n_train}). Last trained {trained}.
        </p>
      </section>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Importances model={model} />
        <ConfusionMatrix matrix={model.confusion_matrix} />
      </div>
    </div>
  );
}

export function MlEval() {
  return (
    <>
      <PageHeader title="ML and evaluation">
        Four visitor personas from K-Means clustering, and a Random Forest that scores each session&apos;s chance to convert.
      </PageHeader>
      <DataGate>
        <Body />
      </DataGate>
    </>
  );
}
