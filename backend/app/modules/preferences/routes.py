from typing import Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import delete as sql_delete

from app.core.validation import Label
from app.core.api import DB, CurrentUser, RequestModel, utc_now
from app.modules.audit import service as audit
from app.modules.commerce.models import IntentEvent
from app.modules.preferences.models import PreferenceProfile

router = APIRouter(prefix="/preferences", tags=["Preferences"])


class PreferenceItem(RequestModel):
    key: Literal["home_airport", "budget", "room", "course_quality", "difficulty", "travel", "dining", "loyalty", "other"]
    value: Label = Field(min_length=1, max_length=300)
    suppressed: bool = False


class ProfileIn(RequestModel):
    consent: Literal[True]  # storing anything requires explicit consent
    share_with_golftrip: bool = False
    items: list[PreferenceItem] = Field(max_length=30)


def _forget_shared(db: DB, user_id) -> None:
    """Withdrawing consent removes what was shared under it."""
    db.execute(sql_delete(IntentEvent).where(IntentEvent.user_id == user_id))


@router.get("/me")
def read(db: DB, user: CurrentUser) -> dict:
    profile = db.get(PreferenceProfile, user.id)
    if profile is None:
        return {"consent": False, "share_with_golftrip": False, "items": []}
    return {"consent": True, "share_with_golftrip": profile.share_with_golftrip, "items": profile.items}


@router.put("/me")
def save(data: ProfileIn, db: DB, user: CurrentUser) -> dict:
    profile = db.get(PreferenceProfile, user.id) or PreferenceProfile(user_id=user.id, consented_at=utc_now())
    profile.share_with_golftrip = data.share_with_golftrip
    profile.items = [i.model_dump() for i in data.items]
    db.add(profile)
    if not data.share_with_golftrip:
        _forget_shared(db, user.id)
    audit.record(db, user.id, "preferences.saved", "preference_profile", user.id,
                 data={"share_with_golftrip": data.share_with_golftrip})
    db.commit()
    return read(db, user)


@router.delete("/me", status_code=204)
def delete(db: DB, user: CurrentUser) -> None:
    profile = db.get(PreferenceProfile, user.id)
    if profile:
        db.delete(profile)
        _forget_shared(db, user.id)
        audit.record(db, user.id, "preferences.deleted", "preference_profile", user.id)
        db.commit()
