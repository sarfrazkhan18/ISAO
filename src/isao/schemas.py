"""Data contracts shared by the Phase 0 evaluation harness."""

from typing import Literal

from pydantic import BaseModel, Field


class Alarm(BaseModel):
    tag: str
    description: str
    priority: str
    state: str


class KeyValue(BaseModel):
    tag: str
    value: str
    unit: str


class HMIReading(BaseModel):
    """A transcription of visible HMI content, never an action recommendation."""

    screen_type: Literal[
        "alarm_summary", "process_overview", "trend", "faceplate", "unknown"
    ]
    alarms: list[Alarm] = Field(default_factory=list)
    key_values: list[KeyValue] = Field(default_factory=list)
    overall_state: str
    confidence: Literal["high", "medium", "low"]
    unreadable_regions: bool
