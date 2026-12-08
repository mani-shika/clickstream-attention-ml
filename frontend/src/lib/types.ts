export interface Kpis {
  total_sessions: number;
  conversion_rate: number;
  avg_engagement_score: number;
  friction_alerts: number;
  avg_session_seconds: number;
}

export interface SectionStat {
  section: string;
  avg_attention_pct: number;
  reach_rate: number;
  drop_off_rate: number;
  conversion_rate_when_reached: number;
}

export interface FunnelStage {
  stage: string;
  sessions: number;
  rate: number;
  drop_off_from_previous: number;
}

export interface Overview {
  has_data: boolean;
  data_sources: Record<string, number>;
  kpis: Kpis;
  section_attention: SectionStat[];
  funnel: FunnelStage[];
}

export interface Persona {
  persona: string;
  sessions: number;
  share: number;
  avg_engagement_score: number;
  avg_friction_index: number;
  avg_duration_s: number;
  avg_scroll_depth: number;
  conversion_rate: number;
}

export interface Segments {
  has_data: boolean;
  total_sessions: number;
  silhouette_score: number | null;
  segments: Persona[];
}

export interface FeatureImportance {
  feature: string;
  importance: number;
}

export interface ConversionMetrics {
  roc_auc: number;
  precision: number;
  recall: number;
  f1: number;
  confusion_matrix: number[][];
  n_train: number;
  n_test: number;
  positive_rate: number;
  feature_importances: FeatureImportance[];
}

export interface SegmentationMetrics {
  silhouette_score: number;
  n_clusters: number;
  cluster_sizes: Record<string, number>;
}

export type ModelMetrics =
  | { trained: false }
  | {
      trained: true;
      trained_at: string;
      n_sessions: number;
      conversion_model: ConversionMetrics;
      segmentation: SegmentationMetrics;
    };

export interface RunSummary {
  total_sessions: number;
  roc_auc: number;
  silhouette_score: number;
  index_documents: number;
  sessions_generated?: number;
  events_generated?: number;
}

export interface AskSource {
  id: number;
  kind: string;
  title: string;
  excerpt: string;
}

export interface AskResponse {
  answer: string;
  mode: "llm" | "retrieval_only" | "no_data";
  notice: string | null;
  sources: AskSource[];
}
