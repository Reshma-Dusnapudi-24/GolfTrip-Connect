from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Response, UploadFile
from pydantic import Field

from app.core.validation import Label
from app.core.api import DB, CurrentUser, RequestModel
from app.modules.memories import service

router = APIRouter(tags=["Memories"])


class SelectIn(RequestModel):
    selected: bool


class ReviewIn(RequestModel):
    approve: bool
    organizer_note: str | None = Field(default=None, max_length=1000)


class NextTripIn(RequestModel):
    name: Label = Field(min_length=2, max_length=150)


@router.get("/trips/{trip_id}/archive")
def archive(trip_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.archive(db, trip_id, user.id)


@router.get("/trips/{trip_id}/media")
def media(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.list_media(db, trip_id, user.id)


@router.post("/trips/{trip_id}/media", status_code=201)
def upload(trip_id: UUID, db: DB, user: CurrentUser, file: Annotated[UploadFile, File()],
           caption: Annotated[str | None, Form(max_length=300)] = None) -> dict:
    return {"id": service.add_media(db, trip_id, file.file.read(service.MAX_BYTES + 1), caption, user.id)}


@router.get("/media/{media_id}")
def content(media_id: UUID, db: DB, user: CurrentUser) -> Response:
    return Response(service.media_content(db, media_id, user.id), media_type="image/jpeg",
                    headers={"X-Content-Type-Options": "nosniff"})


@router.put("/media/{media_id}/selected", status_code=204)
def select_media(media_id: UUID, data: SelectIn, db: DB, user: CurrentUser) -> None:
    service.select_media(db, media_id, data.selected, user.id)


@router.delete("/media/{media_id}", status_code=204)
def delete_media(media_id: UUID, db: DB, user: CurrentUser) -> None:
    service.delete_media(db, media_id, user.id)


@router.get("/trips/{trip_id}/recaps")
def recaps(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.list_recaps(db, trip_id, user.id)


@router.post("/trips/{trip_id}/recaps", status_code=201)
def draft(trip_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.draft_recap(db, trip_id, user.id)


@router.post("/recaps/{recap_id}:review")
def review(recap_id: UUID, data: ReviewIn, db: DB, user: CurrentUser) -> dict:
    return service.review_recap(db, recap_id, data.approve, data.organizer_note, user.id)


@router.post("/trips/{trip_id}:start-next", status_code=201)
def start_next(trip_id: UUID, data: NextTripIn, db: DB, user: CurrentUser) -> dict:
    return {"id": service.start_next_trip(db, trip_id, data.name, user.id)}
