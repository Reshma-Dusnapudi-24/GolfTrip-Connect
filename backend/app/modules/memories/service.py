from collections import Counter
from io import BytesIO
from uuid import UUID

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.validation import no_control_characters
from app.core.api import conflict, denied, invalid, utc_now
from app.modules.ai.drafts import compose
from app.modules.audit import service as audit
from app.modules.authorization.permissions import Permission as P
from app.modules.decisions.models import Decision, DecisionRecord
from app.modules.decisions.service import present_record
from app.modules.finance.models import FinancialReconciliation
from app.modules.golf.models import GolfRound, RoundResult
from app.modules.memories.models import TripMedia, TripRecap
from app.modules.notifications.service import notify
from app.modules.planning.service import list_items
from app.modules.trips import service as trip_service
from app.modules.trips.authorization import require_trip_permission
from app.modules.trips.models import Trip, TripParticipant
from app.modules.trips.people import active_people, can, display_name, names_by_participant, with_permission
from app.modules.trips.schemas import TripCreate

MAX_BYTES, MAX_SIDE, MAX_PHOTOS = 5 * 1024 * 1024, 1600, 200
Image.MAX_IMAGE_PIXELS = 50_000_000


# ---------------------------------------------------------------- photos

def _present_media(m: TripMedia, names: dict, user_id: UUID, manager: bool) -> dict:
    return {"id": m.id, "caption": m.caption, "width": m.width, "height": m.height, "selected": m.selected,
            "by": names.get(m.uploaded_by, "Former member"), "created_at": m.created_at,
            "can_delete": manager or m.uploaded_by == user_id}


def list_media(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    _, me = require_trip_permission(db, user_id, trip_id, P.MEMORY_VIEW)
    names = {u.id: display_name(u) for _, u in active_people(db, trip_id)}
    return [_present_media(m, names, user_id, can(me, P.MEMORY_MANAGE)) for m in
            db.scalars(select(TripMedia).where(TripMedia.trip_id == trip_id).order_by(TripMedia.created_at))]


def add_media(db: Session, trip_id: UUID, raw: bytes, caption: str | None, user_id: UUID) -> UUID:
    """Re-encodes every photo, which proves it is an image and drops location and camera data."""
    trip, _ = require_trip_permission(db, user_id, trip_id, P.MEMORY_CONTRIBUTE)
    if trip.status == "cancelled":
        raise conflict("This trip was cancelled")
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "Photos can be up to 5 MB")
    try:  # the caption arrives as a form field, outside the request models
        caption = caption and no_control_characters(caption.strip()) or None
    except ValueError as exc:
        raise invalid(str(exc)) from exc
    if (db.scalar(select(func.count()).select_from(TripMedia).where(TripMedia.trip_id == trip_id)) or 0) >= MAX_PHOTOS:
        raise conflict(f"This trip already has {MAX_PHOTOS} photos")
    try:
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((MAX_SIDE, MAX_SIDE))
            clean, out = Image.frombytes("RGB", image.size, image.tobytes()), BytesIO()
            clean.save(out, "JPEG", quality=84)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise invalid("Upload a JPEG, PNG or WebP photo") from exc
    row = TripMedia(trip_id=trip_id, uploaded_by=user_id, caption=caption, content=out.getvalue(),
                    width=clean.width, height=clean.height)
    db.add(row)
    db.flush()
    audit.record(db, user_id, "media.added", "media", row.id, trip_id=trip_id)
    db.commit()
    return row.id


def _media(db: Session, media_id: UUID, user_id: UUID, permission: P) -> tuple[TripMedia, TripParticipant]:
    row = db.get(TripMedia, media_id)
    if row is None:
        raise denied()
    return row, require_trip_permission(db, user_id, row.trip_id, permission)[1]


def media_content(db: Session, media_id: UUID, user_id: UUID) -> bytes:
    return _media(db, media_id, user_id, P.MEMORY_VIEW)[0].content


def select_media(db: Session, media_id: UUID, selected: bool, user_id: UUID) -> None:
    row, _ = _media(db, media_id, user_id, P.MEMORY_MANAGE)
    row.selected = selected
    audit.record(db, user_id, "media.selected" if selected else "media.unselected", "media", row.id, trip_id=row.trip_id)
    db.commit()


def delete_media(db: Session, media_id: UUID, user_id: UUID) -> None:
    row, me = _media(db, media_id, user_id, P.MEMORY_CONTRIBUTE)
    if row.uploaded_by != user_id and not can(me, P.MEMORY_MANAGE):
        raise denied()
    audit.record(db, user_id, "media.deleted", "media", row.id, trip_id=row.trip_id)
    db.delete(row)
    db.commit()


# ---------------------------------------------------------------- archive and champions

