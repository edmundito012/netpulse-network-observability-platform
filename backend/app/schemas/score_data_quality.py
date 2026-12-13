from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ScoreDataQuality(BaseModel):
    status: Literal[
        "READY",
        "NO_DATA",
        "FUTURE_TIMESTAMP",
        "STALE",
        "INCOMPLETE",
        "INSUFFICIENT_SAMPLES",
    ]
    device_id: int | None
    evaluated_at: datetime
    window_seconds: int
    minimum_samples: int
    stale_after_seconds: int
    samples_in_window: int
    complete_samples: int
    missing_measurements: dict[str, int]
    invalid_measurements: dict[str, int]
    latest_sample_at: datetime | None
    age_seconds: float | None
    window_start: datetime | None
    window_end: datetime | None
    selection: Literal["explicit_device", "latest_metric_device"]
    sample_limit: int


class ScoreInputs(BaseModel):
    latency_ms: float
    jitter_ms: float
    packet_loss_percent: float
    latency_spread_ms: float
    latency_spike_detected: bool
    measurement_policy: str
    stability_method: str | None = None


class MeasuredScoreResponse(BaseModel):
    available: bool
    data_quality: ScoreDataQuality
    inputs: ScoreInputs | None
