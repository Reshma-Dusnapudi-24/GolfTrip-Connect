from datetime import date
from uuid import uuid4

import pytest

from fastapi import HTTPException
from sqlalchemy import select, func

from app.database.models import (
    Trip,
    TripParticipant,
    TripInvitation,
    TripRSVPHistory,
)

from app.modules.trips import (
    service,
    participant_service,
    invitation_service,
    rsvp_service,
)

from app.modules.trips.schemas import (
    TripCreate,
    TripUpdate,
    TripParticipantCreate,
    TripInvitationCreate,
    TripInvitationRedeem,
    TripRSVPUpdate,
)


@pytest.fixture
def trip(integration_db, test_group, test_users):

    return service.create_trip(
        db=integration_db,
        data=TripCreate(
            group_id=test_group.id,
            name="Integration Golf Weekend",
            description="Automated business workflow test",
            destination="Hyderabad",
            start_date=date(2027, 3, 10),
            end_date=date(2027, 3, 12),
            capacity=2,
            currency="USD",
        ),
        user_id=test_users.organizer.id,
    )


def add_player(db, trip, organizer, player):

    return participant_service.add_participant(
        db=db,
        trip_id=trip.id,
        data=TripParticipantCreate(
            user_id=player.id,
            role="player",
        ),
        user_id=organizer.id,
    )


def create_player_invitation(
    db,
    trip,
    organizer,
    recipient,
):

    return invitation_service.create_invitation(
        db=db,
        trip_id=trip.id,
        data=TripInvitationCreate(
            invited_user_id=recipient.id,
            role="player",
            expires_in_hours=72,
        ),
        user_id=organizer.id,
    )


def respond(db, trip, user, status):

    return rsvp_service.update_own_rsvp(
        db=db,
        trip_id=trip.id,
        data=TripRSVPUpdate(status=status),
        user_id=user.id,
    )


def expect_error(code, function, **kwargs):

    with pytest.raises(HTTPException) as exc:

        function(**kwargs)

    assert exc.value.status_code == code


# INT-001
def test_create_trip(
    integration_db,
    trip,
    test_group,
    test_users,
):

    record = integration_db.get(Trip, trip.id)

    assert record is not None
    assert record.group_id == test_group.id
    assert record.created_by == test_users.organizer.id
    assert record.name == "Integration Golf Weekend"
    assert record.status == "draft"
    assert record.capacity == 2
    assert record.currency == "USD"
    assert record.is_active is True


# INT-002
def test_automatic_organizer_assignment(
    integration_db,
    trip,
    test_users,
):

    participant = integration_db.scalar(
        select(TripParticipant).where(
            TripParticipant.trip_id == trip.id,
            TripParticipant.user_id
            == test_users.organizer.id,
        )
    )

    assert participant is not None
    assert participant.role == "organizer"
    assert participant.rsvp_status == "confirmed"
    assert participant.is_active is True


# INT-003
def test_initial_organizer_rsvp_history(
    integration_db,
    trip,
    test_users,
):

    participant = integration_db.scalar(
        select(TripParticipant).where(
            TripParticipant.trip_id == trip.id,
            TripParticipant.user_id
            == test_users.organizer.id,
        )
    )

    history = integration_db.scalar(
        select(TripRSVPHistory).where(
            TripRSVPHistory.participant_id
            == participant.id
        )
    )

    assert history is not None
    assert history.previous_status is None
    assert history.new_status == "confirmed"
    assert history.changed_by == test_users.organizer.id


# INT-004
def test_get_trip_details(
    integration_db,
    trip,
    test_users,
):

    result = service.get_trip_details(
        db=integration_db,
        trip_id=trip.id,
        user_id=test_users.organizer.id,
    )

    assert result.id == trip.id
    assert result.destination == "Hyderabad"