def _final_rounds(db: Session, trip_id: UUID) -> list[tuple[GolfRound, RoundResult]]:
    out = []
    for r in db.scalars(select(GolfRound).where(GolfRound.trip_id == trip_id, GolfRound.status == "finalized")
                        .order_by(GolfRound.play_date, GolfRound.created_at)):
        out.append((r, db.scalar(select(RoundResult).where(RoundResult.round_id == r.id)
                                 .order_by(RoundResult.number.desc()).limit(1))))
    return out


def champions(db: Session, trip_id: UUID) -> dict:
    """Read straight from official results; ties stay ties."""
    names, games, wins = names_by_participant(db, trip_id), [], Counter()
    for r, official in _final_rounds(db, trip_id):
        for g in official.results:
            rows = [x for x in g["rows"] if x["id"] in g["winners"]]
            people = [names[UUID(m)] for x in rows for m in x["members"]]
            wins.update(set(people))
            games.append({"round": r.name, "game": g["title"], "winners": people,
                          "detail": g["matches"][-1]["text"] if g.get("matches") else rows[0]["value"] if rows else None,
                          "type": g["type"]})
    top = max(wins.values(), default=0)
    return {"games": games, "most_wins": {"count": top, "names": sorted(n for n, c in wins.items() if c == top)} if top else None}


def _latest_records(db: Session, trip_id: UUID) -> list[tuple[Decision, DecisionRecord]]:
    latest = {}
    for d, r in db.execute(select(Decision, DecisionRecord).join(DecisionRecord, DecisionRecord.decision_id == Decision.id)
                           .where(Decision.trip_id == trip_id, Decision.status == "finalized")
                           .order_by(Decision.created_at, DecisionRecord.number)):
        latest[d.id] = (d, r)
    return list(latest.values())


def archive(db: Session, trip_id: UUID, user_id: UUID) -> dict:
    """The lasting record. Each part keeps the permission it had while the trip was live."""
    from app.modules.golf.service import _named
    trip, me = require_trip_permission(db, user_id, trip_id, P.MEMORY_VIEW)
    names = names_by_participant(db, trip_id)
    closing = db.scalar(select(FinancialReconciliation).where(
        FinancialReconciliation.trip_id == trip_id, FinancialReconciliation.closed.is_(True)).limit(1))
    recap = db.scalar(select(TripRecap).where(TripRecap.trip_id == trip_id, TripRecap.status == "approved")
                      .order_by(TripRecap.version.desc()).limit(1))
    finance = {"closed_at": closing.created_at} if closing else None
    if closing and can(me, P.FINANCE_VIEW_ALL):
        finance |= {k: v for k, v in closing.figures.items() if k not in ("items", "blockers")}
    return {
        "trip": {"id": trip.id, "name": trip.name, "destination": trip.destination, "start_date": trip.start_date,
                 "end_date": trip.end_date, "status": trip.status},
        "golfers": [display_name(u) for p, u in active_people(db, trip_id) if can(p, P.SCORE_SUBMIT) and p.rsvp_status == "confirmed"],
        "decisions": [{"title": d.title, **present_record(r, can(me, P.DECISION_VIEW_PRIVATE_NOTES))}
                      for d, r in _latest_records(db, trip_id)],
        "itinerary": [i for i in list_items(db, trip_id, user_id) if not i["cancelled"]],
        "finance": finance,
        "rounds": [{"id": r.id, "name": r.name, "play_date": r.play_date, "results": _named(o.results, names)}
                   for r, o in _final_rounds(db, trip_id)],
        "champions": champions(db, trip_id),
        "photos": [m for m in list_media(db, trip_id, user_id) if m["selected"]],
        "recap": _present_recap(recap) if recap else None,
    }


# ---------------------------------------------------------------- recap

def _facts(db: Session, trip: Trip) -> list[dict]:
    """Approved, group-visible facts only: no money, private notes, travel or individual votes."""
    facts = []

    def add(topic, text, source):
        facts.append({"id": f"F{len(facts) + 1}", "topic": topic, "text": text, "source": source})

    where = f" in {trip.destination}" if trip.destination else ""
    when = f" from {trip.start_date:%B} {trip.start_date.day} to {trip.end_date:%B} {trip.end_date.day}, {trip.end_date.year}" \
        if trip.start_date and trip.end_date else ""
    golfers = sum(1 for p, _ in active_people(db, trip.id) if can(p, P.SCORE_SUBMIT) and p.rsvp_status == "confirmed")
    add("The trip", f"{trip.name}: {golfers} golfers{where}{when}.", f"trip:{trip.id}")
    for d, r in _latest_records(db, trip.id):
        add("How we decided", f"{d.title}: the group went with {r.outcome_title}, "
            f"with {r.summary['participation']['percent']}% of golfers responding.", f"decision_record:{r.id}")
    names = names_by_participant(db, trip.id)
    for row, official in _final_rounds(db, trip.id):
        for g in official.results:
            rows = [x for x in g["rows"] if x["id"] in g["winners"]]
            if not rows:
                text = f"{row.name}, {g['title']}: nobody won outright."
            else:
                who = join_names([names[UUID(m)] for x in rows for m in x["members"]])
                value = rows[0]["value"]
                detail = {"stroke": f" with {value}", "team": f" with {value}", "stableford": f" with {value} points",
                          "skins": f" with {value} skin{'s' if value != 1 else ''}"}.get(g["type"], "")
                if g["type"] == "match" and len(rows) == 1:
                    detail = f", {g['matches'][0]['text']}"
                text = f"{row.name}, {g['title']}: {who} {'shared it' if len(rows) > 1 else 'won'}{detail}."
            add("On the course", text, f"round_result:{official.id}")
    return facts


