from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.streaming_experience import StreamingExperienceResponse
from app.services.measured_score_service import calculate_measured_score
from app.services.score_data_query_service import get_score_data_window

router = APIRouter(
    prefix="/streaming",
    tags=["Streaming Experience"],
)


@router.get(
    "/experience",
    response_model=StreamingExperienceResponse,
)
def get_streaming_experience(
    response: Response,
    device_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    window = get_score_data_window(db, device_id=device_id)
    return calculate_measured_score(window, "streaming")
