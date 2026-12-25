from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status

from .dependencies import SessionDep, UserDep
from .models import Meeting, utcnow
from .repositories import MeetingRepository
from .schemas import MeetingCreate, MeetingResponse, MeetingSummary, MeetingUpdate

router = APIRouter(prefix="/meetings", tags=["Meetings"])


def _owned(repo: MeetingRepository, owner_id: UUID, meeting_id: UUID) -> Meeting:
    meeting = repo.owned(owner_id, meeting_id)
    if meeting is None:
        # Return the same response for absent meetings and meetings owned by another user.
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


@router.post("", response_model=MeetingResponse, status_code=status.HTTP_201_CREATED)
def create_meeting(data: MeetingCreate, session: SessionDep, user: UserDep):
    meeting = MeetingRepository(session).add(user.id, data.title, data.transcript)
    session.commit()
    session.refresh(meeting)
    return meeting


@router.get("", response_model=list[MeetingSummary])
def list_meetings(
    session: SessionDep,
    user: UserDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return MeetingRepository(session).list_owned(user.id, limit=limit, offset=offset)


@router.get("/{meeting_id}", response_model=MeetingResponse)
def get_meeting(meeting_id: UUID, session: SessionDep, user: UserDep):
    return _owned(MeetingRepository(session), user.id, meeting_id)


@router.patch("/{meeting_id}", response_model=MeetingResponse)
def update_meeting(meeting_id: UUID, data: MeetingUpdate, session: SessionDep, user: UserDep):
    meeting = _owned(MeetingRepository(session), user.id, meeting_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(meeting, field, value)
    meeting.updated_at = utcnow()
    session.commit()
    session.refresh(meeting)
    return meeting


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_meeting(meeting_id: UUID, session: SessionDep, user: UserDep):
    repo = MeetingRepository(session)
    repo.delete(_owned(repo, user.id, meeting_id))
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
