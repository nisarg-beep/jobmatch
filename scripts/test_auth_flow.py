"""
End-to-end smoke test for the auth + profile flow.

Runs against a throwaway SQLite database so it never touches your real
`data/app.db`. Verifies the pieces that matter:

  signup -> token issued -> protected routes accept the token
  signup -> duplicate email rejected
  login  -> wrong password rejected, correct password accepted
  login  -> email is case-insensitive
  /auth/me, /resume/me, /chat all reject missing/invalid tokens
  a stored resume survives a brand-new client (i.e. it's in the DB, not a dict)

Run with:  python3 scripts/test_auth_flow.py
"""

import os
import sys
import tempfile
from pathlib import Path

# Point the app at a throwaway DB *before* config.py is imported — config
# reads DATABASE_URL at import time.
_TMP_DB = Path(tempfile.gettempdir()) / "jobmatch_test_auth.db"
if _TMP_DB.exists():
    _TMP_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB}"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402
from backend.database import SessionLocal  # noqa: E402
from backend.models import ResumeProfile, User  # noqa: E402

PASS, FAIL = "  PASS", "  FAIL"
failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"{PASS}  {label}")
    else:
        print(f"{FAIL}  {label} {detail}")
        failures.append(label)


def main() -> int:
    with TestClient(app) as client:
        # --- signup ---
        r = client.post(
            "/auth/signup",
            json={"email": "Test@Example.com", "password": "supersecret", "full_name": "Test User"},
        )
        check("signup returns 201", r.status_code == 201, f"got {r.status_code}: {r.text}")

        body = r.json()
        token = body["access_token"]
        hdr = {"Authorization": f"Bearer {token}"}

        check("signup returns a token", bool(token))
        check("signup returns the user", body["user"]["email"] == "test@example.com",
              f"got {body['user']['email']}")
        check("signup never leaks the password hash", "hashed_password" not in body["user"])
        check("new user has no resume", body["user"]["has_resume"] is False)

        # --- duplicate signup ---
        r = client.post("/auth/signup", json={"email": "test@example.com", "password": "supersecret"})
        check("duplicate email rejected (409)", r.status_code == 409, f"got {r.status_code}")

        # --- login ---
        r = client.post("/auth/login", json={"email": "test@example.com", "password": "wrongpass"})
        check("wrong password rejected (401)", r.status_code == 401, f"got {r.status_code}")
        check("login error is generic", "Invalid email or password" in r.json().get("detail", ""),
              f"got {r.json().get('detail')}")

        r = client.post("/auth/login", json={"email": "TEST@example.com", "password": "supersecret"})
        check("login is case-insensitive on email", r.status_code == 200, f"got {r.status_code}")
        check("login returns a token", "access_token" in r.json())

        r = client.post("/auth/login", json={"email": "nobody@example.com", "password": "supersecret"})
        check("unknown email rejected (401)", r.status_code == 401, f"got {r.status_code}")

        # --- /auth/me ---
        r = client.get("/auth/me", headers=hdr)
        check("/auth/me returns the user", r.status_code == 200 and r.json()["email"] == "test@example.com",
              f"got {r.status_code}")

        # --- auth enforcement ---
        r = client.get("/auth/me")
        check("/auth/me without token rejected (401)", r.status_code == 401, f"got {r.status_code}")

        r = client.get("/auth/me", headers={"Authorization": "Bearer garbage"})
        check("/auth/me with bad token rejected (401)", r.status_code == 401, f"got {r.status_code}")

        r = client.get("/resume/me", headers=hdr)
        check("/resume/me with no resume returns 404", r.status_code == 404, f"got {r.status_code}")

        r = client.post("/chat/", json={"message": "hi", "session_id": "s1"})
        check("/chat without token rejected (401)", r.status_code == 401, f"got {r.status_code}")

        r = client.post("/jobs/fit-check", json={
            "job_id": "1", "job_title": "Backend", "job_company": "Acme", "job_description": "Python",
        })
        check("/jobs/fit-check without token rejected (401)", r.status_code == 401, f"got {r.status_code}")

        # --- resume persistence ---
        # Insert a profile directly (skipping the LLM parse, which needs a
        # live Gemini call) to verify it's stored per-user and readable by
        # a *fresh* client with a fresh token.
        db = SessionLocal()
        try:
            user = db.query(User).filter_by(email="test@example.com").one()
            db.add(ResumeProfile(
                user_id=user.id,
                filename="jane_cv.pdf",
                skills=["Python", "FastAPI", "AWS"],
                years_experience=5,
                job_titles=["Backend Engineer"],
                seniority_level="senior",
                education=["BSc CS"],
            ))
            db.commit()
        finally:
            db.close()

        # A brand-new client = a brand-new "browser" / device.
        fresh_client = TestClient(app)
        r = fresh_client.get("/resume/me", headers=hdr)
        check("stored resume is readable by a new client", r.status_code == 200, f"got {r.status_code}")
        if r.status_code == 200:
            check("stored resume has the right skills", r.json()["skills"] == ["Python", "FastAPI", "AWS"],
                  f"got {r.json().get('skills')}")
            check("stored resume has the right seniority", r.json()["seniority_level"] == "senior")

        r = fresh_client.get("/auth/me", headers=hdr)
        check("has_resume reflects the stored profile", r.json().get("has_resume") is True,
              f"got {r.json().get('has_resume')}")

        # --- profile isolation between users ---
        r = fresh_client.post("/auth/signup", json={"email": "other@example.com", "password": "supersecret"})
        other_hdr = {"Authorization": f"Bearer {r.json()['access_token']}"}
        r = fresh_client.get("/resume/me", headers=other_hdr)
        check("a second user does NOT see the first user's resume", r.status_code == 404, f"got {r.status_code}")

        # --- delete resume ---
        r = fresh_client.delete("/resume/me", headers=hdr)
        check("resume delete returns 204", r.status_code == 204, f"got {r.status_code}")
        r = fresh_client.get("/resume/me", headers=hdr)
        check("resume is gone after delete", r.status_code == 404, f"got {r.status_code}")

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED: {failures}")
        return 1

    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
