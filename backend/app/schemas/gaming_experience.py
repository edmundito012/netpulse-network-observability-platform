from app.schemas.score_data_quality import MeasuredScoreResponse


class GamingExperienceResponse(MeasuredScoreResponse):
    gaming_score: int | None = None
    competitive_ready: bool | None = None
    ping_stability: str | None = None
    lag_spike_risk: str | None = None
    rubber_banding_risk: str | None = None
    hit_registration: str | None = None
    recommended_games: list[str] | None = None
    recommendation: str | None = None
