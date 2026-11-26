"""
Pydantic models defining the request/response shapes for every API endpoint.
FastAPI uses these for automatic validation, and for generating the
interactive API docs at /docs.
"""

from pydantic import BaseModel, EmailStr, Field


# --- /auth ---

class UserCreate(BaseModel):
    """Payload for creating a new account."""
    email: EmailStr = Field(..., description="Valid email address, used as the login name")
    password: str = Field(..., min_length=8, max_length=72, description="Password (8-72 characters)")
    full_name: str | None = Field(default=None, max_length=255, description="Optional display name")


class UserLogin(BaseModel):
    """Payload for exchanging credentials for an access token."""
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    """A user as returned by the API — never includes the password hash."""
    id: int
    email: str
    full_name: str | None = None
    created_at: str | None = None
    has_resume: bool = Field(default=False, description="Whether this user has uploaded a resume")


class TokenResponse(BaseModel):
    """Returned by signup/login — the client stores `access_token` and sends
    it as `Authorization: Bearer <token>` on subsequent requests."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Token lifetime in seconds")
    user: UserResponse


# --- /chat ---

class ChatRequest(BaseModel):
    message: str = Field(..., description="The user's chat message to the agent")
    session_id: str = Field(..., description="Unique ID identifying this conversation session")


class ChatResponse(BaseModel):
    reply: str = Field(..., description="The agent's response text")
    has_resume: bool = Field(default=False, description="Whether the agent had a stored profile to personalize with")


# --- /resume ---

class ResumeUploadResponse(BaseModel):
    session_id: str = Field(default="", description="Session ID this resume is now associated with")
    filename: str
    skills: list[str] = Field(default_factory=list)
    years_experience: int | None = None
    job_titles: list[str] = Field(default_factory=list)
    seniority_level: str
    education: list[str] = Field(default_factory=list)
    uploaded_at: str | None = Field(default=None, description="When this resume was stored")


class ResumeProfileResponse(BaseModel):
    """The user's stored resume — returned by GET /resume/me.

    `skills` etc. are flat lists so the frontend can render them directly.
    """
    filename: str
    skills: list[str] = Field(default_factory=list)
    years_experience: int | None = None
    job_titles: list[str] = Field(default_factory=list)
    seniority_level: str = "unclear"
    education: list[str] = Field(default_factory=list)
    uploaded_at: str | None = None


class GapAnalysisRequest(BaseModel):
    session_id: str | None = Field(default=None, description="Legacy session ID — the stored profile is looked up by user now")
    job_id: str
    job_title: str
    job_company: str
    job_description: str


class GapAnalysisResponse(BaseModel):
    fit_score: int = Field(..., ge=0, le=100)
    matching_skills: list[str]
    missing_skills: list[str]
    seniority_match: str
    summary: str


# --- /jobs ---

class JobSearchRequest(BaseModel):
    query: str = Field(..., description="Natural-language job search query")
    top_n: int = Field(default=10, ge=1, le=50)


class JobResult(BaseModel):
    job_id: str | None
    title: str | None
    company: str | None
    location: str | None
    url: str | None
    match_score: float
    snippet: str


class JobSearchResponse(BaseModel):
    query: str
    results: list[JobResult]
    personalized: bool = Field(default=False, description="Whether the query was enriched with the caller's resume")


# --- Shared / error responses ---

class ErrorResponse(BaseModel):
    detail: str
