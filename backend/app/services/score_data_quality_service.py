"""Evaluate whether one device series supports a current experience score."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite

FIELDS = ("response_time_ms", "jitter_ms", "packet_loss_percent")


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def valid_measurement(value: object, field: str) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return (
        isfinite(value)
        and value >= 0
        and (field != "packet_loss_percent" or value <= 100)
    )


@dataclass(frozen=True)
class ScoreDataWindow:
    metadata: dict
    complete_samples: tuple

    @property
    def available(self) -> bool:
        return self.metadata["status"] == "READY"


def evaluate_score_window(
    samples: list,
    *,
    device_id: int | None,
    now: datetime,
    interval_seconds: int,
    window_seconds: int = 300,
    minimum_samples: int = 3,
) -> ScoreDataWindow:
    if interval_seconds <= 0 or window_seconds <= 0 or minimum_samples < 1:
        raise ValueError("Window settings must be positive")
    if any(sample.device_id != device_id for sample in samples):
        raise ValueError("Score samples must belong to one device")

    now = utc(now)
    ordered = sorted(samples, key=lambda sample: (utc(sample.checked_at), sample.id))
    cutoff = now - timedelta(seconds=window_seconds)
    recent = [sample for sample in ordered if cutoff <= utc(sample.checked_at) <= now]
    complete = tuple(
        sample
        for sample in recent
        if getattr(sample.status, "value", sample.status) == "ONLINE"
        and all(valid_measurement(getattr(sample, field), field) for field in FIELDS)
    )
    latest = ordered[-1] if ordered else None
    age = (now - utc(latest.checked_at)).total_seconds() if latest else None
    missing = {
        field: sum(getattr(sample, field) is None for sample in recent)
        for field in FIELDS
    }
    invalid = {
        field: sum(
            getattr(sample, field) is not None
            and not valid_measurement(getattr(sample, field), field)
            for sample in recent
        )
        for field in FIELDS
    }

    if latest is None:
        status = "NO_DATA"
    elif age < 0:
        status = "FUTURE_TIMESTAMP"
    elif age > interval_seconds * 3:
        status = "STALE"
    elif latest not in complete:
        status = "INCOMPLETE"
    elif len(complete) < minimum_samples:
        status = "INSUFFICIENT_SAMPLES"
    else:
        status = "READY"

    return ScoreDataWindow(
        metadata={
            "status": status,
            "device_id": device_id,
            "evaluated_at": now,
            "window_seconds": window_seconds,
            "minimum_samples": minimum_samples,
            "stale_after_seconds": interval_seconds * 3,
            "samples_in_window": len(recent),
            "complete_samples": len(complete),
            "missing_measurements": missing,
            "invalid_measurements": invalid,
            "latest_sample_at": utc(latest.checked_at) if latest else None,
            "age_seconds": max(0.0, age) if age is not None else None,
            "window_start": utc(recent[0].checked_at) if recent else None,
            "window_end": utc(recent[-1].checked_at) if recent else None,
        },
        complete_samples=complete,
    )
