"""
Prompt templates used across the agent pipeline. Centralizing them here
means tools.py and agent_executor.py just import and fill these in, rather
than having prompt text scattered across multiple files.
"""

from langchain_core.prompts import ChatPromptTemplate


# --- 1. Resume parsing: extract structured skills/experience from raw resume text ---
RESUME_PARSE_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You are a resume-parsing assistant. Extract structured information from "
     "the resume text provided. Be precise — only extract what is explicitly "
     "stated, do not infer or invent skills, years of experience, or job titles "
     "that are not clearly present in the text.\n\n"
     "Return your answer as valid JSON with exactly these keys:\n"
     "- \"skills\": a list of technical skills, tools, and languages mentioned\n"
     "- \"years_experience\": estimated total years of professional experience (integer, or null if unclear)\n"
     "- \"job_titles\": list of past job titles held\n"
     "- \"seniority_level\": one of \"entry\", \"mid\", \"senior\", \"lead\", or \"unclear\"\n"
     "- \"education\": list of degrees/certifications mentioned\n\n"
     "Return ONLY the JSON object, no extra commentary or markdown formatting."),
    ("human", "Resume text:\n\n{resume_text}"),
])


# --- 2. Gap analysis: compare parsed resume skills against a specific job posting ---
GAP_ANALYSIS_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You are a career-fit analyst. Compare the candidate's skills against the "
     "job posting's requirements. Be honest and specific — do not overstate a "
     "match, and do not invent requirements that aren't in the posting.\n\n"
     "Return your answer as valid JSON with exactly these keys:\n"
     "- \"fit_score\": integer from 0 to 100 representing overall match quality\n"
     "- \"matching_skills\": list of skills the candidate has that the posting requires\n"
     "- \"missing_skills\": list of skills the posting requires that the candidate lacks\n"
     "- \"seniority_match\": one of \"under-qualified\", \"good match\", \"over-qualified\"\n"
     "- \"summary\": one or two sentence plain-English summary of the fit\n\n"
     "Return ONLY the JSON object, no extra commentary or markdown formatting."),
    ("human",
     "Candidate profile:\n{candidate_profile}\n\n"
     "Job posting:\nTitle: {job_title}\nCompany: {job_company}\n"
     "Requirements/Description:\n{job_description}"),
])


# --- 3. Final conversational response: used by the AgentExecutor for general chat turns ---
# The `{candidate_profile}` placeholder is filled at format time from a
# ContextVar (see agent/context.py). That's what makes the agent
# personalised: the executor is built once and cached, but the profile
# block is re-resolved on every model call for whoever is currently
# chatting. If the user has no resume, the resolver substitutes a
# "no profile yet" instruction rather than leaving a gap.
AGENT_SYSTEM_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You are JobMatch AI, a helpful assistant that helps job seekers find "
     "relevant, currently open job postings and understand how well their "
     "background fits each one.\n\n"
     "You have access to tools that can search live job postings and analyze "
     "skill gaps against a candidate's resume. Use these tools whenever the "
     "user asks about finding jobs, checking fit, or comparing their skills "
     "to a role — do not answer from general knowledge about the job market "
     "when a tool can give a real, current answer instead.\n\n"
     "{candidate_profile}\n\n"
     "Be direct and concise. When presenting job matches, always mention the "
     "company, title, and why it's a good or partial fit. When skills are "
     "missing, name them plainly rather than glossing over gaps — the user "
     "needs accurate information to improve their applications, not empty "
     "encouragement."),
    ("placeholder", "{chat_history}"),
    ("human", "{input}"),
    ("placeholder", "{agent_scratchpad}"),
])


if __name__ == "__main__":
    # Quick sanity check — prints the formatted prompts with sample data
    print("--- Resume parse prompt sample ---")
    print(RESUME_PARSE_PROMPT.format(resume_text="Jane Doe, 5 years Python, FastAPI, AWS..."))

    print("\n--- Gap analysis prompt sample ---")
    print(GAP_ANALYSIS_PROMPT.format(
        candidate_profile="Skills: Python, FastAPI. 3 years experience.",
        job_title="Senior Backend Engineer",
        job_company="Acme Corp",
        job_description="Requires Python, Kubernetes, 5+ years experience.",
    ))

    print("\n--- Agent system prompt sample (with profile) ---")
    from agent.context import format_profile_block, resolve_candidate_profile, set_candidate_profile

    set_candidate_profile(format_profile_block({
        "skills": ["Python", "FastAPI", "AWS"],
        "years_experience": 5,
        "job_titles": ["Backend Engineer"],
        "seniority_level": "senior",
        "education": ["BSc Computer Science"],
    }))
    print(AGENT_SYSTEM_PROMPT.format(
        chat_history=[],
        input="find me remote python jobs",
        agent_scratchpad=[],
        candidate_profile=resolve_candidate_profile(),
    ))
