from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest

from fastapi import HTTPException
from sqlalchemy import select, delete, func, text
from sqlalchemy.orm import sessionmaker

from app.database.models import (
    User,
    Group,
    GroupMembership,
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
    TripParticipantCreate,
    TripInvitationCreate,
    TripInvitationRedeem,
    TripRSVPUpdate,
)


@pytest.fixture
def committed_trip(integration_engine):

    Session = sessionmaker(
        bind=integration_engine,
        autoflush=False,
        expire_on_commit=False,
    )

    suffix = uuid4().hex

    user_ids = []
    group_id = None

    try:

        with Session() as db:

            database = db.scalar(
                text("SELECT current_database()")
            )

            if database != "golftrip_test":
                raise RuntimeError(
                    "Unsafe concurrency test database"
                )

            users = {}

            for name in [
                "organizer",
                "player_a",
                "player_b",
                "guest",
            ]:

                user = User(
                    email=f"{name}-{suffix}@example.com",
                    password_hash="concurrency-test-only",
                    first_name=name,
                    last_name="ConcurrencyTest",
                    time_zone="UTC",
                    is_active=True,
                    is_email_verified=True,
                )

                db.add(user)
                users[name] = user

            db.flush()

            user_ids = [
                user.id for user in users.values()
            ]

            group = Group(
                name=f"Concurrency Group {suffix}",
                created_by=users["organizer"].id,
                is_active=True,
            )

            db.add(group)
            db.flush()

            group_id = group.id

            for name, role in [
                ("organizer", "organizer"),
                ("player_a", "player"),
                ("player_b", "player"),
            ]:

                db.add(
                    GroupMembership(
                        group_id=group_id,
                        user_id=users[name].id,
                        role=role,
                        is_active=True,
                    )
                )

            db.commit()

            trip = service.create_trip(
                db=db,
                data=TripCreate(
                    group_id=group_id,
                    name=f"Concurrency Trip {suffix}",
                    capacity=2,
                    currency="USD",
                ),
                user_id=users["organizer"].id,
            )

            for name in ["player_a", "player_b"]:

                participant_service.add_participant(
                    db=db,
                    trip_id=trip.id,
                    data=TripParticipantCreate(
                        user_id=users[name].id,
                        role="player",
                    ),
                    user_id=users["organizer"].id,
                )

            invitation = (
                invitation_service.create_invitation(
                    db=db,
                    trip_id=trip.id,
                    data=TripInvitationCreate(
                        invited_user_id=users["guest"].id,
                        role="player",
                        expires_in_hours=72,
                    ),
                    user_id=users["organizer"].id,
                )
            )

            fixture = SimpleNamespace(
                Session=Session,
                trip_id=trip.id,
                organizer_id=users["organizer"].id,
                player_a_id=users["player_a"].id,
                player_b_id=users["player_b"].id,
                guest_id=users["guest"].id,
                invitation_id=invitation.id,
                invitation_token=invitation.invitation_token,
            )

        yield fixture

    finally:

        with Session() as db:

            database = db.scalar(
                text("SELECT current_database()")
            )

            if database != "golftrip_test":
                raise RuntimeError(
                    "Unsafe concurrency cleanup database"
                )

            if group_id is not None:

                trip_ids = select(Trip.id).where(
                    Trip.group_id == group_id
                )

                participant_ids = select(
                    TripParticipant.id
                ).where(
                    TripParticipant.trip_id.in_(trip_ids)
                )

                db.execute(
                    delete(TripRSVPHistory).where(
                        TripRSVPHistory.participant_id.in_(
                            participant_ids
                        )
                    )
                )

                db.execute(
                    delete(TripInvitation).where(
                        TripInvitation.trip_id.in_(trip_ids)
                    )
                )

                db.execute(
                    delete(TripParticipant).where(
                        TripParticipant.trip_id.in_(trip_ids)
                    )
                )

                db.execute(
                    delete(Trip).where(
                        Trip.group_id == group_id
                    )
                )

                db.execute(
                    delete(GroupMembership).where(
                        GroupMembership.group_id == group_id
                    )
                )

                db.execute(
                    delete(Group).where(
                        Group.id == group_id
                    )
                )

            if user_ids:

                db.execute(
                    delete(User).where(
                        User.id.in_(user_ids)
                    )
                )

            db.commit()


