"""Calculate experience scores from a validated, single-device window."""

from dataclasses import asdict

from app.services.gaming_experience_service import GamingExperienceService
from app.services.latency_intelligence_service import LatencyIntelligenceService
from app.services.network_health_score_service import NetworkHealthScoreService
from app.services.score_data_quality_service import ScoreDataWindow
from app.services.streaming_experience_service import StreamingExperienceService
from app.services.video_call_experience_service import VideoCallExperienceService

SCORE_FIELDS = {
    "health": "health_score",
    "gaming": "gaming_score",
    "streaming": "streaming_score",
    "video": "video_call_score",
}


def calculate_measured_score(window: ScoreDataWindow, kind: str) -> dict:
    if kind not in SCORE_FIELDS:
        raise ValueError("Unknown experience score")

    response = {
        "available": window.available,
        "data_quality": dict(window.metadata),
        "inputs": None,
        SCORE_FIELDS[kind]: None,
    }
    if not window.available:
        return response

    latest = window.complete_samples[-1]
    latency = float(latest.response_time_ms)
    jitter = float(latest.jitter_ms)
    loss = float(latest.packet_loss_percent)
    intelligence = LatencyIntelligenceService.analyze(
        latencies=[float(sample.response_time_ms) for sample in window.complete_samples]
    )
    inputs = {
        "latency_ms": latency,
        "jitter_ms": jitter,
        "packet_loss_percent": loss,
        "latency_spread_ms": intelligence.latency_spread_ms,
        "latency_spike_detected": intelligence.latency_spike_detected,
        "measurement_policy": "latest_complete_sample_with_window_latency_context",
    }

    if kind == "health":
        stability = round(max(0.0, min(100.0, 100.0 - intelligence.latency_spread_ms)))
        inputs["stability_method"] = "clamped_100_minus_latency_spread_ms_v1"
        result = NetworkHealthScoreService.analyze(
            latency_score=NetworkHealthScoreService.latency_score(latency),
            jitter_score=NetworkHealthScoreService.jitter_score(jitter),
            packet_loss_score=NetworkHealthScoreService.packet_loss_score(loss),
            stability_score=stability,
        )
    elif kind == "gaming":
        result = GamingExperienceService.analyze(
            latency_ms=latency,
            jitter_ms=jitter,
            packet_loss_percent=loss,
            latency_spread_ms=intelligence.latency_spread_ms,
            latency_spike_detected=intelligence.latency_spike_detected,
        )
    elif kind == "streaming":
        result = StreamingExperienceService.analyze(
            latency_ms=latency,
            jitter_ms=jitter,
            packet_loss_percent=loss,
        )
    else:
        result = VideoCallExperienceService.analyze(
            latency_ms=latency,
            jitter_ms=jitter,
            packet_loss_percent=loss,
        )

    return {**response, **asdict(result), "inputs": inputs}
