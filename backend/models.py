"""
ORM models for users and their stored resumes.

The key design decision here is the relationship between `User` and
`ResumeProfile`: it's one-to-one (uselist=False) with `cascade="all,
delete-orphan"`. That gives us "one active resume per user, latest upload
wins" for free — uploading a new resume replaces the old row, and deleting a
user removes their resume too. Supporting multiple saved resume versions
later just means relaxing that constraint.
"""

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


def _utcnow() -> datetime:
    """Timezone-aware current time, used as the default for created_at."""
    return datetime.now(timezone.utc)


class User(Base):
    """
    A registered job seeker.

    `hashed_password` holds a bcrypt hash — never the raw password. The
    email is unique and lower-cased on write so that "A@x.com" and "a@x.com"
    can't both register.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    # One resume per user. `cascade` + `delete-orphan` means replacing or
    # deleting the user cleans up the linked resume automatically.
    resume_profile: Mapped["ResumeProfile | None"] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<User id={self.id} email={self.email!r}>"


class ResumeProfile(Base):
    """
    The parsed contents of a user's resume.

    This is the "memory" that makes the chatbot personal: the agent gets
    these fields injected into its system prompt on every chat turn, so it
    knows the candidate's skills, seniority, and past titles without the user
    having to restate them.

    The structured fields are stored as separate columns rather than one
    opaque JSON blob so they're queryable later (e.g. "find all users with
    Kubernetes and AWS"). `raw_text` keeps the original extracted text for
    re-parsing or deeper analysis without needing the file again.
    """

    __tablename__ = "resume_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,      # enforces one resume per user at the DB level
        index=True,
        nullable=False,
    )

    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    skills: Mapped[list] = mapped_column(JSON, default=list)
    years_experience: Mapped[int | None] = mapped_column(Integer, nullable=True)
    job_titles: Mapped[list] = mapped_column(JSON, default=list)
    seniority_level: Mapped[str] = mapped_column(String(32), default="unclear")
    education: Mapped[list] = mapped_column(JSON, default=list)

    # Full extracted text — useful for future re-parsing, cover-letter
    # generation, or answering questions about specific bullet points.
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    user: Mapped["User"] = relationship(back_populates="resume_profile")

    def to_profile_dict(self) -> dict:
        """
        Returns the profile in the same shape the LLM prompts expect
        (a flat dict of skills / experience / titles / seniority / education).
        """
        return {
            "skills": self.skills or [],
            "years_experience": self.years_experience,
            "job_titles": self.job_titles or [],
            "seniority_level": self.seniority_level or "unclear",
            "education": self.education or [],
        }

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<ResumeProfile user_id={self.user_id} file={self.filename!r}>"
