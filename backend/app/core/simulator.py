import time
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from app.core.models import EVENT_COLUMNS, PAGE_SECTIONS

BASE_DWELL_MS = {
    "hero": 6000,
    "features": 9000,
    "pricing": 8000,
    "testimonials": 5000,
    "faq": 6000,
    "checkout": 12000,
}

SECTION_CTA = {
    "hero": "Get started",
    "features": "See how it works",
    "pricing": "Choose plan",
    "testimonials": "Read story",
    "faq": "Contact support",
    "checkout": "Complete purchase",
}

PASSIVE_TAGS = ("div", "p", "img", "span")
INTERACTIVE_TAGS = ("button", "a")
HISTORY_WINDOW_MS = 14 * 24 * 3600 * 1000


@dataclass(frozen=True)
class PersonaProfile:
    name: str
    weight: float
    visit_probs: dict[str, float]
    dwell_scale: float
    click_rate: float
    interactive_share: float
    scroll_mean: float
    conversion_prob: float
    rage_prob: float
    abandon_prob: float
    tab_hide_rate: float
    mouse_speed: float


PERSONAS = (
    PersonaProfile(
        name="buyer",
        weight=0.22,
        visit_probs={"hero": 1.0, "features": 0.85, "pricing": 0.98, "testimonials": 0.4, "faq": 0.3, "checkout": 0.75},
        dwell_scale=1.3,
        click_rate=1.4,
        interactive_share=0.7,
        scroll_mean=80,
        conversion_prob=0.62,
        rage_prob=0.05,
        abandon_prob=0.6,
        tab_hide_rate=0.3,
        mouse_speed=520,
    ),
    PersonaProfile(
        name="reader",
        weight=0.30,
        visit_probs={"hero": 1.0, "features": 0.95, "pricing": 0.6, "testimonials": 0.8, "faq": 0.7, "checkout": 0.12},
        dwell_scale=2.2,
        click_rate=0.6,
        interactive_share=0.5,
        scroll_mean=90,
        conversion_prob=0.18,
        rage_prob=0.03,
        abandon_prob=0.3,
        tab_hide_rate=0.8,
        mouse_speed=240,
    ),
    PersonaProfile(
        name="confused",
        weight=0.20,
        visit_probs={"hero": 1.0, "features": 0.7, "pricing": 0.7, "testimonials": 0.3, "faq": 0.7, "checkout": 0.35},
        dwell_scale=1.2,
        click_rate=1.6,
        interactive_share=0.35,
        scroll_mean=55,
        conversion_prob=0.07,
        rage_prob=0.55,
        abandon_prob=0.75,
        tab_hide_rate=3.0,
        mouse_speed=700,
    ),
    PersonaProfile(
        name="bounce",
        weight=0.28,
        visit_probs={"hero": 1.0, "features": 0.15, "pricing": 0.05, "testimonials": 0.05, "faq": 0.05, "checkout": 0.02},
        dwell_scale=0.25,
        click_rate=0.3,
        interactive_share=0.3,
        scroll_mean=20,
        conversion_prob=0.02,
        rage_prob=0.02,
        abandon_prob=0.1,
        tab_hide_rate=0.2,
        mouse_speed=380,
    ),
)


