"""
LangChain tools available to the AgentExecutor. Each tool is a discrete,
callable capability the agent can invoke mid-conversation — job search,
resume parsing, and skill-gap analysis.

These wrap the retrieval pipeline (hybrid_search + reranker) and the
Gemini LLM (via the prompts in prompts.py) into simple functions the
agent can call by name.
"""

import json

from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI

from config import GEMINI_API_KEY, LLM_MODEL
from agent.prompts import RESUME_PARSE_PROMPT, GAP_ANALYSIS_PROMPT
from retrieval.hybrid_search import hybrid_search
from retrieval.reranker import rerank

_llm: ChatGoogleGenerativeAI | None = None


def get_llm() -> ChatGoogleGenerativeAI:
    """Returns a cached Gemini chat model instance, shared across all tools."""
    global _llm

    if _llm is None:
        if not GEMINI_API_KEY:
            raise ValueError(
                "Missing GOOGLE_API_KEY. Add it to your .env file before running this."
            )
        _llm = ChatGoogleGenerativeAI(
            model=LLM_MODEL,
            google_api_key=GEMINI_API_KEY,
            temperature=0,  # deterministic — we want consistent JSON, not creative variation
        )

    return _llm


def _parse_llm_json(raw_output: str) -> dict:
    """
    Safely parses the LLM's JSON output. Strips markdown code fences if the
    model added them despite instructions not to, since this happens often
    enough in practice to guard against.
    """
    cleaned = raw_output.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.replace("json\n", "", 1).replace("json", "", 1)
    return json.loads(cleaned)


@tool
def search_jobs(query: str) -> str:
    """
    Searches live, currently open job postings using hybrid retrieval
    (vector + keyword search) followed by cross-encoder reranking.
    Use this whenever the user asks to find jobs, search for roles, or
    look for postings matching certain skills, titles, or keywords.

    Args:
        query: a natural-language description of the job the user is
               looking for, e.g. "remote senior python backend roles"

    Returns:
        A JSON string containing the top 10 matching job postings, each
        with title, company, location, url, and rerank confidence score.
    """
    candidates = hybrid_search(query, k=50)
    top_results = rerank(query, candidates, top_n=10)

    results = [
        {
            "job_id": doc.metadata.get("job_id"),
            "title": doc.metadata.get("title"),
            "company": doc.metadata.get("company"),
            "location": doc.metadata.get("location"),
            "url": doc.metadata.get("url"),
            "match_score": round(doc.metadata.get("rerank_score", 0), 4),
            "snippet": doc.page_content[:300],
        }
        for doc in top_results
    ]

    return json.dumps(results, indent=2)


@tool
def parse_resume_text(resume_text: str) -> str:
    """
    Extracts structured information (skills, years of experience, past job
    titles, seniority level, education) from raw resume text using the LLM.
    Use this once per conversation, right after a resume is uploaded, before
    running any gap analysis.

    Args:
        resume_text: the full raw text extracted from the candidate's resume

    Returns:
        A JSON string with keys: skills, years_experience, job_titles,
        seniority_level, education.
    """
    llm = get_llm()
    prompt = RESUME_PARSE_PROMPT.format_messages(resume_text=resume_text)
    response = llm.invoke(prompt)

    try:
        parsed = _parse_llm_json(response.text)
    except json.JSONDecodeError:
        return json.dumps({"error": "Failed to parse resume.", "raw_output": response.text})

    return json.dumps(parsed, indent=2)


@tool
def analyze_job_fit(candidate_profile: str, job_title: str, job_company: str, job_description: str) -> str:
    """
    Compares a candidate's parsed profile against one specific job posting
    and returns a fit score with matching/missing skills. Use this after
    parse_resume_text and search_jobs, when the user wants to know how well
    they match a particular posting.

    Args:
        candidate_profile: JSON string output from parse_resume_text
        job_title: the job's title
        job_company: the job's company name
        job_description: the job's requirements/description text

    Returns:
        A JSON string with keys: fit_score, matching_skills, missing_skills,
        seniority_match, summary.
    """
    llm = get_llm()
    prompt = GAP_ANALYSIS_PROMPT.format_messages(
        candidate_profile=candidate_profile,
        job_title=job_title,
        job_company=job_company,
        job_description=job_description,
    )
    response = llm.invoke(prompt)

    try:
        parsed = _parse_llm_json(response.content)
    except json.JSONDecodeError:
        return json.dumps({"error": "Failed to analyze fit.", "raw_output": response.content})

    return json.dumps(parsed, indent=2)


# List of all tools, imported by agent_executor.py when building the AgentExecutor
ALL_TOOLS = [search_jobs, parse_resume_text, analyze_job_fit]


if __name__ == "__main__":
    print("[tools] Testing search_jobs...")
    print(search_jobs.invoke("remote senior python backend developer"))