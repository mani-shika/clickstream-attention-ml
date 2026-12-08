export const pct = (fraction: number, digits = 1): string => `${(fraction * 100).toFixed(digits)}%`;

export const count = (value: number): string => new Intl.NumberFormat("en-US").format(value);

export const titleCase = (value: string): string => value.charAt(0).toUpperCase() + value.slice(1);

const FEATURE_LABELS: Record<string, string> = {
  duration_ms: "Session duration",
  total_dwell_ms: "Total dwell time",
  max_scroll_depth: "Scroll depth",
  click_count: "Total clicks",
  meaningful_clicks: "Interactive clicks",
  rage_clicks: "Rage clicks",
  form_abandons: "Form abandons",
  tab_switches: "Tab switches",
  rapid_tab_switches: "Rapid tab switches",
  text_select_count: "Text selections",
  form_focus_ms: "Form focus time",
  key_count: "Keystrokes",
  avg_mouse_velocity: "Mouse speed",
  engagement_score: "Engagement score",
  friction_index: "Friction index",
};

export function featureLabel(name: string): string {
  if (name.startsWith("attention_")) return `Attention: ${titleCase(name.slice("attention_".length))}`;
  return FEATURE_LABELS[name] ?? name;
}
