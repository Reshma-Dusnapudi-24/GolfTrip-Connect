from uuid import UUID
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.database.session import get_db

from app.modules.identity.models import User
from app.modules.identity.dependencies import get_current_user

from app.modules.trips import (
    service,
    participant_service,
    invitation_service,
    rsvp_service,
)

from app.modules.trips.schemas import (
    TripCreate,
    TripUpdate,
    TripResponse,
    TripListResponse,
    TripStatusUpdate,
    TripParticipantCreate,
    TripParticipantsBulkCreate,
    TripParticipantsBulkResponse,
    TripParticipantRoleUpdate,
    TripParticipantResponse,
    TripInvitationCreate,
    TripInvitationResponse,
    TripInvitationCreatedResponse,
    TripInvitationRedeem,
    TripRSVPUpdate,
    TripRSVPHistoryResponse,
)


router = APIRouter(
    prefix="/trips",
    tags=["Trips"],
)

DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]

AuthenticatedUser = Annotated[
    User,
    Depends(get_current_user),
]


# ==========================================
# TRIP MANAGEMENT
# ==========================================


@router.post(
    "",
    response_model=TripResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_trip(
    data: TripCreate,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripResponse:

    return service.create_trip(
        db=db,
        data=data,
        user_id=current_user.id,
    )


@router.get(
    "",
    response_model=TripListResponse,
)
def list_my_trips(
    db: DatabaseSession,
    current_user: AuthenticatedUser,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> TripListResponse:

    return service.list_my_trips(
        db=db,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )


# ==========================================
# INVITATION TOKEN OPERATIONS
# ==========================================


@router.post(
    "/invitations/view",
    response_model=TripInvitationResponse,
)
def view_invitation(
    data: TripInvitationRedeem,
    response: Response,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripInvitationResponse:

    response.headers["Cache-Control"] = "no-store"

    return invitation_service.view_invitation(
        db=db,
        data=data,
        user_id=current_user.id,
    )


@router.post(
    "/invitations/redeem",
    response_model=TripParticipantResponse,
)
def redeem_invitation(
    data: TripInvitationRedeem,
    response: Response,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripParticipantResponse:

    response.headers["Cache-Control"] = "no-store"

    return invitation_service.redeem_invitation(
        db=db,
        data=data,
        user_id=current_user.id,
    )


# ==========================================
# TRIP DETAILS AND UPDATES
# ==========================================


@router.get(
    "/{trip_id}",
    response_model=TripResponse,
)
def get_trip_details(
    trip_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripResponse:

    return service.get_trip_details(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
    )


@router.patch(
    "/{trip_id}",
    response_model=TripResponse,
)
def update_trip(
    trip_id: UUID,
    data: TripUpdate,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripResponse:

    return service.update_trip(
        db=db,
        trip_id=trip_id,
        data=data,
        user_id=current_user.id,
    )


# ==========================================
# TRIP LIFECYCLE
# ==========================================


@router.patch(
    "/{trip_id}/status",
    response_model=TripResponse,
)
def update_trip_status(
    trip_id: UUID,
    data: TripStatusUpdate,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripResponse:

    return service.update_trip_status(
        db=db,
        trip_id=trip_id,
        data=data,
        user_id=current_user.id,
    )


@router.post(
    "/{trip_id}/cancel",
    response_model=TripResponse,
)
def cancel_trip(
    trip_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripResponse:

    return service.cancel_trip(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
    )


# ==========================================
# PARTICIPANT MANAGEMENT
# ==========================================


@router.post(
    "/{trip_id}/participants",
    response_model=TripParticipantResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_participant(
    trip_id: UUID,
    data: TripParticipantCreate,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripParticipantResponse:

    return participant_service.add_participant(
        db=db,
        trip_id=trip_id,
        data=data,
        user_id=current_user.id,
    )


@router.post(
    "/{trip_id}/participants:bulk",
    response_model=TripParticipantsBulkResponse,
)
def add_participants(
    trip_id: UUID,
    data: TripParticipantsBulkCreate,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripParticipantsBulkResponse:

    return participant_service.add_participants(
        db=db,
        trip_id=trip_id,
        data=data,
        user_id=current_user.id,
    )


@router.get(
    "/{trip_id}/participants",
    response_model=list[TripParticipantResponse],
)
def list_trip_participants(
    trip_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
    include_inactive: bool = False,
) -> list[TripParticipantResponse]:

    return participant_service.list_trip_participants(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
        include_inactive=include_inactive,
    )


@router.get(
    "/{trip_id}/participants/{participant_id}",
    response_model=TripParticipantResponse,
)
def get_trip_participant(
    trip_id: UUID,
    participant_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripParticipantResponse:

    return participant_service.get_trip_participant(
        db=db,
        trip_id=trip_id,
        participant_id=participant_id,
        user_id=current_user.id,
    )


@router.patch(
    "/{trip_id}/participants/{participant_id}/role",
    response_model=TripParticipantResponse,
)
def update_participant_role(
    trip_id: UUID,
    participant_id: UUID,
    data: TripParticipantRoleUpdate,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripParticipantResponse:

    return participant_service.update_participant_role(
        db=db,
        trip_id=trip_id,
        participant_id=participant_id,
        data=data,
        user_id=current_user.id,
    )


@router.delete(
    "/{trip_id}/participants/{participant_id}",
    response_model=TripParticipantResponse,
)
def remove_participant(
    trip_id: UUID,
    participant_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripParticipantResponse:

    return participant_service.remove_participant(
        db=db,
        trip_id=trip_id,
        participant_id=participant_id,
        user_id=current_user.id,
    )


@router.post(
    "/{trip_id}/participants/{participant_id}/reactivate",
    response_model=TripParticipantResponse,
)
def reactivate_participant(
    trip_id: UUID,
    participant_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripParticipantResponse:

    return participant_service.reactivate_participant(
        db=db,
        trip_id=trip_id,
        participant_id=participant_id,
        user_id=current_user.id,
    )


# ==========================================
# INVITATION MANAGEMENT
# ==========================================


@router.post(
    "/{trip_id}/invitations",
    response_model=TripInvitationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_invitation(
    trip_id: UUID,
    data: TripInvitationCreate,
    response: Response,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripInvitationCreatedResponse:

    response.headers["Cache-Control"] = "no-store"

    return invitation_service.create_invitation(
        db=db,
        trip_id=trip_id,
        data=data,
        user_id=current_user.id,
    )


@router.get(
    "/{trip_id}/invitations",
    response_model=list[TripInvitationResponse],
)
def list_trip_invitations(
    trip_id: UUID,
    response: Response,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> list[TripInvitationResponse]:

    response.headers["Cache-Control"] = "no-store"

    return invitation_service.list_trip_invitations(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
    )


@router.delete(
    "/{trip_id}/invitations/{invitation_id}",
    response_model=TripInvitationResponse,
)
def revoke_invitation(
    trip_id: UUID,
    invitation_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripInvitationResponse:

    return invitation_service.revoke_invitation(
        db=db,
        trip_id=trip_id,
        invitation_id=invitation_id,
        user_id=current_user.id,
    )


# ==========================================
# RSVP MANAGEMENT
# ==========================================


@router.get(
    "/{trip_id}/rsvp",
    response_model=TripParticipantResponse,
)
def get_own_rsvp(
    trip_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripParticipantResponse:

    return rsvp_service.get_own_rsvp(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
    )


@router.patch(
    "/{trip_id}/rsvp",
    response_model=TripParticipantResponse,
)
def update_own_rsvp(
    trip_id: UUID,
    data: TripRSVPUpdate,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> TripParticipantResponse:

    return rsvp_service.update_own_rsvp(
        db=db,
        trip_id=trip_id,
        data=data,
        user_id=current_user.id,
    )


@router.get(
    "/{trip_id}/rsvp/history",
    response_model=list[TripRSVPHistoryResponse],
)
def get_own_rsvp_history(
    trip_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> list[TripRSVPHistoryResponse]:

    return rsvp_service.get_own_rsvp_history(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
    )


@router.get(
    "/{trip_id}/rsvp/summary",
    response_model=dict,
)
def get_trip_rsvp_summary(
    trip_id: UUID,
    db: DatabaseSession,
    current_user: AuthenticatedUser,
) -> dict:

    return rsvp_service.get_trip_rsvp_summary(
        db=db,
        trip_id=trip_id,
        user_id=current_user.id,
    )
