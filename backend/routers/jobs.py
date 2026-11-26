"""
Job-related endpoints that bypass the conversational agent for direct,
structured access:

- POST /jobs/search   — direct hybrid search + rerank, no chat wrapper
- POST /jobs/fit-check — gap analysis between the caller's stored resume
                          and one specific job posting

Both now work off the logged-in user's stored resume rather than a
session-scoped cache, so results stay personalised across devices and
restarts.
"""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from backend.auth import get_current_user, get_current_user_optional
from backend.models import User
from backend.schemas import (
    GapAnalysisRequest,
    GapAnalysisResponse,
    JobSearchRequest,
    JobSearchResponse,
    JobResult,
)
from retrieval.hybrid_search import hybrid_search
from retrieval.reranker import rerank
from agent.tools import analyze_job_fit

router = APIRouter(tags=["jobs"])


def _enrich_query_with_profile(query: str, user: User | None) -> tuple[str, bool]:
    """
    Folds the caller's resume skills and seniority into their search query.

    This is what makes a bare "find me jobs" query return roles that
    actually suit the person asking. The original query stays first so its
    explicit intent (location, role type) still dominates the ranking;
    the profile terms are appended as supporting context.

    Returns the (possibly enriched) query and whether enrichment happened.
    """
    if user is None or user.resume_profile is None:
        return query, False

    profile = user.resume_profile
    skills = (profile.skills or [])[:8]

    if not skills and not profile.seniority_level:
        return query, False

    additions = []
    if profile.seniority_level and profile.seniority_level != "unclear":
        additions.append(profile.seniority_level)
    if skills:
        additions.append(", ".join(skills))

    if not additions:
        return query, False

    return f"{query} ({', '.join(additions)})", True


@router.post("/search", response_model=JobSearchResponse)
def search_jobs_endpoint(
    request: JobSearchRequest,
    user: Annotated[User | None, Depends(get_current_user_optional)],
) -> JobSearchResponse:
    """
    Direct job search endpoint — useful for a plain search box in the UI
    that doesn't need conversational context, unlike /chat which goes
    through the full agent + tool-calling loop.

    Works anonymously, but when called with a token from a user who has
    uploaded a resume, the query is enriched with their skills and
    seniority so the results are tailored to them.
    """
    effective_query, personalized = _enrich_query_with_profile(request.query, user)

    candidates = hybrid_search(effective_query, k=50)
    top_results = rerank(effective_query, candidates, top_n=request.top_n)

    results = [
        JobResult(
            job_id=doc.metadata.get("job_id"),
            title=doc.metadata.get("title"),
            company=doc.metadata.get("company"),
            location=doc.metadata.get("location"),
            url=doc.metadata.get("url"),
            match_score=round(doc.metadata.get("rerank_score", 0), 4),
            snippet=doc.page_content[:300],
        )
        for doc in top_results
    ]

    # We echo the original query back, not the enriched one — the enrichment
    # is an implementation detail the user didn't ask for.
    return JobSearchResponse(
        query=request.query,
        results=results,
        personalized=personalized,
    )


@router.post("/fit-check", response_model=GapAnalysisResponse)
def fit_check(
    request: GapAnalysisRequest,
    user: Annotated[User, Depends(get_current_user)],
) -> GapAnalysisResponse:
    """
    Compares the caller's stored resume against one specific job posting.

    Requires that the user has uploaded a resume at some point — the
    profile is read from the database, so it works on a fresh device with
    no re-upload.
    """
    profile = user.resume_profile

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No resume on file for this account. Upload one via /resume/upload first.",
        )

    raw_result = analyze_job_fit.invoke({
        "candidate_profile": json.dumps(profile.to_profile_dict()),
        "job_title": request.job_title,
        "job_company": request.job_company,
        "job_description": request.job_description,
    })

    try:
        parsed = json.loads(raw_result)
    except json.JSONDecodeError:
        raise HTTPException(status_code=502, detail="Failed to analyze job fit via LLM.")

    if "error" in parsed:
        raise HTTPException(status_code=502, detail=parsed["error"])

    return GapAnalysisResponse(**parsed)