# INT-005
def test_list_authorized_trips(
    integration_db,
    trip,
    test_users,
):

    result = service.list_my_trips(
        db=integration_db,
        user_id=test_users.organizer.id,
    )

    assert result.total == 1
    assert result.items[0].id == trip.id


# INT-006
def test_update_trip_details(
    integration_db,
    trip,
    test_users,
):

    result = service.update_trip(
        db=integration_db,
        trip_id=trip.id,
        data=TripUpdate(
            name="Updated Golf Weekend",
            destination="Bengaluru",
            capacity=4,
        ),
        user_id=test_users.organizer.id,
    )

    assert result.name == "Updated Golf Weekend"
    assert result.destination == "Bengaluru"
    assert result.capacity == 4


# INT-007
def test_invalid_merged_trip_dates(
    integration_db,
    trip,
    test_users,
):

    expect_error(
        422,
        service.update_trip,
        db=integration_db,
        trip_id=trip.id,
        data=TripUpdate(
            start_date=date(2027, 3, 20),
        ),
        user_id=test_users.organizer.id,
    )

    record = integration_db.get(Trip, trip.id)

    assert record.start_date == date(2027, 3, 10)


# INT-008
def test_add_participant(
    integration_db,
    trip,
    test_users,
):

    participant = add_player(
        integration_db,
        trip,
        test_users.organizer,
        test_users.player_a,
    )

    assert participant.trip_id == trip.id
    assert participant.user_id == test_users.player_a.id
    assert participant.role == "player"
    assert participant.rsvp_status == "invited"


# INT-009
def test_duplicate_participant_rejected(
    integration_db,
    trip,
    test_users,
):

    add_player(
        integration_db,
        trip,
        test_users.organizer,
        test_users.player_a,
    )

    expect_error(
        409,
        participant_service.add_participant,
        db=integration_db,
        trip_id=trip.id,
        data=TripParticipantCreate(
            user_id=test_users.player_a.id,
            role="player",
        ),
        user_id=test_users.organizer.id,
    )


# INT-010
def test_last_organizer_protected(
    integration_db,
    trip,
    test_users,
):

    organizer = integration_db.scalar(
        select(TripParticipant).where(
            TripParticipant.trip_id == trip.id,
            TripParticipant.role == "organizer",
        )
    )

    expect_error(
        409,
        participant_service.remove_participant,
        db=integration_db,
        trip_id=trip.id,
        participant_id=organizer.id,
        user_id=test_users.organizer.id,
    )

    assert organizer.is_active is True


# INT-011
def test_create_invitation(
    integration_db,
    trip,
    test_users,
):

    invitation = create_player_invitation(
        integration_db,
        trip,
        test_users.organizer,
        test_users.guest,
    )

    assert invitation.trip_id == trip.id
    assert invitation.role == "player"
    assert len(invitation.invitation_token) >= 43
    assert invitation.redeemed_at is None
    assert invitation.revoked_at is None


# INT-012
def test_invitation_token_hash_storage(
    integration_db,
    trip,
    test_users,
):

    invitation = create_player_invitation(
        integration_db,
        trip,
        test_users.organizer,
        test_users.guest,
    )

    record = integration_db.get(
        TripInvitation,
        invitation.id,
    )

    assert len(record.token_hash) == 64

    assert record.token_hash != invitation.invitation_token

    assert record.token_hash == (
        invitation_service.hash_invitation_token(
            invitation.invitation_token
        )
    )

    assert "token_hash" not in invitation.model_dump()


# INT-013
def test_wrong_invitation_recipient(
    integration_db,
    trip,
    test_users,
):

    invitation = create_player_invitation(
        integration_db,
        trip,
        test_users.organizer,
        test_users.guest,
    )

    expect_error(
        403,
        invitation_service.redeem_invitation,
        db=integration_db,
        data=TripInvitationRedeem(
            token=invitation.invitation_token,
        ),
        user_id=test_users.outsider.id,
    )

    record = integration_db.get(
        TripInvitation,
        invitation.id,
    )

    assert record.redeemed_at is None


