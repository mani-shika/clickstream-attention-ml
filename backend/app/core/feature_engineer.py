from typing import Optional, Sequence

import numpy as np
import pandas as pd

from app.core.models import PAGE_SECTIONS

REQUIRED_COLUMNS = (
    "session_id",
    "event_type",
    "timestamp_ms",
    "section",
    "tag",
    "value",
    "is_conversion",
)
INTERACTIVE_TAGS = frozenset({"a", "button", "input", "select", "summary"})
DEFAULT_ENGAGEMENT_WEIGHTS = {"dwell": 0.4, "scroll": 0.3, "clicks": 0.3}
FRICTION_ALERT_THRESHOLD = 4.0

DWELL_SATURATION_MS = 120_000
MEANINGFUL_CLICK_SATURATION = 8


def model_feature_columns(sections: Sequence[str] = PAGE_SECTIONS) -> list[str]:
    return [
        *(f"attention_{section}" for section in sections),
        "duration_ms",
        "total_dwell_ms",
        "max_scroll_depth",
        "click_count",
        "meaningful_clicks",
        "rage_clicks",
        "form_abandons",
        "tab_switches",
        "rapid_tab_switches",
        "text_select_count",
        "form_focus_ms",
        "key_count",
        "avg_mouse_velocity",
        "engagement_score",
        "friction_index",
    ]


class FeatureEngineer:
    def __init__(
        self,
        sections: Sequence[str] = PAGE_SECTIONS,
        engagement_weights: Optional[dict[str, float]] = None,
        min_reach_dwell_ms: int = 1000,
        rapid_switch_ms: int = 30_000,
    ):
        self.sections = tuple(sections)
        self.engagement_weights = engagement_weights or DEFAULT_ENGAGEMENT_WEIGHTS
        self.min_reach_dwell_ms = min_reach_dwell_ms
        self.rapid_switch_ms = rapid_switch_ms

    @property
    def columns(self) -> list[str]:
        return [
            "session_id",
            "started_at_ms",
            *model_feature_columns(self.sections),
            *(f"reached_{section}" for section in self.sections),
            "exit_section",
            "converted",
        ]

    def transform(self, events: pd.DataFrame) -> pd.DataFrame:
        missing = set(REQUIRED_COLUMNS) - set(events.columns)
        if missing:
            raise ValueError(f"events frame is missing columns: {sorted(missing)}")
        if events.empty:
            return pd.DataFrame(columns=self.columns)

        ev = self._prepare(events)
        index = pd.Index(sorted(ev["session_id"].unique()), name="session_id")
        out = pd.DataFrame(index=index)

        by_session = ev.groupby("session_id")
        started = by_session["start_ms"].min()
        ended = by_session["timestamp_ms"].max()
        out["started_at_ms"] = started
        out["duration_ms"] = ended - started

        dwell = self._section_dwell(ev, index)
        total_dwell = dwell.sum(axis=1)
        denominator = np.maximum(np.maximum(out["duration_ms"], total_dwell), 1.0)
        out["total_dwell_ms"] = total_dwell
        for section in self.sections:
            out[f"attention_{section}"] = dwell[section] / denominator
            out[f"reached_{section}"] = (dwell[section] >= self.min_reach_dwell_ms).astype(int)

        def count(mask: pd.Series) -> pd.Series:
            return ev.loc[mask].groupby("session_id").size().reindex(index, fill_value=0)

        def reduce(event_type: str, how: str) -> pd.Series:
            subset = ev.loc[ev["event_type"] == event_type]
            return subset.groupby("session_id")["value"].agg(how).reindex(index, fill_value=0.0)

        is_click = (ev["event_type"] == "click") & ~ev["is_conversion"]
        hidden = (ev["event_type"] == "tab_visibility") & (ev["value"] == 0)

        out["max_scroll_depth"] = reduce("scroll_depth", "max").clip(0, 100)
        out["click_count"] = count(is_click)
        out["meaningful_clicks"] = count(is_click & ev["tag"].isin(INTERACTIVE_TAGS))
        out["rage_clicks"] = count(ev["event_type"] == "rage_click")
        out["form_abandons"] = count(ev["event_type"] == "form_abandon")
        out["tab_switches"] = count(hidden)
        out["rapid_tab_switches"] = self._rapid_switches(ev, hidden, index)
        out["text_select_count"] = count(ev["event_type"] == "text_select")
        out["form_focus_ms"] = reduce("form_focus", "sum")
        out["key_count"] = reduce("key_activity", "sum")
        out["avg_mouse_velocity"] = reduce("mouse_velocity", "mean")

        out["engagement_score"] = self._engagement_score(out)
        out["friction_index"] = (
            2.0 * out["rage_clicks"] + 1.5 * out["form_abandons"] + out["rapid_tab_switches"]
        )

        last_section = (
            ev.loc[ev["event_type"] == "hover_dwell"].groupby("session_id")["section"].last()
        )
        out["exit_section"] = last_section.reindex(index).fillna("none")
        out["converted"] = by_session["is_conversion"].any().astype(int)

        return out.reset_index()[self.columns]

    def _prepare(self, events: pd.DataFrame) -> pd.DataFrame:
        ev = events.loc[:, list(REQUIRED_COLUMNS)].copy()
        ev["value"] = pd.to_numeric(ev["value"], errors="coerce").fillna(0.0)
        ev["is_conversion"] = ev["is_conversion"].fillna(0).astype(bool)
        ev["tag"] = ev["tag"].fillna("").astype(str).str.lower()
        ev["section"] = ev["section"].fillna("").astype(str).str.lower()
        dwell_offset = ev["value"].where(ev["event_type"] == "hover_dwell", 0.0)
        ev["start_ms"] = ev["timestamp_ms"] - dwell_offset
        return ev.sort_values(["session_id", "timestamp_ms"], kind="stable")

    def _section_dwell(self, ev: pd.DataFrame, index: pd.Index) -> pd.DataFrame:
        hover = ev.loc[ev["event_type"] == "hover_dwell"]
        dwell = hover.pivot_table(
            index="session_id", columns="section", values="value", aggfunc="sum"
        )
        return dwell.reindex(index=index, columns=list(self.sections)).fillna(0.0)

    def _rapid_switches(self, ev: pd.DataFrame, hidden: pd.Series, index: pd.Index) -> pd.Series:
        hidden_events = ev.loc[hidden, ["session_id", "timestamp_ms"]]
        gaps = hidden_events.groupby("session_id")["timestamp_ms"].diff()
        rapid = hidden_events.loc[gaps < self.rapid_switch_ms]
        return rapid.groupby("session_id").size().reindex(index, fill_value=0)

    def _engagement_score(self, features: pd.DataFrame) -> pd.Series:
        weights = self.engagement_weights
        dwell = np.clip(features["total_dwell_ms"] / DWELL_SATURATION_MS, 0, 1)
        scroll = features["max_scroll_depth"] / 100.0
        clicks = np.clip(features["meaningful_clicks"] / MEANINGFUL_CLICK_SATURATION, 0, 1)
        score = weights["dwell"] * dwell + weights["scroll"] * scroll + weights["clicks"] * clicks
        return (100.0 * score).clip(0, 100)
