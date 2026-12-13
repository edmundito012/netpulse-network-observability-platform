from app.schemas.score_data_quality import MeasuredScoreResponse


class StreamingExperienceResponse(MeasuredScoreResponse):
    streaming_score: int | None = None
    quality: str | None = None
    recommended_resolution: str | None = None
    buffering_risk: str | None = None
    live_stream_ready: bool | None = None
    recommended_platforms: list[str] | None = None
    recommendation: str | None = None
