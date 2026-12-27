from uuid import UUID

from fastapi import APIRouter

from app.core.api import DB, CurrentUser, RequestModel, conflict, denied, utc_now
from app.modules.audit import service as audit
from app.modules.authorization.permissions import Permission as P
from app.modules.commerce.inventory import get_inventory
from app.modules.commerce.models import IntentEvent
from app.modules.decisions import service as decisions
from app.modules.decisions.schemas import LateAction, OptionCreate
from app.modules.preferences.models import PreferenceProfile
from app.modules.trips.authorization import require_trip_permission

router = APIRouter(tags=["Golf packages"])


class AddOfferIn(LateAction, RequestModel):
    decision_id: UUID


def _offer(ref: str) -> dict:
    offer = next((o for o in get_inventory().offers() if o["ref"] == ref), None)
    if offer is None:
        raise denied()
    return offer


@router.get("/trips/{trip_id}/golftrip-offers")
def offers(trip_id: UUID, db: DB, user: CurrentUser) -> dict:
    require_trip_permission(db, user.id, trip_id, P.COMMERCE_VIEW)
    inventory = get_inventory()
    return {"source": inventory.name, "is_mock": inventory.is_mock, "offers": inventory.offers()}


@router.post("/trips/{trip_id}/golftrip-offers/{ref}:add", status_code=201)
def add_to_decision(trip_id: UUID, ref: str, data: AddOfferIn, db: DB, user: CurrentUser) -> dict:
    """Adds the offer as an ordinary option: same rules, no preference over the group's own ideas."""
    trip, _ = require_trip_permission(db, user.id, trip_id, P.DECISION_VIEW)
    if trip.currency != "USD":
        raise conflict("These sample packages are priced in US dollars, and this trip is not")
    offer = {k: v for k, v in _offer(ref).items() if k != "ref"}
    option = OptionCreate(**offer, **data.model_dump(), source_name=get_inventory().name, source_checked_at=utc_now())
    return {"id": decisions.add_option(db, trip_id, option, user.id)}


@router.post("/trips/{trip_id}/golftrip-offers/{ref}:interested", status_code=204)
def interested(trip_id: UUID, ref: str, db: DB, user: CurrentUser) -> None:
    require_trip_permission(db, user.id, trip_id, P.COMMERCE_VIEW)
    _offer(ref)
    profile = db.get(PreferenceProfile, user.id)
    if profile is None or not profile.share_with_golftrip:
        raise conflict("Turn on sharing with GolfTrip Connect in your preferences first")
    db.add(IntentEvent(user_id=user.id, trip_id=trip_id, offer_ref=ref))
    audit.record(db, user.id, "intent.shared", "offer", ref, trip_id=trip_id)
    db.commit()