def configure_worker(db):

    db.execute(
        text("SET LOCAL lock_timeout = '10s'")
    )

    db.execute(
        text("SET LOCAL statement_timeout = '20s'")
    )


def test_concurrent_capacity_confirmation(
    committed_trip,
):

    fixture = committed_trip

    barrier = Barrier(2)

    def worker(user_id):

        with fixture.Session() as db:

            configure_worker(db)

            barrier.wait(timeout=10)

            result = rsvp_service.update_own_rsvp(
                db=db,
                trip_id=fixture.trip_id,
                data=TripRSVPUpdate(
                    status="confirmed",
                ),
                user_id=user_id,
            )

            return result.rsvp_status

    with ThreadPoolExecutor(max_workers=2) as pool:

        first = pool.submit(
            worker,
            fixture.player_a_id,
        )

        second = pool.submit(
            worker,
            fixture.player_b_id,
        )

        results = [
            first.result(timeout=30),
            second.result(timeout=30),
        ]

    assert sorted(results) == [
        "confirmed",
        "waitlisted",
    ]

    with fixture.Session() as db:

        summary = (
            rsvp_service.get_trip_rsvp_summary(
                db=db,
                trip_id=fixture.trip_id,
                user_id=fixture.organizer_id,
            )
        )

        assert summary["capacity"] == 2
        assert summary["confirmed_capacity_count"] == 2
        assert summary["available_capacity"] == 0
        assert summary["is_full"] is True
        assert summary["rsvp_counts"]["waitlisted"] == 1


def test_concurrent_invitation_redemption(
    committed_trip,
):

    fixture = committed_trip

    barrier = Barrier(2)

    def worker():

        with fixture.Session() as db:

            configure_worker(db)

            barrier.wait(timeout=10)

            try:

                result = (
                    invitation_service.redeem_invitation(
                        db=db,
                        data=TripInvitationRedeem(
                            token=fixture.invitation_token,
                        ),
                        user_id=fixture.guest_id,
                    )
                )

                return ("success", result.id)

            except HTTPException as exc:

                db.rollback()

                return ("rejected", exc.status_code)

    with ThreadPoolExecutor(max_workers=2) as pool:

        first = pool.submit(worker)
        second = pool.submit(worker)

        results = [
            first.result(timeout=30),
            second.result(timeout=30),
        ]

    outcomes = sorted(
        result[0] for result in results
    )

    assert outcomes == [
        "rejected",
        "success",
    ]

    rejected = next(
        result
        for result in results
        if result[0] == "rejected"
    )

    assert rejected[1] == 403

    with fixture.Session() as db:

        count = db.scalar(
            select(func.count())
            .select_from(TripParticipant)
            .where(
                TripParticipant.trip_id
                == fixture.trip_id,
                TripParticipant.user_id
                == fixture.guest_id,
            )
        )

        assert count == 1

        invitation = db.get(
            TripInvitation,
            fixture.invitation_id,
        )

        assert invitation.redeemed_at is not None

        assert (
            invitation.redeemed_by
            == fixture.guest_id
        )

        participant = db.scalar(
            select(TripParticipant).where(
                TripParticipant.trip_id
                == fixture.trip_id,
                TripParticipant.user_id
                == fixture.guest_id,
            )
        )

        history_count = db.scalar(
            select(func.count())
            .select_from(TripRSVPHistory)
            .where(
                TripRSVPHistory.participant_id
                == participant.id
            )
        )

        assert history_count == 2