# INT-014
def test_redeem_invitation(
    integration_db,
    trip,
    test_users,
):

    invitation = create_player_invitation(
        integration_db,
        trip,
        test_users.organizer,
        test_users.guest,
    )

    participant = invitation_service.redeem_invitation(
        db=integration_db,
        data=TripInvitationRedeem(
            token=invitation.invitation_token,
        ),
        user_id=test_users.guest.id,
    )

    assert participant.user_id == test_users.guest.id
    assert participant.rsvp_status == "viewed"
    assert participant.role == "player"

    record = integration_db.get(
        TripInvitation,
        invitation.id,
    )

    assert record.redeemed_at is not None
    assert record.redeemed_by == test_users.guest.id


# INT-015
def test_invitation_single_use(
    integration_db,
    trip,
    test_users,
):

    invitation = create_player_invitation(
        integration_db,
        trip,
        test_users.organizer,
        test_users.guest,
    )

    data = TripInvitationRedeem(
        token=invitation.invitation_token,
    )

    invitation_service.redeem_invitation(
        db=integration_db,
        data=data,
        user_id=test_users.guest.id,
    )

    expect_error(
        403,
        invitation_service.redeem_invitation,
        db=integration_db,
        data=data,
        user_id=test_users.guest.id,
    )


# INT-016
def test_confirm_attendance(
    integration_db,
    trip,
    test_users,
):

    add_player(
        integration_db,
        trip,
        test_users.organizer,
        test_users.player_a,
    )

    result = respond(
        integration_db,
        trip,
        test_users.player_a,
        "confirmed",
    )

    assert result.rsvp_status == "confirmed"


@pytest.fixture
def full_trip(
    integration_db,
    trip,
    test_users,
):

    for player in [
        test_users.player_a,
        test_users.player_b,
    ]:

        add_player(
            integration_db,
            trip,
            test_users.organizer,
            player,
        )

    result_a = respond(
        integration_db,
        trip,
        test_users.player_a,
        "confirmed",
    )

    result_b = respond(
        integration_db,
        trip,
        test_users.player_b,
        "confirmed",
    )

    assert result_a.rsvp_status == "confirmed"
    assert result_b.rsvp_status == "waitlisted"

    return trip


# INT-017
def test_automatic_waitlisting(
    integration_db,
    full_trip,
    test_users,
):

    summary = rsvp_service.get_trip_rsvp_summary(
        db=integration_db,
        trip_id=full_trip.id,
        user_id=test_users.organizer.id,
    )

    assert summary["capacity"] == 2
    assert summary["confirmed_capacity_count"] == 2
    assert summary["available_capacity"] == 0
    assert summary["is_full"] is True
    assert summary["rsvp_counts"]["waitlisted"] == 1


# INT-018
def test_decline_releases_capacity(
    integration_db,
    full_trip,
    test_users,
):

    result = respond(
        integration_db,
        full_trip,
        test_users.player_a,
        "declined",
    )

    assert result.rsvp_status == "declined"

    summary = rsvp_service.get_trip_rsvp_summary(
        db=integration_db,
        trip_id=full_trip.id,
        user_id=test_users.organizer.id,
    )

    assert summary["confirmed_capacity_count"] == 1
    assert summary["available_capacity"] == 1
    assert summary["is_full"] is False


# INT-019
def test_waitlisted_participant_can_confirm(
    integration_db,
    full_trip,
    test_users,
):

    respond(
        integration_db,
        full_trip,
        test_users.player_a,
        "declined",
    )

    result = respond(
        integration_db,
        full_trip,
        test_users.player_b,
        "confirmed",
    )

    assert result.rsvp_status == "confirmed"