def join_names(names: list[str]) -> str:
    """"A", "A and B", "A, B and C"."""
    *others, last = names
    return f"{', '.join(others)} and {last}" if others else last


def _present_recap(r: TripRecap) -> dict:
    return {"id": r.id, "version": r.version, "status": r.status, "sections": r.content["sections"],
            "generator": r.content["generator"], "facts": r.facts, "organizer_note": r.organizer_note,
            "created_at": r.created_at, "reviewed_at": r.reviewed_at}


def draft_recap(db: Session, trip_id: UUID, user_id: UUID) -> dict:
    trip, _ = require_trip_permission(db, user_id, trip_id, P.MEMORY_APPROVE_RECAP)
    if trip.status not in ("completed", "closed"):
        raise conflict("Finish the trip before writing its recap")
    facts, names = _facts(db, trip), set(names_by_participant(db, trip_id).values())
    db.rollback()  # do not hold a database transaction open while the model thinks
    content = compose(facts, "a friendly recap of a golf trip", names)
    require_trip_permission(db, user_id, trip_id, P.MEMORY_APPROVE_RECAP, for_update=True)
    version = (db.scalar(select(func.max(TripRecap.version)).where(TripRecap.trip_id == trip_id)) or 0) + 1
    recap = TripRecap(trip_id=trip_id, version=version, facts=facts, content=content, created_by=user_id)
    db.add(recap)
    db.flush()
    audit.record(db, user_id, "recap.drafted", "recap", recap.id, trip_id=trip_id, data={"generator": content["generator"]})
    db.commit()
    return _present_recap(recap)


def list_recaps(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    require_trip_permission(db, user_id, trip_id, P.MEMORY_APPROVE_RECAP)
    return [_present_recap(r) for r in db.scalars(select(TripRecap).where(TripRecap.trip_id == trip_id)
                                                  .order_by(TripRecap.version.desc()))]


def review_recap(db: Session, recap_id: UUID, approve: bool, note: str | None, user_id: UUID) -> dict:
    recap = db.get(TripRecap, recap_id)
    if recap is None:
        raise denied()
    trip, _ = require_trip_permission(db, user_id, recap.trip_id, P.MEMORY_APPROVE_RECAP, for_update=True)
    db.refresh(recap)
    if recap.status != "draft":
        raise conflict(f"This draft was already {recap.status}")
    if approve and [f["text"] for f in _facts(db, trip)] != [f["text"] for f in recap.facts]:
        raise conflict("Results changed since this draft was written. Create a new draft.")
    recap.status, recap.organizer_note = "approved" if approve else "rejected", note
    recap.reviewed_by, recap.reviewed_at = user_id, utc_now()
    audit.record(db, user_id, f"recap.{recap.status}", "recap", recap.id, trip_id=recap.trip_id)
    if approve:
        notify(db, set(with_permission(db, trip.id, P.MEMORY_VIEW)) - {user_id}, "memories", f"The {trip.name} recap is ready",
               "Results, decisions and photos in one place.", trip_id=trip.id, link=f"/trips/{trip.id}/memories")
    db.commit()
    return _present_recap(recap)


# ---------------------------------------------------------------- next trip

def start_next_trip(db: Session, trip_id: UUID, name: str, user_id: UUID) -> UUID:
    """A fresh draft with the same golfers invited. No money, votes, travel or handicaps carry over."""
    old, _ = require_trip_permission(db, user_id, trip_id, P.TRIP_UPDATE)
    if old.status not in ("completed", "closed"):
        raise conflict("Finish this trip before starting the next one")
    group_id, people = old.group_id, [(p.user_id, p.role) for p, _ in active_people(db, trip_id)
                                      if can(p, P.TRIP_RSVP) and p.user_id != user_id and p.role != "guest"]
    new = trip_service.create_trip(db, TripCreate(group_id=group_id, name=name), user_id)
    db.get(Trip, new.id).copied_from_trip_id = trip_id
    # Elevated roles are given again on purpose, never inherited.
    db.add_all(TripParticipant(trip_id=new.id, user_id=uid, role="player", rsvp_status="invited") for uid, _ in people)
    audit.record(db, user_id, "trip.started_from", "trip", new.id, trip_id=new.id, data={"previous_trip": trip_id})
    notify(db, [uid for uid, _ in people], "invitation", f"You are invited: {name}", "The next trip is taking shape. Say if you are in.",
           trip_id=new.id, link=f"/trips/{new.id}")
    db.commit()
    return new.id
