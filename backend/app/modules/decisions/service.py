import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.api import conflict, denied, invalid, utc_now
from app.modules.audit import service as audit
from app.modules.audit.models import AuditEvent
from app.modules.authorization.permissions import Permission as P
from app.modules.decisions.models import (
    OptionSuggestion,
    Decision, DecisionOption, DecisionOptionVersion, DecisionRecord, VoteConstraint, VoteResponse,
)
from app.modules.decisions.schemas import (
    DeadlineIn, DecisionCreate, FinalizeIn, LateAction, OptionBase, OptionCreate, VoteIn,
)
from app.modules.decisions.tally import METHODS, tally
from app.modules.notifications.service import notify
from app.modules.trips.authorization import require_trip_permission
from app.modules.trips.people import active_people, can, display_name, with_permission

PARTICIPATION_TARGET = 80  # percent, section 3 "Golfer agency"
SMALL_COHORT = 3
LOCKED_TRIP = {"completed", "closed", "cancelled"}


# ---------------------------------------------------------------- loading

def _load(db: Session, decision_id: UUID, user_id: UUID, permission: P, lock: bool = False):
    decision = db.get(Decision, decision_id)
    if decision is None:
        raise denied()
    trip, me = require_trip_permission(db, user_id, decision.trip_id, permission)
    if lock:
        decision = db.scalar(select(Decision).where(Decision.id == decision_id)
                             .with_for_update().execution_options(populate_existing=True))
        if trip.status in LOCKED_TRIP:
            raise conflict("This trip no longer accepts changes")
    return decision, trip, me


def _options(db: Session, decision_id: UUID) -> list[tuple[DecisionOption, DecisionOptionVersion]]:
    rows = db.execute(
        select(DecisionOption, DecisionOptionVersion).join(
            DecisionOptionVersion, (DecisionOptionVersion.option_id == DecisionOption.id)
            & (DecisionOptionVersion.version == DecisionOption.version))
        .where(DecisionOption.decision_id == decision_id).order_by(DecisionOption.position))
    return [(option, version) for option, version in rows]


def _current_votes(db: Session, decision_id: UUID) -> list[VoteResponse]:
    """The votes that count. Someone removed from the trip, or who declined, keeps their rows but not their say (DEC-013)."""
    voters = {u.id for _, u in eligible_voters(db, db.get(Decision, decision_id).trip_id)}
    return [v for v in db.scalars(select(VoteResponse).where(
        VoteResponse.decision_id == decision_id, VoteResponse.is_current.is_(True))
        .order_by(VoteResponse.created_at, VoteResponse.id)) if v.voter_id in voters]


def _constraints(db: Session, votes: list[VoteResponse]) -> list[tuple[VoteConstraint, UUID]]:
    voters = {v.id: v.voter_id for v in votes}
    rows = db.scalars(select(VoteConstraint).where(VoteConstraint.response_id.in_(voters)))
    return [(c, voters[c.response_id]) for c in rows]


def is_open(decision: Decision) -> bool:
    return decision.status == "open" and utc_now() < decision.deadline


def is_revealed(decision: Decision) -> bool:
    return decision.status == "finalized" or decision.reveal == "live" or (
        decision.status in ("open", "closed") and not is_open(decision))


def eligible_voters(db: Session, trip_id: UUID):
    return [(p, u) for p, u in active_people(db, trip_id)
            if can(p, P.DECISION_VOTE) and p.rsvp_status != "declined"]


# ---------------------------------------------------------------- tallying

def countable_ballots(options: list[DecisionOption], votes: list[VoteResponse]) -> list[dict]:
    """Keep only answers about option versions the voter saw and that still count."""
    minimum = {str(o.id): o.min_vote_version for o in options if not o.withdrawn_reason}
    return [
        {oid: answer for oid, answer in vote.ballot.items()
         if oid in minimum and vote.option_versions.get(oid, 0) >= minimum[oid]}
        for vote in votes
    ]


def _results(decision: Decision, options: list[DecisionOption], votes: list[VoteResponse]) -> dict:
    live = [o for o in options if not o.withdrawn_reason]
    result = tally(decision.method, [str(o.id) for o in live], countable_ballots(options, votes))
    minimum = {str(o.id): o.min_vote_version for o in live}
    for row in result["rows"]:
        oid = row["option_id"]
        row["not_seen_by"] = sum(1 for v in votes if v.option_versions.get(oid, 0) < minimum[oid])
    return result


def _emptied(vote: VoteResponse, withdrawn: set[str]) -> bool:
    """Everything this voter chose has been withdrawn, so their say now counts for nothing."""
    chosen = {oid for oid, answer in vote.ballot.items() if answer not in (False, None, "no")}
    return bool(chosen) and chosen <= withdrawn


def _participation(db: Session, decision: Decision, votes: list[VoteResponse]) -> dict:
    withdrawn = {str(o.id) for o, _ in _options(db, decision.id) if o.withdrawn_reason}
    by_voter = {v.voter_id: v for v in votes}
    blocked = {voter for c, voter in _constraints(db, votes) if c.resolved_at is None}
    people = []
    for _, user in eligible_voters(db, decision.trip_id):
        vote = by_voter.get(user.id)
        status = ("not_responded" if vote is None
                  else "needs_review" if vote.options_version < decision.review_version or _emptied(vote, withdrawn)
                  else "blocked" if user.id in blocked else "responded")
        people.append({"user_id": user.id, "name": display_name(user), "status": status})
    done = sum(1 for p in people if p["status"] in ("responded", "blocked"))
    return {
        "eligible": len(people), "responded": done,
        "percent": round(100 * done / len(people)) if people else 0,
        "target_percent": PARTICIPATION_TARGET, "people": people,
    }