# INT-020
def test_rsvp_history_persistence(
    integration_db,
    trip,
    test_users,
):

    participant = add_player(
        integration_db,
        trip,
        test_users.organizer,
        test_users.player_a,
    )

    for status in [
        "interested",
        "confirmed",
        "declined",
    ]:

        respond(
            integration_db,
            trip,
            test_users.player_a,
            status,
        )

    history = integration_db.scalars(
        select(TripRSVPHistory).where(
            TripRSVPHistory.participant_id
            == participant.id
        )
    ).all()

    transitions = {
        (item.previous_status, item.new_status)
        for item in history
    }

    assert len(history) == 4

    assert transitions == {
        (None, "invited"),
        ("invited", "interested"),
        ("interested", "confirmed"),
        ("confirmed", "declined"),
    }


# INT-021
def test_unauthorized_trip_access(
    integration_db,
    trip,
    test_users,
):

    expect_error(
        403,
        service.get_trip_details,
        db=integration_db,
        trip_id=trip.id,
        user_id=test_users.outsider.id,
    )

    result = service.list_my_trips(
        db=integration_db,
        user_id=test_users.outsider.id,
    )

    assert result.total == 0


# INT-022
def test_participant_deactivation(
    integration_db,
    trip,
    test_users,
):

    participant = add_player(
        integration_db,
        trip,
        test_users.organizer,
        test_users.player_a,
    )

    result = participant_service.remove_participant(
        db=integration_db,
        trip_id=trip.id,
        participant_id=participant.id,
        user_id=test_users.organizer.id,
    )

    assert result.is_active is False

    expect_error(
        403,
        service.get_trip_details,
        db=integration_db,
        trip_id=trip.id,
        user_id=test_users.player_a.id,
    )


# INT-023
def test_participant_reactivation(
    integration_db,
    trip,
    test_users,
):

    participant = add_player(
        integration_db,
        trip,
        test_users.organizer,
        test_users.player_a,
    )

    participant_service.remove_participant(
        db=integration_db,
        trip_id=trip.id,
        participant_id=participant.id,
        user_id=test_users.organizer.id,
    )

    result = participant_service.reactivate_participant(
        db=integration_db,
        trip_id=trip.id,
        participant_id=participant.id,
        user_id=test_users.organizer.id,
    )

    assert result.id == participant.id
    assert result.is_active is True
    assert result.rsvp_status == "invited"


# INT-024
def test_failed_creation_rolls_back(
    integration_db,
    test_group,
    test_users,
    monkeypatch,
):

    from app.modules.trips.repository import TripRepository

    def forced_failure(self, **kwargs):

        raise RuntimeError(
            "Simulated RSVP history failure"
        )

    monkeypatch.setattr(
        TripRepository,
        "create_rsvp_history",
        forced_failure,
    )

    name = f"Rollback Test {uuid4().hex}"

    with pytest.raises(
        RuntimeError,
        match="Simulated RSVP history failure",
    ):

        service.create_trip(
            db=integration_db,
            data=TripCreate(
                group_id=test_group.id,
                name=name,
            ),
            user_id=test_users.organizer.id,
        )

    count = integration_db.scalar(
        select(func.count())
        .select_from(Trip)
        .where(Trip.name == name)
    )

    assert count == 0

    participant_count = integration_db.scalar(
        select(func.count())
        .select_from(TripParticipant)
    )

    assert participant_count == 0


# INT-025
def test_inactive_parent_group_protection(
    integration_db,
    trip,
    test_group,
    test_users,
):

    test_group.is_active = False

    integration_db.commit()

    expect_error(
        403,
        service.get_trip_details,
        db=integration_db,
        trip_id=trip.id,
        user_id=test_users.organizer.id,
    )

    expect_error(
        403,
        service.update_trip,
        db=integration_db,
        trip_id=trip.id,
        data=TripUpdate(name="Unauthorized Update"),
        user_id=test_users.organizer.id,
    )

    result = service.list_my_trips(
        db=integration_db,
        user_id=test_users.organizer.id,
    )

    assert result.total == 0
