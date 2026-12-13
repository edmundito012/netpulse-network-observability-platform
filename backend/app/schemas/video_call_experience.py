from app.schemas.score_data_quality import MeasuredScoreResponse


class VideoCallExperienceResponse(MeasuredScoreResponse):
    video_call_score: int | None = None
    quality: str | None = None
    zoom_ready: bool | None = None
    teams_ready: bool | None = None
    meet_ready: bool | None = None
    discord_ready: bool | None = None
    audio_drop_risk: str | None = None
    video_freeze_risk: str | None = None
    recommendation: str | None = None
