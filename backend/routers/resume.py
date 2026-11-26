"""
Resume endpoints.

POST /resume/upload — accepts a resume file (PDF or DOCX), extracts its
text, and parses it into structured data (skills, experience, etc.) using
the Gemini-backed parse_resume_text tool.

The important change from the previous version: the parsed profile is stored
against the **logged-in user** in the database, not in a per-session dict.
That's what makes the app "remember" — a user can log in days later, on a
different device, and their profile is still there, ready to personalise the
chatbot.

GET /resume/me — returns the caller's stored profile (or 404 if none), so
the frontend can restore the sidebar state on load.
"""

import json
import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import get_db
from backend.models import ResumeProfile, User
from backend.schemas import ResumeProfileResponse, ResumeUploadResponse
from resume_parser.parser import extract_resume_text
from agent.tools import parse_resume_text

router = APIRouter(tags=["resume"])


def _profile_response(profile: ResumeProfile) -> ResumeProfileResponse:
    """Converts a stored profile row into its API representation."""
    return ResumeProfileResponse(
        filename=profile.filename,
        skills=profile.skills or [],
        years_experience=profile.years_experience,
        job_titles=profile.job_titles or [],
        seniority_level=profile.seniority_level or "unclear",
        education=profile.education or [],
        uploaded_at=profile.created_at.isoformat() if profile.created_at else None,
    )


@router.post("/upload", response_model=ResumeUploadResponse)
async def upload_resume(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    session_id: str = Form(default="", description="Optional session ID, kept for backwards compatibility"),
    file: UploadFile = File(...),
) -> ResumeUploadResponse:
    """
    Accepts a multipart file upload (PDF or DOCX), extracts text, and
    parses it into structured fields.

    The result is stored against the authenticated user, replacing any
    previous resume ("latest upload wins"). After this, the chatbot uses
    these fields to personalise every answer.
    """
    suffix = Path(file.filename).suffix.lower()

    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Upload a .pdf or .docx file.",
        )

    # Save the upload to a temp file — extract_resume_text expects a real
    # file path (PyMuPDF/python-docx both read from disk, not raw bytes).
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        contents = await file.read()
        tmp.write(contents)
        tmp_path = tmp.name

    try:
        resume_text = extract_resume_text(tmp_path)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        Path(tmp_path).unlink(missing_ok=True)  # clean up temp file regardless of outcome

    raw_result = parse_resume_text.invoke(resume_text)

    try:
        parsed = json.loads(raw_result)
    except json.JSONDecodeError:
        raise HTTPException(status_code=502, detail="Failed to parse resume via LLM.")

    if "error" in parsed:
        raise HTTPException(status_code=502, detail=parsed["error"])

    # Upsert: one active resume per user, latest upload replaces the old.
    # The one-to-one relationship on the model means we can look it up by
    # user_id and update in place rather than deleting and re-inserting.
    profile = user.resume_profile
    if profile is None:
        profile = ResumeProfile(user_id=user.id)
        db.add(profile)

    profile.filename = file.filename
    profile.skills = parsed.get("skills", []) or []
    profile.years_experience = parsed.get("years_experience")
    profile.job_titles = parsed.get("job_titles", []) or []
    profile.seniority_level = parsed.get("seniority_level", "unclear")
    profile.education = parsed.get("education", []) or []
    profile.raw_text = resume_text

    db.commit()
    db.refresh(profile)

    return ResumeUploadResponse(
        session_id=session_id,
        filename=profile.filename,
        skills=profile.skills,
        years_experience=profile.years_experience,
        job_titles=profile.job_titles,
        seniority_level=profile.seniority_level,
        education=profile.education,
        uploaded_at=profile.created_at.isoformat() if profile.created_at else None,
    )


@router.get("/me", response_model=ResumeProfileResponse)
def get_my_resume(
    user: Annotated[User, Depends(get_current_user)],
) -> ResumeProfileResponse:
    """
    Returns the caller's stored resume profile.

    404 when no resume has been uploaded yet — the frontend treats that as
    "show the upload button" rather than as an error.
    """
    if user.resume_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No resume on file for this account. Upload one via /resume/upload.",
        )

    return _profile_response(user.resume_profile)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_resume(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """
    Removes the caller's stored resume.

    The chatbot falls back to asking for a resume after this.
    """
    profile = user.resume_profile
    if profile is None:
        return

    db.delete(profile)
    db.commit()
