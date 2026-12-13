from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.video_call_experience import VideoCallExperienceResponse
from app.services.measured_score_service import calculate_measured_score
from app.services.score_data_query_service import get_score_data_window

router = APIRouter(
    prefix="/video-calls",
    tags=["Video Calls"],
)


@router.get(
    "/experience",
    response_model=VideoCallExperienceResponse,
)
def get_video_call_experience(
    response: Response,
    device_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    window = get_score_data_window(db, device_id=device_id)
    return calculate_measured_score(window, "video")
