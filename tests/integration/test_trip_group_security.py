from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from fastapi import HTTPException
from sqlalchemy import select, text

from app.database.models import (
    Group,
    Trip,
    TripParticipant,
    TripInvitation,
)

from app.modules.groups import (
    repository as group_repository,
    service as group_service,
)

from app.modules.trips import (
    invitation_service,
    rsvp_service,
)

from app.modules.trips.schemas import (
    TripInvitationRedeem,
    TripRSVPUpdate,
)

from test_trip_concurrency import committed_trip


@pytest.mark.parametrize(
    "operation",
    [
        "rsvp",
        "invitation",
    ],
)
def test_concurrent_group_deactivation(
    committed_trip,
    monkeypatch,
    operation,
):

    fixture = committed_trip

    lock_requested = Event()

    original_lock = group_repository.lock_active_group

    def observed_lock(db, group_id):

        lock_requested.set()

        return original_lock(db, group_id)

    def worker():

        with fixture.Session() as db:

            db.execute(
                text("SET LOCAL lock_timeout = '10s'")
            )

            db.execute(
                text("SET LOCAL statement_timeout = '20s'")
            )

            try:

                if operation == "rsvp":

                    rsvp_service.update_own_rsvp(
                        db=db,
                        trip_id=fixture.trip_id,
                        data=TripRSVPUpdate(
                            status="confirmed",
                        ),
                        user_id=fixture.player_a_id,
                    )

                else:

                    invitation_service.redeem_invitation(
                        db=db,
                        data=TripInvitationRedeem(
                            token=fixture.invitation_token,
                        ),
                        user_id=fixture.guest_id,
                    )

                return 200

            except HTTPException as exc:

                db.rollback()

                return exc.status_code

    with fixture.Session() as organizer_db:

        trip = organizer_db.get(
            Trip,
            fixture.trip_id,
        )

        group_id = trip.group_id

        group = original_lock(
            organizer_db,
            group_id,
        )

        assert group is not None
        assert group.is_active is True

        monkeypatch.setattr(
            group_repository,
            "lock_active_group",
            observed_lock,
        )

        with ThreadPoolExecutor(
            max_workers=1
        ) as pool:

            future = pool.submit(worker)

            try:

                assert lock_requested.wait(
                    timeout=10
                ), "Worker did not request group lock"

                response = group_service.deactivate_group(
                    db=organizer_db,
                    group_id=group_id,
                    user_id=fixture.organizer_id,
                )

                assert response.is_active is False

            finally:

                organizer_db.rollback()

            result = future.result(timeout=30)

    assert result == 403

    with fixture.Session() as db:

        group = db.get(
            Group,
            group_id,
        )

        assert group.is_active is False

        participant = db.scalar(
            select(TripParticipant).where(
                TripParticipant.trip_id
                == fixture.trip_id,
                TripParticipant.user_id
                == fixture.player_a_id,
            )
        )

        assert participant.rsvp_status == "invited"

        invitation = db.get(
            TripInvitation,
            fixture.invitation_id,
        )

        assert invitation.redeemed_at is None

        guest = db.scalar(
            select(TripParticipant).where(
                TripParticipant.trip_id
                == fixture.trip_id,
                TripParticipant.user_id
                == fixture.guest_id,
            )
        )

        assert guest is None


def test_inactive_group_invitation_access(
    committed_trip,
):

    fixture = committed_trip

    with fixture.Session() as db:

        trip = db.get(
            Trip,
            fixture.trip_id,
        )

        group_service.deactivate_group(
            db=db,
            group_id=trip.group_id,
            user_id=fixture.organizer_id,
        )

    with fixture.Session() as db:

        with pytest.raises(HTTPException) as exc:

            invitation_service.view_invitation(
                db=db,
                data=TripInvitationRedeem(
                    token=fixture.invitation_token,
                ),
                user_id=fixture.guest_id,
            )

        assert exc.value.status_code == 403

        db.rollback()

        invitation = db.get(
            TripInvitation,
            fixture.invitation_id,
        )

        assert invitation.viewed_at is None
        assert invitation.redeemed_at is None
