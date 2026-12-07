import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["TEACHER_INVITE_CODE"] = "invite-123"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["BACKUP_DIR"] = f"{_tmp}/backups"
os.environ["COLLEGE_SYNC"] = "0"                    # tests never look at the real college website
os.environ["SELF_SIGNUP"] = "1"                     # the tests make their users through sign-up (the real app has it off: the owner makes accounts)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def no_real_college_requests(monkeypatch):
    """The tests never visit the real college websites (that is slow, impolite and makes results depend on the weather). Anything that would
    use the shared polite client gets one that cannot connect; tests that need a website use their own fake (a patched fetch function or a client
    built with a fake `http`)."""
    import httpx
    from app.services import gndec

    class Offline:
        def get(self, url, *args, **kwargs):
            raise httpx.ConnectError("the network is switched off in tests")

    monkeypatch.setattr(gndec, "_SHARED", gndec.PoliteClient(delay=0, sleep=lambda s: None, http=Offline()))


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    return TestClient(app)


def student_payload(n, **over):
    p = {"name": f"Student {n}", "email": f"s{n}@x.edu", "password": "password123", "roll_number": str(n),
         "crn": f"C{n}", "urn": f"U{n}", "year": 3, "branch": "cse", "section": "a", "subsection": "a1"}
    p.update(over)
    return p


def register_student(client, n, **over):
    r = client.post("/api/auth/register/student", json=student_payload(n, **over))
    assert r.status_code == 201, r.text
    return r.json()


def register_teacher(client, n=1):
    r = client.post("/api/auth/register/teacher", json={
        "name": f"Teacher {n}", "email": f"t{n}@x.edu", "password": "password123", "teacher_id": f"T{n}",
        "department": "CSE", "subjects": ["ML"], "invite_code": "invite-123"})
    assert r.status_code == 201, r.text
    return r.json()


def auth(tok):
    return {"Authorization": f"Bearer {tok['access_token']}"}
