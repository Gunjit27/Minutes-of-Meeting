from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from .models import Meeting, User


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, user_id: UUID) -> User | None:
        return self.session.get(User, user_id)

    def by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def add(self, email: str, password_hash: str) -> User:
        user = User(email=email, password_hash=password_hash)
        self.session.add(user)
        return user


class MeetingRepository:
    def __init__(self, session: Session):
        self.session = session

    def add(self, owner_id: UUID, title: str, transcript: str | None) -> Meeting:
        meeting = Meeting(owner_id=owner_id, title=title, transcript=transcript)
        self.session.add(meeting)
        return meeting

    def owned(self, owner_id: UUID, meeting_id: UUID) -> Meeting | None:
        return self.session.scalar(
            select(Meeting).where(Meeting.owner_id == owner_id, Meeting.id == meeting_id)
        )

    def list_owned(self, owner_id: UUID, *, limit: int, offset: int) -> list[Meeting]:
        return list(self.session.scalars(
            select(Meeting)
            .options(load_only(Meeting.id, Meeting.title, Meeting.created_at, Meeting.updated_at))
            .where(Meeting.owner_id == owner_id)
            .order_by(Meeting.created_at.desc(), Meeting.id.desc())
            .limit(limit)
            .offset(offset)
        ))

    def delete(self, meeting: Meeting) -> None:
        self.session.delete(meeting)