def _reason_counts(votes: list[VoteResponse], option_id: UUID | None = None) -> list[dict]:
    counts = Counter(
        reason["code"] for vote in votes
        for reason in {(r["code"], r.get("option_id")): r for r in vote.reasons}.values()
        if option_id is None or reason.get("option_id") == str(option_id))
    return [{"code": code, "count": n} for code, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


# ---------------------------------------------------------------- presentation

WORD_NUMBERS = {w: n for n, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), start=1)}
ROUNDS_SAID = re.compile(rf"\b(\d+|{'|'.join(WORD_NUMBERS)})\s+(?:golf\s+)?rounds?\b", re.IGNORECASE)


def _warnings(golf_rounds: int | None, inclusions: str | None) -> list[str]:
    """Point out, without changing anything, where the structured rounds and the wording disagree."""
    said = ROUNDS_SAID.search(inclusions or "")
    if golf_rounds is None or said is None:
        return []
    number = said[1].lower()
    stated = int(number) if number.isdigit() else WORD_NUMBERS[number]
    if stated == golf_rounds:
        return []
    return [f"Golf is recorded as {golf_rounds} round(s) but the inclusions say \u201c{said[0]}\u201d. Check with the source."]

def _money(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def present_option(option: DecisionOption, v: DecisionOptionVersion, golfers: int, added_by: str) -> dict:
    """Normalized attributes beside the original source, with unknowns named (DEC-001/002)."""
    per_person, estimate, note = v.price_amount, v.price_is_estimate, None
    if v.price_basis == "group" and v.price_amount is not None:
        if golfers:
            per_person = (v.price_amount / golfers).quantize(Decimal("0.01"), ROUND_HALF_UP)
            estimate, note = True, f"Group price of {v.price_amount} {v.currency} divided by {golfers} golfers"
        else:
            per_person, note = None, f"Group price of {v.price_amount} {v.currency}; the number of golfers is not known yet"
    known = {
        "price": v.price_amount, "dates": v.start_date and v.end_date, "travel time": v.travel_minutes,
        "golf included": v.golf_rounds, "lodging": v.lodging, "cancellation terms": v.cancellation,
        "inclusions": v.inclusions, "exclusions": v.exclusions, "expiry": v.expires_at,
    }
    now = utc_now()
    return {
        "id": option.id, "version": option.version, "title": v.title, "kind": v.kind,
        "source_name": v.source_name, "source_url": v.source_url, "source_checked_at": v.source_checked_at,
        "checked_days_ago": max((now - v.source_checked_at).days, 0),
        "expires_at": v.expires_at, "expired": bool(v.expires_at and v.expires_at <= now),
        "price_amount": _money(v.price_amount), "price_basis": v.price_basis, "currency": v.currency,
        "per_person": _money(per_person), "per_person_is_estimate": estimate if per_person is not None else None,
        "per_person_note": note, "inclusions": v.inclusions, "exclusions": v.exclusions,
        "start_date": v.start_date, "end_date": v.end_date, "travel_minutes": v.travel_minutes,
        "golf_rounds": v.golf_rounds, "lodging": v.lodging, "cancellation": v.cancellation,
        "loyalty_benefits": v.loyalty_benefits, "attachments": v.attachments,
        "unknowns": [name for name, value in known.items() if value is None],
        "warnings": _warnings(v.golf_rounds, v.inclusions),
        "added_by": added_by, "added_at": option.created_at,
        "withdrawn_reason": option.withdrawn_reason, "late_justification": option.late_justification,
    }


def _brief(decision: Decision, locked: bool) -> dict:
    """`locked`: the trip is over or cancelled, so no screen may say voting is still open."""
    return {
        "id": decision.id, "trip_id": decision.trip_id, "title": decision.title, "category": decision.category,
        "method": decision.method, "status": decision.status, "is_open": is_open(decision) and not locked,
        "deadline": decision.deadline, "time_zone": decision.time_zone,
    }


def list_decisions(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    trip, _ = require_trip_permission(db, user_id, trip_id, P.DECISION_VIEW)
    decisions = db.scalars(select(Decision).where(Decision.trip_id == trip_id).order_by(Decision.created_at.desc()))
    result = []
    for decision in decisions:
        votes = _current_votes(db, decision.id)
        mine = next((v for v in votes if v.voter_id == user_id), None)
        part = _participation(db, decision, votes)
        result.append({
            **_brief(decision, trip.status in LOCKED_TRIP), "responded": part["responded"], "eligible": part["eligible"],
            "my_status": "not_responded" if mine is None
            else "needs_review" if mine.options_version < decision.review_version else "responded",
        })
    return result


def get_decision(db: Session, decision_id: UUID, user_id: UUID) -> dict:
    decision, trip, me = _load(db, decision_id, user_id, P.DECISION_VIEW)
    people = active_people(db, trip.id)
    names = {u.id: display_name(u) for _, u in people}
    golfers = trip.capacity or sum(1 for p, _ in people if p.rsvp_status == "confirmed" and p.role != "spectator")
    pairs = _options(db, decision.id)
    votes = _current_votes(db, decision.id)
    revealed, private = is_revealed(decision), can(me, P.DECISION_VIEW_PRIVATE_NOTES)
    constraints = _constraints(db, votes)
    mine = next((v for v in votes if v.voter_id == user_id), None)
    record = db.scalar(select(DecisionRecord).where(DecisionRecord.decision_id == decision.id)
                       .order_by(DecisionRecord.number.desc()).limit(1))
    # Audit ids follow the order things happened, so no clock comparison is needed.
    scope = AuditEvent.scope == f"trip:{trip.id}"
    opened = db.scalar(select(func.min(AuditEvent.id)).where(
        scope, AuditEvent.action == "decision.opened", AuditEvent.object_id == str(decision.id)))
    late = set() if opened is None else set(db.scalars(select(AuditEvent.object_id).where(
        scope, AuditEvent.action == "decision.option_added", AuditEvent.id > opened,
        AuditEvent.object_id.in_([str(o.id) for o, _ in pairs]))))
    presented = [present_option(o, v, golfers, names.get(o.added_by, "Former member")) for o, v in pairs]
    for item in presented:
        item["added_late"] = str(item["id"]) in late
    body = {
        **_brief(decision, trip.status in LOCKED_TRIP), "description": decision.description, "reveal": decision.reveal,
        "score_max": decision.score_max, "method_explained": METHODS[decision.method],
        "options_version": decision.options_version, "revealed": revealed,
        "options": presented,
        "participation": _participation(db, decision, votes),
        "results": _results(decision, [o for o, _ in pairs], votes) if revealed else None,
        "reasons": _reason_counts(votes) if revealed else None,
        # Group notes stay hidden until reveal because they usually disclose the choice.
        "group_notes": [{"name": names.get(v.voter_id, "Former member"), "note": v.note}
                        for v in votes if v.note and v.note_visibility == "group"] if revealed else [],
        "blockers": dict(Counter(c.kind for c, _ in constraints if c.resolved_at is None)),
        "my_response": None if mine is None else {
            "revision": mine.revision, "ballot": mine.ballot, "reasons": mine.reasons,
            "conditions": mine.conditions, "note": mine.note, "note_visibility": mine.note_visibility,
            "constraints": [{"kind": c.kind, "detail": c.detail, "resolution": c.resolution}
                            for c, voter in constraints if voter == user_id],
            "needs_review": mine.options_version < decision.review_version, "submitted_at": mine.created_at,
        },
        "record": present_record(record, private) if record and decision.status == "finalized" else None,
        "suggestions": _suggestions(db, decision, me, user_id, names),
        "can": {
            "vote": can(me, P.DECISION_VOTE) and is_open(decision) and trip.status not in LOCKED_TRIP and me.rsvp_status != "declined",
            # Once voting has begun only planners can add, because someone has to say what happens to the votes.
            "add_option": can(me, P.DECISION_ADD_OPTION)
            or (decision.status == "draft" and decision.allow_golfer_options and can(me, P.DECISION_VOTE)),
            "suggest": decision.allow_golfer_options and is_open(decision) and trip.status not in LOCKED_TRIP and can(me, P.DECISION_VOTE)
            and not can(me, P.DECISION_ADD_OPTION) and me.rsvp_status != "declined",
            "manage": can(me, P.DECISION_CREATE), "finalize": can(me, P.DECISION_FINALIZE),
        },
    }
    if private:
        body["organizer"] = {
            "private_notes": [{"name": names.get(v.voter_id, "Former member"), "note": v.note}
                              for v in votes if v.note and v.note_visibility == "organizer"],
            "constraints": [{
                "id": c.id, "name": names.get(voter, "Former member"), "kind": c.kind, "detail": c.detail,
                "resolution": c.resolution, "resolved": c.resolved_at is not None} for c, voter in constraints],
            "conditions": [{"name": names.get(v.voter_id, "Former member"), **c} for v in votes for c in v.conditions],
        }
    return body


def reasons(db: Session, decision_id: UUID, user_id: UUID, option_id: UUID | None, cohort: str | None) -> dict:
    decision, trip, me = _load(db, decision_id, user_id, P.DECISION_VIEW)
    if not is_revealed(decision):
        raise conflict("Reasons are shown when results are revealed")
    votes = _current_votes(db, decision.id)
    if cohort == "blocked":
        blocked = {voter for _, voter in _constraints(db, votes)}
        votes = [v for v in votes if v.voter_id in blocked]
    elif cohort:
        roles = {u.id: p.role for p, u in active_people(db, trip.id)}
        votes = [v for v in votes if roles.get(v.voter_id) == cohort]
    if cohort and len(votes) < SMALL_COHORT and not can(me, P.DECISION_VIEW_PRIVATE_NOTES):
        return {"suppressed": True, "reasons": []}  # too few people to stay anonymous
    return {"suppressed": False, "reasons": _reason_counts(votes, option_id)}


def my_history(db: Session, decision_id: UUID, user_id: UUID) -> list[dict]:
    _load(db, decision_id, user_id, P.DECISION_VIEW)
    rows = db.scalars(select(VoteResponse).where(
        VoteResponse.decision_id == decision_id, VoteResponse.voter_id == user_id).order_by(VoteResponse.revision))
    return [{"revision": r.revision, "ballot": r.ballot, "option_versions": r.option_versions,
             "is_current": r.is_current, "submitted_at": r.created_at} for r in rows]


# ---------------------------------------------------------------- options

def create_decision(db: Session, trip_id: UUID, data: DecisionCreate, user_id: UUID) -> UUID:
    trip, _ = require_trip_permission(db, user_id, trip_id, P.DECISION_CREATE)
    if trip.status in LOCKED_TRIP:
        raise conflict("This trip no longer accepts changes")
    if data.deadline <= utc_now():
        raise invalid("The deadline must be in the future")
    decision = Decision(trip_id=trip_id, created_by=user_id, **data.model_dump())
    db.add(decision)
    db.flush()
    audit.record(db, user_id, "decision.created", "decision", decision.id, trip_id=trip_id,
                 data={"title": data.title, "method": data.method})
    db.commit()
    return decision.id


def _add_version(db: Session, option: DecisionOption, data: OptionBase, currency: str, user_id: UUID) -> None:
    fields = data.model_dump(exclude={"decision_id", "late_action", "new_deadline", "justification"}, mode="python")
    fields["source_url"] = str(data.source_url) if data.source_url else None
    fields["attachments"] = [{"label": a.label, "url": str(a.url)} for a in data.attachments]
    # An edit does not mean the price was looked up again: keep the earlier date unless a new one is given.
    before = db.scalar(select(DecisionOptionVersion.source_checked_at).where(
        DecisionOptionVersion.option_id == option.id, DecisionOptionVersion.version == option.version - 1))
    fields["source_checked_at"] = data.source_checked_at or before or utc_now()
    db.add(DecisionOptionVersion(option_id=option.id, version=option.version, currency=currency,
                                 created_by=user_id, **fields))


def _apply_change(db: Session, decision: Decision, option: DecisionOption, change: LateAction, user_id: UUID,
                  what: str, is_manager: bool) -> None:
    """Raise the options version and, when voting has begun, apply the BR-05 choice."""
    if decision.status != "draft" and not is_open(decision) and change.late_action in ("reopen", "extend"):
        # Changing an option must not be a side door around who may reopen a closed vote (DEC-014).
        require_trip_permission(db, user_id, decision.trip_id, P.DECISION_REOPEN)
    decision.options_version += 1
    if decision.status == "draft":
        return
    if decision.status == "finalized":
        raise conflict("Reopen this decision before changing its options")
    if change.late_action is None or not is_manager:
        raise conflict("Voting has started. An organizer must reopen, extend, or justify no revote.")
    if change.late_action == "justify":
        if not change.justification:
            raise invalid("Explain why no revote is needed")
        option.late_justification = change.justification
    else:
        if change.new_deadline is None or change.new_deadline <= utc_now():
            raise invalid("Choose a new deadline in the future")
        if change.late_action == "extend" and change.new_deadline <= decision.deadline:
            raise invalid("An extension must be later than the current deadline")
        decision.deadline = change.new_deadline
        decision.status = "open"
        decision.review_version = decision.options_version
        option.min_vote_version = option.version
    voters = [u.id for _, u in eligible_voters(db, decision.trip_id) if u.id != user_id]
    extra = ("No revote is planned; you can still revise your vote while voting is open."
             if change.late_action == "justify" else "Your earlier vote does not count for it until you review.")
    notify(db, voters, "decision_option_changed", f"{what}: {decision.title}", extra, trip_id=decision.trip_id,
           link=f"/trips/{decision.trip_id}/decide/{decision.id}")
    audit.record(db, user_id, f"decision.late_option_{change.late_action}", "decision", decision.id,
                 trip_id=decision.trip_id, reason=change.justification,
                 data={"option_id": option.id, "options_version": decision.options_version})


def add_option(db: Session, trip_id: UUID, data: OptionCreate, user_id: UUID) -> UUID:
    option_id = _place_option(db, trip_id, data, user_id)
    db.commit()
    return option_id


def _place_option(db: Session, trip_id: UUID, data: OptionCreate, user_id: UUID, added_by: UUID | None = None) -> UUID:
    """Puts an option on the ballot inside the caller's transaction."""
    decision, trip, me = _load(db, data.decision_id, user_id, P.DECISION_VIEW, lock=True)
    if decision.trip_id != trip_id:
        raise denied()
    manager = can(me, P.DECISION_ADD_OPTION)
    if not manager and not (decision.allow_golfer_options and can(me, P.DECISION_VOTE)):
        raise denied()
    listed = _options(db, decision.id)
    offered = (data.title.casefold(), data.source_name.casefold(), data.price_amount, data.kind)
    if any(not o.withdrawn_reason and (v.title.casefold(), v.source_name.casefold(), v.price_amount, v.kind) == offered
           for o, v in listed):
        raise conflict("This option is already listed")
    position = len(listed) + 1
    option = DecisionOption(decision_id=decision.id, position=position, added_by=added_by or user_id, version=1,
                            min_vote_version=1)
    db.add(option)
    db.flush()
    _add_version(db, option, data, trip.currency, user_id)
    _apply_change(db, decision, option, data, user_id, f"New option “{data.title}”", manager)
    audit.record(db, user_id, "decision.option_added", "decision_option", option.id, trip_id=trip.id,
                 data={"title": data.title, "decision_id": decision.id})
    return option.id


def suggest_option(db: Session, decision_id: UUID, data: OptionBase, user_id: UUID) -> UUID:
    """While voting is open a golfer proposes; a planner decides what it means for votes already cast."""
    decision, trip, me = _load(db, decision_id, user_id, P.DECISION_VOTE, lock=True)
    if not is_open(decision):
        raise conflict("Suggestions are taken only while voting is open")
    if not decision.allow_golfer_options or me.rsvp_status == "declined":
        raise denied()
    title = data.title.casefold()
    listed = [v.title.casefold() for o, v in _options(db, decision.id) if not o.withdrawn_reason]
    waiting = [s.title.casefold() for s in db.scalars(select(OptionSuggestion).where(
        OptionSuggestion.decision_id == decision.id, OptionSuggestion.status == "pending"))]
    if title in listed + waiting:
        raise conflict("This is already an option or has already been suggested")
    row = OptionSuggestion(decision_id=decision.id, suggested_by=user_id, title=data.title,
                           details=data.model_dump(mode="json", exclude={"late_action", "new_deadline", "justification"}))
    db.add(row)
    db.flush()
    notify(db, set(with_permission(db, trip.id, P.DECISION_ADD_OPTION)) - {user_id}, "decision_suggestion",
           f"An option was suggested: {decision.title}", data.title, trip_id=trip.id, link=f"/trips/{trip.id}/decide/{decision.id}")
    audit.record(db, user_id, "decision.option_suggested", "option_suggestion", row.id, trip_id=trip.id)
    db.commit()
    return row.id


def _pending_suggestion(db: Session, suggestion_id: UUID, user_id: UUID) -> OptionSuggestion:
    row = db.get(OptionSuggestion, suggestion_id)
    if row is None:
        raise denied()
    _load(db, row.decision_id, user_id, P.DECISION_ADD_OPTION, lock=True)
    db.refresh(row)
    if row.status != "pending":
        raise conflict(f"This suggestion was already {row.status}")
    return row


def _close_suggestion(db: Session, row: OptionSuggestion, user_id: UUID, status: str, note: str) -> None:
    decision = db.get(Decision, row.decision_id)
    row.status, row.decided_by, row.decided_at = status, user_id, utc_now()
    notify(db, [row.suggested_by] if row.suggested_by != user_id else [], "decision_suggestion",
           f"Your suggestion was {status}: {row.title}", note, trip_id=decision.trip_id,
           link=f"/trips/{decision.trip_id}/decide/{decision.id}")
    audit.record(db, user_id, f"decision.suggestion_{status}", "option_suggestion", row.id, trip_id=decision.trip_id,
                 reason=row.reason)


def approve_suggestion(db: Session, suggestion_id: UUID, data: LateAction, user_id: UUID) -> UUID:
    """Becomes an ordinary option through the same path, so versions, duplicates and the late-option choice apply.
    The option, the suggestion's new state, the notices and the audit entries are one transaction: all or none."""
    try:
        row = _pending_suggestion(db, suggestion_id, user_id)
        decision = db.get(Decision, row.decision_id)
        option = OptionCreate.model_validate(row.details | data.model_dump(mode="json") | {"decision_id": str(decision.id)})
        row.option_id = _place_option(db, decision.trip_id, option, user_id, added_by=row.suggested_by)
        _close_suggestion(db, row, user_id, "approved", "It is now on the ballot.")
        db.commit()
        return row.option_id
    except Exception:
        db.rollback()
        raise


def decline_suggestion(db: Session, suggestion_id: UUID, reason: str, user_id: UUID) -> None:
    row = _pending_suggestion(db, suggestion_id, user_id)
    row.reason = reason
    _close_suggestion(db, row, user_id, "declined", reason)
    db.commit()


def _suggestions(db: Session, decision: Decision, me, user_id: UUID, names: dict) -> list[dict]:
    mine_only = not can(me, P.DECISION_ADD_OPTION)
    rows = db.scalars(select(OptionSuggestion).where(OptionSuggestion.decision_id == decision.id)
                      .order_by(OptionSuggestion.created_at))
    return [{"id": s.id, "title": s.title, "status": s.status, "reason": s.reason, "by": names.get(s.suggested_by, "Former member"),
             "source_name": s.details.get("source_name"), "price_amount": s.details.get("price_amount"),
             "price_basis": s.details.get("price_basis")} for s in rows if not mine_only or s.suggested_by == user_id]


def _option_for_change(db: Session, decision: Decision, option_id: UUID) -> DecisionOption:
    option = db.get(DecisionOption, option_id, populate_existing=True)
    if option is None or option.decision_id != decision.id:
        raise denied()
    if option.withdrawn_reason:
        raise conflict("This option was withdrawn")
    return option


def revise_option(db: Session, decision_id: UUID, option_id: UUID, data: OptionBase, user_id: UUID) -> None:
    decision, trip, _ = _load(db, decision_id, user_id, P.DECISION_ADD_OPTION, lock=True)
    option = _option_for_change(db, decision, option_id)
    option.version += 1
    _add_version(db, option, data, trip.currency, user_id)
    _apply_change(db, decision, option, data, user_id, f"Option changed “{data.title}”", True)
    audit.record(db, user_id, "decision.option_revised", "decision_option", option.id, trip_id=trip.id,
                 data={"version": option.version})
    db.commit()


def withdraw_option(db: Session, decision_id: UUID, option_id: UUID, reason: str, user_id: UUID) -> None:
    decision, trip, _ = _load(db, decision_id, user_id, P.DECISION_ADD_OPTION, lock=True)
    if decision.status == "finalized":
        raise conflict("Reopen this decision before changing its options")
    option = _option_for_change(db, decision, option_id)
    option.withdrawn_reason = reason
    decision.options_version += 1
    notify(db, [v.voter_id for v in _current_votes(db, decision.id)], "decision_option_withdrawn",
           f"Option withdrawn: {decision.title}", reason, trip_id=trip.id,
           link=f"/trips/{trip.id}/decide/{decision.id}")
    audit.record(db, user_id, "decision.option_withdrawn", "decision_option", option.id, trip_id=trip.id, reason=reason)
    db.commit()


# ---------------------------------------------------------------- voting

def _clean_ballot(decision: Decision, live: set[str], ballot: dict) -> dict:
    ballot = {str(k): v for k, v in ballot.items()}
    if not ballot.keys() <= live:
        raise invalid("The ballot names an option that is not available")
    values, method = list(ballot.values()), decision.method
    whole = all(type(v) is int for v in values)
    if method in ("approval", "single"):
        ok = all(type(v) is bool for v in values) and (method == "approval" or values.count(True) == 1)
        ballot = {o: ballot.get(o, False) for o in live}
    elif method == "ranked":
        ok = whole and sorted(values) == list(range(1, len(values) + 1))
    elif method == "score":
        ok = whole and all(1 <= v <= decision.score_max for v in values) and ballot.keys() == live
    else:
        ok = all(isinstance(v, str) for v in values) and ballot.keys() == live
    if not ok:
        raise invalid({
            "approval": "Mark each option as approved or not", "single": "Choose exactly one option",
            "ranked": "Use each rank once, starting from 1",
            "score": f"Rate every option from 1 to {decision.score_max}",
            "availability": "Answer yes, maybe or no for every option"}[method])
    return ballot


def submit_vote(db: Session, decision_id: UUID, data: VoteIn, user_id: UUID) -> dict:
    # The row lock serializes voting with closing and with option changes.
    decision, trip, me = _load(db, decision_id, user_id, P.DECISION_VOTE, lock=True)
    if me.rsvp_status == "declined":
        raise conflict("Golfers who declined the trip cannot vote")
    if not is_open(decision):
        raise conflict("Voting is closed")
    if data.options_version != decision.options_version:
        raise conflict("The options changed while you were voting. Review them and submit again.")
    options = [o for o, _ in _options(db, decision.id) if not o.withdrawn_reason]
    live = {str(o.id) for o in options}
    referenced = {str(r.option_id) for r in data.reasons if r.option_id} | {str(c.option_id) for c in data.conditions}
    if not referenced <= live:
        raise invalid("A reason or condition names an option that is not available")
    previous = db.scalar(select(VoteResponse).where(
        VoteResponse.decision_id == decision.id, VoteResponse.voter_id == user_id, VoteResponse.is_current.is_(True)))
    settled = {}
    if previous:
        settled = {(c.kind, c.detail): c for c, _ in _constraints(db, [previous]) if c.resolved_at}
        previous.is_current = False
        db.flush()
    vote = VoteResponse(
        decision_id=decision.id, voter_id=user_id, revision=previous.revision + 1 if previous else 1,
        is_current=True, method=decision.method, options_version=decision.options_version,
        option_versions={str(o.id): o.version for o in options},
        ballot=_clean_ballot(decision, live, data.ballot),
        reasons=[r.model_dump(mode="json") for r in data.reasons],
        conditions=[c.model_dump(mode="json") for c in data.conditions],
        note=data.note or None, note_visibility=data.note_visibility)
    db.add(vote)
    db.flush()
    for item in data.constraints:
        old = settled.get((item.kind, item.detail))
        db.add(VoteConstraint(
            response_id=vote.id, kind=item.kind, detail=item.detail, resolution=old.resolution if old else None,
            resolved_by=old.resolved_by if old else None, resolved_at=old.resolved_at if old else None))
    # Ballot and note stay out of the audit log: it proves who voted and when, not how.
    # A fingerprint proves later that the stored vote is the one that was cast, without logging how they voted.
    fingerprint = hashlib.sha256(json.dumps(
        [vote.ballot, vote.reasons, vote.conditions, vote.note, vote.note_visibility,
         sorted([c.kind, c.detail] for c in data.constraints)], sort_keys=True, default=str).encode()).hexdigest()
    audit.record(db, user_id, "decision.voted", "vote_response", vote.id, trip_id=trip.id,
                 data={"revision": vote.revision, "options_version": vote.options_version, "fingerprint": fingerprint})
    db.commit()
    return {"revision": vote.revision}


def remind(db: Session, decision_id: UUID, user_id: UUID) -> int:
    decision, trip, _ = _load(db, decision_id, user_id, P.DECISION_CREATE, lock=True)
    if not is_open(decision):
        raise conflict("Voting is closed")
    people = _participation(db, decision, _current_votes(db, decision.id))["people"]
    waiting = [p["user_id"] for p in people if p["status"] in ("not_responded", "needs_review")]
    sent = notify(db, waiting, "decision_reminder", f"Your vote is needed: {decision.title}",
                  f"Voting closes {decision.deadline:%d %b %Y %H:%M} UTC.", trip_id=trip.id,
                  link=f"/trips/{trip.id}/decide/{decision.id}",
                  dedupe=f"decision-remind:{decision.id}:{utc_now():%Y%m%d}")
    audit.record(db, user_id, "decision.reminded", "decision", decision.id, trip_id=trip.id, data={"sent": sent})
    db.commit()
    return sent


def tell_new_voters(db: Session, trip_id: UUID, participants) -> None:
    """Someone who joins after voting opened still has to hear about it."""
    voters = [p.user_id for p in participants if can(p, P.DECISION_VOTE)]
    if not voters:
        return
    for decision in db.scalars(select(Decision).where(
            Decision.trip_id == trip_id, Decision.status == "open", Decision.deadline > utc_now())):
        notify(db, voters, "decision_open", f"Vote now: {decision.title}", METHODS[decision.method],
               trip_id=trip_id, link=f"/trips/{trip_id}/decide/{decision.id}")


# ---------------------------------------------------------------- lifecycle

def open_voting(db: Session, decision_id: UUID, user_id: UUID) -> None:
    decision, trip, _ = _load(db, decision_id, user_id, P.DECISION_CREATE, lock=True)
    if decision.status != "draft":
        raise conflict("Voting has already started")
    if len([o for o, _ in _options(db, decision.id) if not o.withdrawn_reason]) < 2:
        raise conflict("Add at least two options before opening the vote")
    if decision.deadline <= utc_now():
        raise conflict("The deadline has passed")
    decision.status, decision.review_version = "open", decision.options_version
    notify(db, [u.id for _, u in eligible_voters(db, trip.id) if u.id != user_id], "decision_open",
           f"Vote now: {decision.title}", METHODS[decision.method], trip_id=trip.id,
           link=f"/trips/{trip.id}/decide/{decision.id}")
    audit.record(db, user_id, "decision.opened", "decision", decision.id, trip_id=trip.id)
    db.commit()


def extend(db: Session, decision_id: UUID, data: DeadlineIn, user_id: UUID) -> None:
    decision, trip, _ = _load(db, decision_id, user_id, P.DECISION_CREATE, lock=True)
    if not is_open(decision):
        raise conflict("Voting is closed. Reopen it instead.")
    if data.deadline <= decision.deadline:
        raise invalid("An extension must be later than the current deadline")
    _set_deadline(db, decision, data, user_id, "extended")


def reopen(db: Session, decision_id: UUID, data: DeadlineIn, user_id: UUID) -> None:
    decision, trip, _ = _load(db, decision_id, user_id, P.DECISION_REOPEN, lock=True)
    if decision.status == "draft" or is_open(decision):
        raise conflict("Only a closed or finalized decision can be reopened")
    if data.deadline <= utc_now():
        raise invalid("The deadline must be in the future")
    decision.status = "open"
    _set_deadline(db, decision, data, user_id, "reopened")


def _set_deadline(db: Session, decision: Decision, data: DeadlineIn, user_id: UUID, verb: str) -> None:
    decision.deadline = data.deadline
    notify(db, [u.id for _, u in eligible_voters(db, decision.trip_id) if u.id != user_id], f"decision_{verb}",
           f"Voting {verb}: {decision.title}", data.reason, trip_id=decision.trip_id,
           link=f"/trips/{decision.trip_id}/decide/{decision.id}")
    audit.record(db, user_id, f"decision.{verb}", "decision", decision.id, trip_id=decision.trip_id,
                 reason=data.reason, data={"deadline": data.deadline})
    db.commit()


def close(db: Session, decision_id: UUID, user_id: UUID) -> None:
    decision, trip, _ = _load(db, decision_id, user_id, P.DECISION_FINALIZE, lock=True)
    if decision.status != "open":
        raise conflict("Voting is not open")
    decision.status = "closed"
    audit.record(db, user_id, "decision.closed", "decision", decision.id, trip_id=trip.id)
    db.commit()


def close_expired(db: Session) -> None:
    """Worker job: move votes past their deadline to closed and tell the organizers."""
    from app.modules.trips.people import with_permission
    for decision in db.scalars(select(Decision).where(Decision.status == "open", Decision.deadline <= utc_now())
                               .with_for_update(skip_locked=True)):
        decision.status = "closed"
        audit.record(db, None, "decision.closed", "decision", decision.id, trip_id=decision.trip_id,
                     reason="Deadline reached")
        notify(db, with_permission(db, decision.trip_id, P.DECISION_FINALIZE), "decision_closed",
               f"Voting closed: {decision.title}", "Review the result and finalize the decision.",
               trip_id=decision.trip_id, link=f"/trips/{decision.trip_id}/decide/{decision.id}")


def resolve_constraint(db: Session, decision_id: UUID, constraint_id: UUID, resolution: str, user_id: UUID) -> None:
    decision, trip, _ = _load(db, decision_id, user_id, P.DECISION_FINALIZE, lock=True)
    found = next(((c, voter) for c, voter in _constraints(db, _current_votes(db, decision.id))
                  if c.id == constraint_id), None)
    if found is None:
        raise denied()
    constraint, voter = found
    constraint.resolution, constraint.resolved_by, constraint.resolved_at = resolution, user_id, utc_now()
    notify(db, [voter], "constraint_resolved", f"Your constraint was addressed: {decision.title}", resolution,
           trip_id=trip.id, link=f"/trips/{trip.id}/decide/{decision.id}")
    audit.record(db, user_id, "decision.constraint_resolved", "vote_constraint", constraint.id, trip_id=trip.id)
    db.commit()


def _trade_offs(options: list[dict], outcome: dict, results: dict) -> list[str]:
    """Plain comparisons from stored attributes. Skips anything unknown or not comparable."""
    notes, others = [], [o for o in options if o["id"] != outcome["id"] and not o["withdrawn_reason"]]
    priced = [o for o in others if o["per_person"]]
    if outcome["per_person"] and priced:
        cheapest = min(priced, key=lambda o: Decimal(o["per_person"]))
        gap = Decimal(outcome["per_person"]) - Decimal(cheapest["per_person"])
        if gap > 0:
            label = "about " if outcome["per_person_is_estimate"] or cheapest["per_person_is_estimate"] else ""
            notes.append(f"Costs {label}{gap} {outcome['currency']} more per person than {cheapest['title']}")
    timed = [o for o in others if o["travel_minutes"] is not None]
    if outcome["travel_minutes"] is not None and timed:
        nearest = min(timed, key=lambda o: o["travel_minutes"])
        extra = outcome["travel_minutes"] - nearest["travel_minutes"]
        if extra > 0:
            notes.append(f"{extra} minutes more travel than {nearest['title']}")
    if outcome["unknowns"]:
        notes.append("Still unknown: " + ", ".join(outcome["unknowns"]))
    if str(outcome["id"]) not in results["leaders"] and results["leaders"]:
        leaders = [o["title"] for o in options if str(o["id"]) in results["leaders"]]
        notes.append("The vote favored " + " and ".join(leaders))
    return notes


def finalize(db: Session, decision_id: UUID, data: FinalizeIn, user_id: UUID) -> dict:
    decision, trip, _ = _load(db, decision_id, user_id, P.DECISION_FINALIZE, lock=True)
    if decision.status not in ("open", "closed"):
        raise conflict("Only an open or closed vote can be finalized")
    pairs = _options(db, decision.id)
    chosen = next(((o, v) for o, v in pairs if o.id == data.outcome_option_id and not o.withdrawn_reason), None)
    if chosen is None:
        raise invalid("Choose an available option")
    votes = _current_votes(db, decision.id)
    part = _participation(db, decision, votes)
    if part["percent"] < PARTICIPATION_TARGET and not data.low_participation_reason:
        raise conflict(f"Only {part['percent']}% responded (target {PARTICIPATION_TARGET}%). "
                       "Remind the group, or record why the decision cannot wait.")
    people = active_people(db, trip.id)
    names = {u.id: display_name(u) for _, u in people}
    golfers = trip.capacity or sum(1 for p, _ in people if p.rsvp_status == "confirmed" and p.role != "spectator")
    options = [present_option(o, v, golfers, names.get(o.added_by, "Former member")) for o, v in pairs]
    outcome = next(o for o in options if o["id"] == chosen[0].id)
    results = _results(decision, [o for o, _ in pairs], votes)
    constraints = _constraints(db, votes)
    open_items = [(c, voter) for c, voter in constraints if c.resolved_at is None]
    number = len(list(db.scalars(select(DecisionRecord.id).where(DecisionRecord.decision_id == decision.id)))) + 1
    summary = {
        "results": results, "strongest_reasons": _reason_counts(votes)[:3], "reasons": _reason_counts(votes),
        "participation": {k: part[k] for k in ("eligible", "responded", "percent")},
        "trade_offs": _trade_offs(options, outcome, results),
        "unresolved_blockers": dict(Counter(c.kind for c, _ in open_items)),
        "resolved_blockers": len(constraints) - len(open_items),
    }
    record = DecisionRecord(
        decision_id=decision.id, number=number, outcome_option_id=chosen[0].id, outcome_title=outcome["title"],
        rationale=data.rationale, overrode_result=bool(results["leaders"]) and str(chosen[0].id) not in results["leaders"],
        low_participation_reason=data.low_participation_reason, summary=audit_json(summary),
        organizer_detail=audit_json({
            "constraints": [{"name": names.get(voter, "Former member"), "kind": c.kind, "detail": c.detail,
                             "resolution": c.resolution} for c, voter in constraints],
            "objections": [{"name": names.get(v.voter_id, "Former member"), **c} for v in votes for c in v.conditions
                           if c["option_id"] == str(chosen[0].id)],
            "private_note_count": sum(1 for v in votes if v.note and v.note_visibility == "organizer")}),
        option_snapshot=audit_json(options), decided_by=user_id)
    db.add(record)
    decision.status = "finalized"
    if data.apply_to_trip and trip.status in ("draft", "planning"):
        before = {"destination": trip.destination, "start_date": trip.start_date, "end_date": trip.end_date}
        trip.destination = outcome["title"] if outcome["kind"] in ("destination", "package") else trip.destination
        if outcome["start_date"] and outcome["end_date"]:
            trip.start_date, trip.end_date = outcome["start_date"], outcome["end_date"]
        audit.record(db, user_id, "trip.updated", "trip", trip.id, trip_id=trip.id, reason=data.rationale,
                     data={"changes": {k: getattr(trip, k) for k, v in before.items() if getattr(trip, k) != v}})
    db.flush()
    notify(db, [u.id for p, u in people if can(p, P.DECISION_VIEW)], "decision_final",
           f"Decided: {decision.title}", f"{outcome['title']}. {data.rationale}", trip_id=trip.id,
           link=f"/trips/{trip.id}/decide/{decision.id}")
    audit.record(db, user_id, "decision.finalized", "decision_record", record.id, trip_id=trip.id,
                 reason=data.rationale, data={"outcome": outcome["title"], "overrode": record.overrode_result})
    db.commit()
    return present_record(record, True)


def audit_json(value):
    from fastapi.encoders import jsonable_encoder
    return jsonable_encoder(value, custom_encoder={datetime: lambda d: d.isoformat()})


def present_record(record: DecisionRecord, private: bool) -> dict:
    return {
        "number": record.number, "outcome_option_id": record.outcome_option_id, "outcome_title": record.outcome_title,
        "rationale": record.rationale, "overrode_result": record.overrode_result,
        "low_participation_reason": record.low_participation_reason, **record.summary,
        "option_snapshot": record.option_snapshot, "decided_at": record.created_at,
        **({"organizer_detail": record.organizer_detail} if private else {}),
    }


def list_records(db: Session, decision_id: UUID, user_id: UUID) -> list[dict]:
    _, _, me = _load(db, decision_id, user_id, P.DECISION_VIEW)
    rows = db.scalars(select(DecisionRecord).where(DecisionRecord.decision_id == decision_id)
                      .order_by(DecisionRecord.number))
    return [present_record(r, can(me, P.DECISION_VIEW_PRIVATE_NOTES)) for r in rows]
