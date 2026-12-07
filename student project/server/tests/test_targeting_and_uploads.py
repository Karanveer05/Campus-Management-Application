import io

import pytest

from .conftest import auth, register_student, register_teacher


@pytest.fixture()
def seeded(client):
    t = register_teacher(client)
    register_student(client, 1, section="A", subsection="A1")
    register_student(client, 2, section="A", subsection="A2")
    register_student(client, 3, section="B", subsection="B1")
    register_student(client, 4, branch="ECE", section="A", subsection="A1", name="Karanveer Singh")
    return client, t


def ids(client, t, flt):
    r = client.post("/api/targeting/preview", json=flt, headers=auth(t))
    assert r.status_code == 200, r.text
    return sorted(s["roll_number"] for s in r.json()["students"])


def test_filters_combine(seeded):
    c, t = seeded
    assert ids(c, t, {"year": 3, "branch": "cse", "section": "a"}) == ["1", "2"]
    assert ids(c, t, {"branch": "CSE", "section": "B", "subsection": "B1"}) == ["3"]
    assert ids(c, t, {"roll_numbers": ["1", "3", "4"]}) == ["1", "3", "4"]
    assert ids(c, t, {"roll_numbers": ["1", "3"], "section": "A"}) == ["1"]
    assert ids(c, t, {"name": "karan", "section": "A"}) == ["4"]
    assert ids(c, t, {"crns": ["c2"]}) == ["2"]


def test_empty_filter_rejected_unless_explicit(seeded):
    c, t = seeded
    assert c.post("/api/targeting/preview", json={}, headers=auth(t)).status_code == 422
    assert len(ids(c, t, {"all_students": True})) == 4


def test_name_wildcards_are_literal(seeded):
    c, t = seeded
    assert ids(c, t, {"name": "%"}) == []


def test_students_cannot_preview_audiences(seeded):
    c, _ = seeded
    s = c.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).json()
    assert c.post("/api/targeting/preview", json={"year": 3}, headers=auth(s)).status_code == 403


def test_upload_validation():
    import asyncio
    from fastapi import HTTPException, UploadFile
    from starlette.datastructures import Headers

    from app.services.uploads import save_upload

    def up(name, data, ctype):
        return UploadFile(io.BytesIO(data), filename=name, headers=Headers({"content-type": ctype}))

    run = asyncio.run
    ok = run(save_upload(up("../../evil/tt.png", b"\x89PNG\r\n\x1a\n" + b"0" * 10, "image/png"), "timetable"))
    assert ok.path.exists() and ".." not in ok.stored_name and ok.original_name == "tt.png"

    for name, data, ctype, cat, code in [
        ("a.exe", b"MZ....", "application/octet-stream", "any", 415),
        ("a.png", b"not a png at all!!", "image/png", "image", 415),       # bad signature
        ("a.pdf", b"%PDF-1.4 x", "image/png", "document", 415),            # mime mismatch
        ("a.pdf", b"%PDF-1.4 x", "application/pdf", "image", 415),         # wrong category
        ("a.pdf", b"", "application/pdf", "document", 400),
    ]:
        with pytest.raises(HTTPException) as e:
            run(save_upload(up(name, data, ctype), cat))
        assert e.value.status_code == code, (name, e.value.detail)

    with pytest.raises(HTTPException) as e:
        run(save_upload(up("a.pdf", b"%PDF-" + b"0" * 100, "application/pdf"), "document", max_bytes=50))
    assert e.value.status_code == 413