class ClickstreamSimulator:
    def __init__(self, seed: Optional[int] = None, reference_time_ms: Optional[int] = None):
        self.rng = np.random.default_rng(seed)
        self.reference_time_ms = reference_time_ms or int(time.time() * 1000)
        self._weights = np.array([p.weight for p in PERSONAS])
        self._weights = self._weights / self._weights.sum()

    def generate(self, n_sessions: int = 500) -> pd.DataFrame:
        if n_sessions < 1:
            raise ValueError("n_sessions must be positive")
        rows: list[dict] = []
        persona_ids = self.rng.choice(len(PERSONAS), size=n_sessions, p=self._weights)
        for position, persona_id in enumerate(persona_ids):
            session_id = f"sim_{position:05d}_{int(self.rng.integers(0, 16**6)):06x}"
            start_ms = self.reference_time_ms - int(self.rng.integers(0, HISTORY_WINDOW_MS))
            rows.extend(self._session_events(session_id, PERSONAS[persona_id], start_ms))
        frame = pd.DataFrame(rows, columns=list(EVENT_COLUMNS))
        return frame.sort_values(["session_id", "timestamp_ms"], kind="stable").reset_index(drop=True)

    def _session_events(self, session_id: str, persona: PersonaProfile, start_ms: int) -> list[dict]:
        rng = self.rng
        converted = bool(rng.random() < persona.conversion_prob)
        visited = [s for s in PAGE_SECTIONS if rng.random() < persona.visit_probs[s]]
        if converted:
            visited = [s for s in PAGE_SECTIONS if s in visited or s in ("pricing", "checkout")]
        if "hero" not in visited:
            visited.insert(0, "hero")

        final_depth = float(np.clip(rng.normal(persona.scroll_mean, 12), 5, 100))
        events: list[dict] = []
        cursor = start_ms

        for position, section in enumerate(visited):
            dwell = self._dwell(section, persona)
            section_end = cursor + dwell
            events.append(self._row(session_id, "hover_dwell", section_end, section, value=dwell, tag="section"))

            depth = final_depth * (position + 1) / len(visited)
            events.append(self._row(session_id, "scroll_depth", cursor + dwell // 2, section, value=round(depth, 1)))
            events.append(self._mouse_event(session_id, persona, cursor + dwell // 3, section))
            events.extend(self._click_events(session_id, persona, section, cursor, dwell))
            events.extend(self._minor_events(session_id, persona, section, cursor, dwell))

            if section == "checkout":
                events.extend(self._checkout_events(session_id, persona, converted, cursor, dwell))
            cursor = section_end + int(rng.integers(300, 1500))

        events.extend(self._rage_events(session_id, persona, visited, start_ms, cursor))
        events.extend(self._tab_events(session_id, persona, start_ms, cursor))
        return events

    def _dwell(self, section: str, persona: PersonaProfile) -> int:
        median = BASE_DWELL_MS[section] * persona.dwell_scale
        return max(int(self.rng.lognormal(np.log(median), 0.45)), 300)

    def _mouse_event(self, session_id: str, persona: PersonaProfile, ts: int, section: str) -> dict:
        speed = float(self.rng.lognormal(np.log(persona.mouse_speed), 0.4))
        return self._row(session_id, "mouse_velocity", ts, section, value=round(speed, 1))

    def _click_events(
        self, session_id: str, persona: PersonaProfile, section: str, start: int, dwell: int
    ) -> list[dict]:
        rng = self.rng
        count = int(rng.poisson(persona.click_rate * dwell / 10_000))
        rows = []
        for _ in range(count):
            interactive = rng.random() < persona.interactive_share
            tag = str(rng.choice(INTERACTIVE_TAGS if interactive else PASSIVE_TAGS))
            rows.append(
                self._row(
                    session_id,
                    "click",
                    start + int(rng.integers(0, dwell)),
                    section,
                    tag=tag,
                    snippet=SECTION_CTA[section] if interactive else None,
                    x=float(rng.integers(20, 1200)),
                    y=float(rng.integers(20, 800)),
                )
            )
        return rows

    def _minor_events(
        self, session_id: str, persona: PersonaProfile, section: str, start: int, dwell: int
    ) -> list[dict]:
        rng = self.rng
        rows = []
        reading_bias = persona.dwell_scale
        for _ in range(int(rng.poisson(0.25 * reading_bias))):
            rows.append(
                self._row(session_id, "text_select", start + int(rng.integers(0, dwell)), section, value=float(rng.integers(8, 140)))
            )
        if rng.random() < 0.04:
            rows.append(self._row(session_id, "copy_paste", start + int(rng.integers(0, dwell)), section, value=1.0))
        if rng.random() < 0.05:
            rows.append(self._row(session_id, "dblclick", start + int(rng.integers(0, dwell)), section, tag="div"))
        if rng.random() < 0.02:
            rows.append(self._row(session_id, "contextmenu", start + int(rng.integers(0, dwell)), section, tag="img"))
        return rows

    def _checkout_events(
        self, session_id: str, persona: PersonaProfile, converted: bool, start: int, dwell: int
    ) -> list[dict]:
        rng = self.rng
        focus_ms = float(rng.lognormal(np.log(7000), 0.5))
        rows = [
            self._row(session_id, "form_focus", start + dwell // 2, "checkout", value=round(focus_ms), tag="input"),
            self._row(session_id, "key_activity", start + dwell // 2, "checkout", value=float(rng.poisson(24)), tag="input"),
        ]
        if converted:
            rows.append(
                self._row(
                    session_id,
                    "click",
                    start + dwell - 50,
                    "checkout",
                    tag="button",
                    snippet=SECTION_CTA["checkout"],
                    x=float(rng.integers(300, 900)),
                    y=float(rng.integers(300, 700)),
                    is_conversion=True,
                )
            )
        elif rng.random() < persona.abandon_prob:
            rows.append(self._row(session_id, "form_abandon", start + dwell - 20, "checkout", value=1.0, tag="form"))
        return rows

    def _rage_events(
        self, session_id: str, persona: PersonaProfile, visited: list[str], start: int, end: int
    ) -> list[dict]:
        rng = self.rng
        if rng.random() >= persona.rage_prob:
            return []
        bursts = 1 + int(rng.poisson(1.0))
        rows = []
        for _ in range(bursts):
            section = str(rng.choice(visited))
            rows.append(
                self._row(
                    session_id,
                    "rage_click",
                    int(rng.integers(start, max(end, start + 1))),
                    section,
                    value=float(rng.integers(3, 8)),
                    tag="button",
                )
            )
        return rows

    def _tab_events(self, session_id: str, persona: PersonaProfile, start: int, end: int) -> list[dict]:
        rng = self.rng
        hides = int(rng.poisson(persona.tab_hide_rate))
        rows = []
        for _ in range(hides):
            hidden_at = int(rng.integers(start, max(end, start + 1)))
            away_for = int(rng.integers(2000, 40_000))
            rows.append(self._row(session_id, "tab_visibility", hidden_at, None, value=0.0))
            rows.append(self._row(session_id, "tab_visibility", hidden_at + away_for, None, value=1.0))
        return rows

    @staticmethod
    def _row(
        session_id: str,
        event_type: str,
        timestamp_ms: int,
        section: Optional[str],
        value: float = 0.0,
        tag: Optional[str] = None,
        snippet: Optional[str] = None,
        x: Optional[float] = None,
        y: Optional[float] = None,
        is_conversion: bool = False,
    ) -> dict:
        selector = f"#{section} {tag}" if section and tag else None
        return {
            "session_id": session_id,
            "event_type": event_type,
            "timestamp_ms": int(timestamp_ms),
            "section": section,
            "tag": tag,
            "css_selector": selector,
            "text_snippet": snippet,
            "x": x,
            "y": y,
            "value": float(value),
            "is_conversion": is_conversion,
        }
