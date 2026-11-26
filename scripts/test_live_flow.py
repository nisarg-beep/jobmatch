"""
Full-stack live integration test — the real thing, end to end.

Unlike test_auth_flow.py (which stubs the LLM), this one exercises the
actual pipeline: a real .docx resume is generated, uploaded over HTTP, parsed
by Gemini, stored, and then used to personalise a real chat reply.

It starts its own uvicorn server on a spare port against a throwaway
database, so it never touches your real data/app.db.

What it proves:
  1. Signup -> upload a real resume -> the profile is parsed and stored.
  2. GET /resume/me returns the parsed skills.
  3. A chat reply reflects THAT user's resume (not a generic answer).
  4. Logging out and back in still has the resume — the memory is on the
     account, not in the browser.
  5. A second user gets a different, un-personalised answer.

Requires network access (Gemini) — so it's opt-in, not part of a fast test
suite. Run with:  python3 scripts/test_live_flow.py
"""

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS, FAIL = "  PASS", "  FAIL"
failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"{PASS}  {label}")
    else:
        print(f"{FAIL}  {label} {detail}")
        failures.append(label)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_resume_docx(path: Path) -> None:
    """Builds a small, realistic-looking resume the parser can work with."""
    from docx import Document

    doc = Document()
    doc.add_heading("Priya Raman", level=1)
    doc.add_paragraph("Senior Backend Engineer")
    doc.add_paragraph("priya.raman@example.com | Bengaluru, India")

    doc.add_heading("Experience", level=2)
    doc.add_paragraph(
        "Senior Backend Engineer, Northwind Systems (2021 - present). "
        "Built and maintained Python microservices using FastAPI and Django, "
        "with PostgreSQL and Redis for storage. Deployed services on AWS using "
        "Docker and Kubernetes, and set up CI/CD pipelines with GitHub Actions "
        "and Terraform. Worked with Kafka for event streaming."
    )
    doc.add_paragraph(
        "Backend Engineer, Cobalt Analytics (2018 - 2021). "
        "Developed Python REST APIs, wrote unit tests with pytest, and "
        "maintained a MongoDB datastore."
    )

    doc.add_heading("Skills", level=2)
    doc.add_paragraph(
        "Python, FastAPI, Django, PostgreSQL, Redis, MongoDB, Docker, "
        "Kubernetes, AWS, Terraform, Kafka, GitHub Actions, pytest"
    )

    doc.add_heading("Education", level=2)
    doc.add_paragraph("B.E. Computer Science, Anna University, 2017")

    doc.save(path)


def wait_for_server(url: str, timeout: float = 90.0) -> bool:
    import urllib.error
    import urllib.request

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except (urllib.error.URLError, ConnectionError, OSError):
            time.sleep(1)
    return False


def main() -> int:
    import requests

    port = free_port()
    base = f"http://127.0.0.1:{port}"

    tmp_dir = Path(tempfile.mkdtemp(prefix="jobmatch_live_"))
    db_path = tmp_dir / "live.db"
    resume_path = tmp_dir / "priya_resume.docx"

    make_resume_docx(resume_path)

    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path}"

    print(f"Starting server on {base} (db: {db_path})...")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port), "--log-level", "warning"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )

    try:
        if not wait_for_server(f"{base}/health"):
            print("Server failed to start in time.")
            return 1
        print("Server up.\n")

        # --- 1. Signup ---
        email = f"priya.{int(time.time())}@example.com"
        r = requests.post(f"{base}/auth/signup", json={
            "email": email, "password": "correct-horse-battery", "full_name": "Priya Raman",
        }, timeout=30)
        check("signup succeeds", r.status_code == 201, f"got {r.status_code}: {r.text[:200]}")
        token = r.json()["access_token"]
        hdr = {"Authorization": f"Bearer {token}"}

        # --- 2. Upload a real resume ---
        with open(resume_path, "rb") as f:
            r = requests.post(
                f"{base}/resume/upload",
                headers=hdr,
                files={"file": ("priya_resume.docx", f,
                                "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                data={"session_id": "live-test-session"},
                timeout=120,
            )
        check("resume upload + parse succeeds", r.status_code == 200, f"got {r.status_code}: {r.text[:300]}")

        if r.status_code == 200:
            parsed = r.json()
            print(f"      parsed: {parsed['seniority_level']}, "
                  f"{parsed['years_experience']} yrs, {len(parsed['skills'])} skills")
            check("parsed resume has skills", len(parsed["skills"]) > 0)
            check("parsed resume detected seniority",
                  parsed["seniority_level"] in {"entry", "mid", "senior", "lead"},
                  f"got {parsed['seniority_level']}")

            skills = [s.lower() for s in parsed["skills"]]
            has_python = any("python" in s for s in skills)
            check("parsed resume includes Python", has_python, f"got {parsed['skills']}")

        # --- 3. GET /resume/me ---
        r = requests.get(f"{base}/resume/me", headers=hdr, timeout=30)
        check("GET /resume/me returns the stored profile", r.status_code == 200, f"got {r.status_code}")
        stored_skills = r.json().get("skills", []) if r.status_code == 200 else []

        # --- 4. Chat reflects the resume ---
        r = requests.post(f"{base}/chat/", headers=hdr, timeout=180, json={
            "message": "What kind of job should I be looking for based on my background?",
            "session_id": "live-test-session",
        })
        check("chat returns a reply", r.status_code == 200, f"got {r.status_code}: {r.text[:300]}")
        check("chat response reports has_resume=true", r.json().get("has_resume") is True)

        reply = r.json().get("reply", "")
        print("\n--- chat reply ---")
        print(reply[:600])
        print("------------------\n")

        # The reply should mention something specific to this resume —
        # that's the whole point of the feature.
        lower = reply.lower()
        mentions_profile = any(
            term in lower for term in
            ["python", "fastapi", "kubernetes", "aws", "backend", "microservice", "docker", "senior"]
        )
        check("chat reply is personalised (mentions resume specifics)", mentions_profile,
              f"reply didn't reference the profile: {reply[:200]}")

        # --- 5. Logout / log back in — resume must still be there ---
        r = requests.post(f"{base}/auth/login", json={
            "email": email, "password": "correct-horse-battery",
        }, timeout=30)
        check("login succeeds", r.status_code == 200, f"got {r.status_code}")
        token2 = r.json()["access_token"]
        hdr2 = {"Authorization": f"Bearer {token2}"}

        r = requests.get(f"{base}/resume/me", headers=hdr2, timeout=30)
        check("resume survives logout + login (new token)", r.status_code == 200, f"got {r.status_code}")
        if r.status_code == 200:
            check("stored skills are identical after re-login",
                  r.json()["skills"] == stored_skills,
                  f"{r.json()['skills']} != {stored_skills}")

        # A brand-new session id, but same account — the agent should still
        # personalise, because identity comes from the user, not the session.
        r = requests.post(f"{base}/chat/", headers=hdr2, timeout=180, json={
            "message": "Which of my skills should I put first on a CV?",
            "session_id": "a-brand-new-conversation-id",
        })
        check("new conversation still personalises", r.status_code == 200, f"got {r.status_code}")
        if r.status_code == 200:
            lower2 = r.json().get("reply", "").lower()
            mentions2 = any(
                term in lower2 for term in
                ["python", "fastapi", "kubernetes", "aws", "docker", "backend"]
            )
            check("new-conversation reply mentions resume skills", mentions2,
                  f"reply: {r.json().get('reply','')[:200]}")

        # --- 6. A different user must NOT inherit the profile ---
        other_email = f"other.{int(time.time())}@example.com"
        r = requests.post(f"{base}/auth/signup", json={
            "email": other_email, "password": "correct-horse-battery",
        }, timeout=30)
        other_hdr = {"Authorization": f"Bearer {r.json()['access_token']}"}

        r = requests.get(f"{base}/resume/me", headers=other_hdr, timeout=30)
        check("a different user has no resume", r.status_code == 404, f"got {r.status_code}")

        r = requests.post(f"{base}/chat/", headers=other_hdr, timeout=180, json={
            "message": "What kind of job should I be looking for based on my background?",
            "session_id": "other-user-session",
        })
        check("a different user's chat works", r.status_code == 200, f"got {r.status_code}")
        if r.status_code == 200:
            check("a different user's chat reports has_resume=false",
                  r.json().get("has_resume") is False)

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED: {failures}")
        return 1

    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
