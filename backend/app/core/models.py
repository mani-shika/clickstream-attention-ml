from typing import Literal, Optional, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator

PAGE_SECTIONS = ("hero", "features", "pricing", "testimonials", "faq", "checkout")

EventType = Literal[
    "click",
    "dblclick",
    "contextmenu",
    "hover_dwell",
    "mouse_velocity",
    "scroll_depth",
    "text_select",
    "copy_paste",
    "form_focus",
    "form_abandon",
    "key_activity",
    "tab_visibility",
    "rage_click",
]
EVENT_TYPES = get_args(EventType)

EVENT_COLUMNS = (
    "session_id",
    "event_type",
    "timestamp_ms",
    "section",
    "tag",
    "css_selector",
    "text_snippet",
    "x",
    "y",
    "value",
    "is_conversion",
)

SNIPPET_MAX_CHARS = 60
MAX_BATCH_SIZE = 1000


class ClickstreamEvent(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    event_type: EventType
    timestamp_ms: int = Field(ge=0)
    section: Optional[str] = Field(default=None, max_length=40)
    tag: Optional[str] = Field(default=None, max_length=20)
    css_selector: Optional[str] = Field(default=None, max_length=200)
    text_snippet: Optional[str] = None
    x: Optional[float] = Field(default=None, allow_inf_nan=False)
    y: Optional[float] = Field(default=None, allow_inf_nan=False)
    value: float = Field(default=0.0, allow_inf_nan=False)
    is_conversion: bool = False

    @field_validator("section", "tag")
    @classmethod
    def normalise_label(cls, value: Optional[str]) -> Optional[str]:
        return value.strip().lower() if value else value

    @field_validator("text_snippet")
    @classmethod
    def truncate_snippet(cls, value: Optional[str]) -> Optional[str]:
        return value[:SNIPPET_MAX_CHARS] if value else value


class EventBatch(BaseModel):
    events: list[ClickstreamEvent] = Field(min_length=1, max_length=MAX_BATCH_SIZE)


class UserSession(BaseModel):
    model_config = ConfigDict(extra="ignore")

    session_id: str
    duration_ms: float = Field(ge=0)
    max_scroll_depth: float = Field(ge=0, le=100)
    click_count: int = Field(ge=0)
    meaningful_clicks: int = Field(ge=0)
    rage_clicks: int = Field(ge=0)
    form_abandons: int = Field(ge=0)
    tab_switches: int = Field(ge=0)
    engagement_score: float = Field(ge=0, le=100)
    friction_index: float = Field(ge=0)
    converted: bool
    segment: Optional[str] = None


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
