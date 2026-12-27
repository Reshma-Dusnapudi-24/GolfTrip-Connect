import hashlib
import secrets

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.modules.audit import service as audit
from app.modules.decisions.service import tell_new_voters
from app.modules.authorization.permissions import Permission

from app.modules.trips.authorization import (
    access_denied,
    require_active_user,
    require_active_trip,
    require_trip_permission,
    require_participant_management,
)

from app.modules.trips.enums import RSVPStatus

from app.modules.trips.repository import TripRepository

from app.modules.trips.participant_service import (
    STANDARD_ROLES,
    require_roster_editable,
    require_assignable_role,
)

from app.modules.trips.service import (
    conflict,
    require_active_parent_group,
)

from app.modules.trips.schemas import (
    TripInvitationCreate,
    TripInvitationResponse,
    TripInvitationCreatedResponse,
    TripInvitationRedeem,
    TripParticipantResponse,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def generate_invitation_token() -> str:
    return secrets.token_urlsafe(32)


def hash_invitation_token(token: str) -> str:
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def invitation_unavailable() -> HTTPException:
    return HTTPException(
        status_code=403,
        detail="Invitation unavailable or invalid",
    )


def validate_invitation(
    invitation,
    now: datetime | None = None,
):

    if invitation is None:
        raise invitation_unavailable()

    now = now or utc_now()

    if invitation.revoked_at is not None:
        raise invitation_unavailable()

    if invitation.redeemed_at is not None:
        raise invitation_unavailable()

    if invitation.expires_at <= now:
        raise invitation_unavailable()

    if invitation.role not in STANDARD_ROLES:
        raise invitation_unavailable()


def validate_invitation_recipient(
    invitation,
    user,
):

    if not user.is_active:
        raise invitation_unavailable()

    has_user = invitation.invited_user_id is not None
    has_email = invitation.invited_email is not None

    if has_user == has_email:
        raise invitation_unavailable()

    if has_user:

        if invitation.invited_user_id != user.id:
            raise invitation_unavailable()

        return

    if not user.is_email_verified:
        raise invitation_unavailable()

    if (
        invitation.invited_email.strip().casefold()
        != user.email.strip().casefold()
    ):
        raise invitation_unavailable()


def create_invitation(
    db: Session,
    trip_id: UUID,
    data: TripInvitationCreate,
    user_id: UUID,
) -> TripInvitationCreatedResponse:

    try:
        trip, actor = require_participant_management(
            db=db,
            user_id=user_id,
            trip_id=trip_id,
        )

        require_active_parent_group(
            db,
            trip.group_id,
        )

        require_roster_editable(trip)

        require_assignable_role(
            actor.role,
            data.role,
        )

        if data.role not in STANDARD_ROLES:
            raise access_denied()

        repository = TripRepository(db)

        if data.invited_user_id is not None:

            require_active_user(
                db,
                data.invited_user_id,
            )

            existing = repository.get_participant(
                trip_id=trip_id,
                user_id=data.invited_user_id,
                include_inactive=True,
                for_update=True,
            )

            if existing is not None:
                raise conflict(
                    "User already has a participant record"
                )

        now = utc_now()

        normalized_email = (
            data.invited_email.strip().casefold()
            if data.invited_email is not None
            else None
        )

        # Revoke older outstanding invitations
        # for the same recipient identifier.
        for existing in repository.list_invitations(trip_id):

            same_user = (
                data.invited_user_id is not None
                and existing.invited_user_id
                == data.invited_user_id
            )

            same_email = (
                normalized_email is not None
                and existing.invited_email is not None
                and existing.invited_email.strip().casefold()
                == normalized_email
            )

            if (
                (same_user or same_email)
                and existing.revoked_at is None
                and existing.redeemed_at is None
            ):
                repository.update_invitation(
                    existing,
                    revoked_at=now,
                )

        token = generate_invitation_token()

        invitation = repository.create_invitation(
            trip_id=trip_id,
            invited_by=user_id,
            invited_user_id=data.invited_user_id,
            invited_email=normalized_email,
            role=data.role,
            token_hash=hash_invitation_token(token),
            expires_at=now + timedelta(
                hours=data.expires_in_hours
            ),
            created_at=now,
        )

        audit.record(
            db, user_id, "invitation.created", "invitation", invitation.id,
            trip_id=trip_id, data={"role": data.role},
        )

        public_data = (
            TripInvitationResponse
            .model_validate(invitation)
            .model_dump()
        )

        response = TripInvitationCreatedResponse(
            **public_data,
            invitation_token=token,
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def list_trip_invitations(
    db: Session,
    trip_id: UUID,
    user_id: UUID,
) -> list[TripInvitationResponse]:

    trip, actor = require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_MANAGE_PARTICIPANTS,
    )

    require_active_parent_group(
        db,
        trip.group_id,
    )

    repository = TripRepository(db)

    return [
        TripInvitationResponse.model_validate(invitation)
        for invitation in repository.list_invitations(trip_id)
    ]


def get_locked_invitation(
    db: Session,
    token: str,
    user_id: UUID,
):

    user = require_active_user(db, user_id)

    repository = TripRepository(db)

    token_hash = hash_invitation_token(token)

    candidate = repository.get_invitation_by_hash(
        token_hash
    )

    validate_invitation(candidate)

    validate_invitation_recipient(
        candidate,
        user,
    )

    # Lock parent group before trip and invitation.
    # Revalidate active state after acquiring locks.
    try:

        trip = require_active_trip(
            db=db,
            trip_id=candidate.trip_id,
            for_update=True,
        )

    except HTTPException as exc:

        if exc.status_code == 403:
            raise invitation_unavailable() from None

        raise

    require_roster_editable(trip)

    invitation = repository.get_invitation_by_hash(
        token_hash=token_hash,
        for_update=True,
    )

    validate_invitation(invitation)

    validate_invitation_recipient(
        invitation,
        user,
    )

    # The original issuer must still have permission.
    issuer = repository.get_participant(
        trip_id=trip.id,
        user_id=invitation.invited_by,
        for_update=True,
    )

    if issuer is None:
        raise invitation_unavailable()

    require_active_user(
        db,
        invitation.invited_by,
    )

    require_assignable_role(
        issuer.role,
        invitation.role,
    )

    # Never allow an invitation to restore a removed
    # participant or overwrite an existing role.
    existing = repository.get_participant(
        trip_id=trip.id,
        user_id=user_id,
        include_inactive=True,
        for_update=True,
    )

    if existing is not None:
        raise invitation_unavailable()

    return repository, trip, invitation


def view_invitation(
    db: Session,
    data: TripInvitationRedeem,
    user_id: UUID,
) -> TripInvitationResponse:

    try:
        repository, trip, invitation = (
            get_locked_invitation(
                db,
                data.token,
                user_id,
            )
        )

        if invitation.viewed_at is None:

            repository.update_invitation(
                invitation,
                viewed_at=utc_now(),
            )

        response = TripInvitationResponse.model_validate(
            invitation
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def redeem_invitation(
    db: Session,
    data: TripInvitationRedeem,
    user_id: UUID,
) -> TripParticipantResponse:

    try:
        repository, trip, invitation = (
            get_locked_invitation(
                db,
                data.token,
                user_id,
            )
        )

        now = utc_now()

        validate_invitation(invitation, now)

        participant = repository.create_participant(
            trip_id=trip.id,
            user_id=user_id,
            role=invitation.role,
            rsvp_status=RSVPStatus.VIEWED.value,
            is_active=True,
        )

        repository.create_rsvp_history(
            participant_id=participant.id,
            previous_status=None,
            new_status=RSVPStatus.INVITED.value,
            changed_by=invitation.invited_by,
            reason="Invitation issued",
        )

        repository.create_rsvp_history(
            participant_id=participant.id,
            previous_status=RSVPStatus.INVITED.value,
            new_status=RSVPStatus.VIEWED.value,
            changed_by=user_id,
            reason="Invitation redeemed",
        )

        repository.update_invitation(
            invitation,
            viewed_at=invitation.viewed_at or now,
            redeemed_at=now,
            redeemed_by=user_id,
        )

        audit.record(
            db, user_id, "invitation.redeemed", "invitation", invitation.id,
            trip_id=trip.id,
        )
        tell_new_voters(db, trip.id, [participant])

        response = TripParticipantResponse.model_validate(
            participant
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def revoke_invitation(
    db: Session,
    trip_id: UUID,
    invitation_id: UUID,
    user_id: UUID,
) -> TripInvitationResponse:

    try:
        trip, actor = require_participant_management(
            db=db,
            user_id=user_id,
            trip_id=trip_id,
        )

        require_active_parent_group(
            db,
            trip.group_id,
        )

        repository = TripRepository(db)

        invitation = repository.get_invitation_by_id(
            trip_id=trip_id,
            invitation_id=invitation_id,
            for_update=True,
        )

        if invitation is None:
            raise invitation_unavailable()

        if invitation.redeemed_at is not None:
            raise conflict(
                "Redeemed invitations cannot be revoked"
            )

        if invitation.revoked_at is None:

            repository.update_invitation(
                invitation,
                revoked_at=utc_now(),
            )
            audit.record(db, user_id, "invitation.revoked", "invitation", invitation.id, trip_id=trip_id)

        response = TripInvitationResponse.model_validate(
            invitation
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise
