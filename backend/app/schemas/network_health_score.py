from app.schemas.score_data_quality import MeasuredScoreResponse


class NetworkHealthScoreResponse(MeasuredScoreResponse):
    health_score: int | None = None
    grade: str | None = None
    latency_score: int | None = None
    jitter_score: int | None = None
    packet_loss_score: int | None = None
    stability_score: int | None = None
    bottleneck: str | None = None
    recommendation: str | None = None
