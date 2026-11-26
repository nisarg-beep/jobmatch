"""
Reproduces the /chat failure with a full traceback.

The live test only saw "500 Internal Server Error" because the server's
stderr was suppressed. This script calls the endpoint in-process through
TestClient, which surfaces the real exception.

Run with:  python3 scripts/debug_chat.py
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP_DB = Path(tempfile.gettempdir()) / "jobmatch_debug_chat.db"
if _TMP_DB.exists():
    _TMP_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB}"

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402
from backend.database import SessionLocal  # noqa: E402
from backend.models import ResumeProfile, User  # noqa: E402


def main() -> None:
    with TestClient(app) as client:
        r = client.post("/auth/signup", json={
            "email": "debug@example.com",
            "password": "supersecret",
            "full_name": "Debug User",
        })
        hdr = {"Authorization": f"Bearer {r.json()['access_token']}"}

        db = SessionLocal()
        try:
            user = db.query(User).filter_by(email="debug@example.com").one()
            db.add(ResumeProfile(
                user_id=user.id,
                filename="cv.pdf",
                skills=["Python", "FastAPI", "AWS"],
                years_experience=5,
                job_titles=["Backend Engineer"],
                seniority_level="senior",
                education=["BSc CS"],
            ))
            db.commit()
        finally:
            db.close()

        print("Calling /chat/ ...")
        r = client.post("/chat/", headers=hdr, json={
            "message": "What kind of job should I be looking for based on my background?",
            "session_id": "debug-session",
        })
        print("status:", r.status_code)
        print("body:", r.text[:3000])


if __name__ == "__main__":
    main()
