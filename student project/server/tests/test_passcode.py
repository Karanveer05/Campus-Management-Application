"""Passcode reset / change by SMS code (the dev outbox stands in for the SMS provider)."""
import re

import pytest

from app.database import SessionLocal
from app.models import OtpCode
from app.services import mailer, otp, sms
from tests.conftest import register_student


@pytest.fixture(autouse=True)
def outbox(tmp_path, monkeypatch):
    box = tmp_path / "outbox.log"
    monkeypatch.setattr(sms, "OUTBOX", box)
    monkeypatch.setattr(sms, "PROVIDER", "outbox")
    mail = tmp_path / "mail.log"
    monkeypatch.setattr(mailer, "OUTBOX", mail)
    monkeypatch.setattr(mailer, "PROVIDER", "outbox")
    monkeypatch.setattr(otp, "COOLDOWN_S", 0)             # tests ask repeatedly; cooldown has its own test
    return box


def mail_code(tmp_path):
    return re.findall(r"code: (\d{6})", (tmp_path / "mail.log").read_text())[-1]


def code_from(box):
    return re.findall(r"(\d{6}) is your", box.read_text())[-1]


def H(tok):
    return {"Authorization": "Bearer " + tok["access_token"]}


def test_student_forgot_flow_resets_and_signs_out_everywhere(client, outbox):
    tok = register_student(client, 1, phone="98765 43210")
    other_device = client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).json()
    r = client.post("/api/auth/forgot", json={"email": "s1@x.edu"})
    assert r.status_code == 200
    assert "+919876543210" in outbox.read_text()                                        # default country code added
    code = code_from(outbox)
    assert client.post("/api/auth/reset", json={"email": "s1@x.edu", "code": "000000" if code != "000000" else "111111", "new_password": "newpass999"}).status_code == 400
    ok = client.post("/api/auth/reset", json={"email": "s1@x.edu", "code": code, "new_password": "newpass999"})
    assert ok.status_code == 200
    assert client.get("/api/auth/me", headers=H(tok)).status_code == 401                # both old sessions are dead
    assert client.get("/api/auth/me", headers=H(other_device)).status_code == 401
    assert client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "newpass999"}).status_code == 200
    assert client.post("/api/auth/reset", json={"email": "s1@x.edu", "code": code, "new_password": "another999"}).status_code == 400   # a code works once


def test_teacher_forgot_flow(client, outbox):
    t = client.post("/api/auth/register/teacher", json={"name": "Teacher 1", "email": "t1@x.edu", "password": "password123", "teacher_id": "T1", "phone": "+91 99999 11111",
                                                       "department": "CSE", "subjects": ["ML"], "invite_code": "invite-123"}).json()
    assert client.post("/api/auth/forgot", json={"email": "t1@x.edu"}).status_code == 200
    code = code_from(outbox)
    assert client.post("/api/auth/reset", json={"email": "t1@x.edu", "code": code, "new_password": "teachernew1"}).status_code == 200
    assert client.get("/api/auth/me", headers=H(t)).status_code == 401


def test_no_enumeration_and_missing_phone(client, outbox):
    register_student(client, 1)                                                          # no phone saved
    a = client.post("/api/auth/forgot", json={"email": "nobody@x.edu"}).json()
    b = client.post("/api/auth/forgot", json={"email": "s1@x.edu"}).json()
    assert a == b and not outbox.exists()                                                # same answer, nothing sent
    assert client.post("/api/auth/reset", json={"email": "s1@x.edu", "code": "123456", "new_password": "newpass999"}).status_code == 400


def test_wrong_tries_burn_the_code_and_it_expires(client, outbox):
    register_student(client, 1, phone="9876543210")
    client.post("/api/auth/forgot", json={"email": "s1@x.edu"})
    code = code_from(outbox); wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert client.post("/api/auth/reset", json={"email": "s1@x.edu", "code": wrong, "new_password": "newpass999"}).status_code == 400
    assert client.post("/api/auth/reset", json={"email": "s1@x.edu", "code": code, "new_password": "newpass999"}).status_code == 400   # burned
    client.post("/api/auth/forgot", json={"email": "s1@x.edu"})
    code = code_from(outbox)
    with SessionLocal() as db:
        row = db.query(OtpCode).order_by(OtpCode.id.desc()).first(); row.expires_at = row.created_at; db.commit()
    assert client.post("/api/auth/reset", json={"email": "s1@x.edu", "code": code, "new_password": "newpass999"}).status_code == 400   # expired


def test_cooldown_and_hourly_limit(client, outbox, monkeypatch):
    register_student(client, 1, phone="9876543210")
    monkeypatch.setattr(otp, "COOLDOWN_S", 45)
    assert client.post("/api/auth/forgot", json={"email": "s1@x.edu"}).status_code == 200
    assert client.post("/api/auth/forgot", json={"email": "s1@x.edu"}).status_code == 429
    monkeypatch.setattr(otp, "COOLDOWN_S", 0)
    for _ in range(4):
        assert client.post("/api/auth/forgot", json={"email": "s1@x.edu"}).status_code == 200
    assert client.post("/api/auth/forgot", json={"email": "s1@x.edu"}).status_code == 429   # 6th within the hour


def test_signed_in_change_with_code_keeps_this_device_only(client, outbox):
    tok = register_student(client, 1, phone="9876543210")
    other = client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).json()
    r = client.post("/api/auth/passcode/request", json={"channel": "sms"}, headers=H(tok)); assert r.status_code == 200 and "3210" in r.json()["message"] and "98765" not in r.json()["message"]
    done = client.post("/api/auth/passcode/confirm", json={"code": code_from(outbox), "new_password": "changed1234"}, headers=H(tok))
    assert done.status_code == 200
    assert client.get("/api/auth/me", headers=H(done.json())).status_code == 200                    # this device carries on
    assert client.get("/api/auth/me", headers=H(other)).status_code == 401 and client.get("/api/auth/me", headers=H(tok)).status_code == 401
    assert client.post("/api/auth/passcode/request", json={"channel": "sms"}).status_code == 401
    nophone = register_student(client, 2)
    assert client.post("/api/auth/passcode/request", json={"channel": "sms"}, headers=H(nophone)).status_code == 422


def test_signup_takes_a_phone(client):
    assert client.post("/api/auth/register/student", json={"name": "Bad Phone", "email": "bp@x.edu", "password": "password123", "crn": "C9", "urn": "U9", "year": 1, "branch": "cse", "section": "a", "phone": "abc"}).status_code == 422
    tok = register_student(client, 3, phone="98765 11111")
    assert client.get("/api/profile/me", headers=H(tok)).json()["phone"] == "98765 11111"


def test_new_number_cannot_receive_codes_for_a_day(client, outbox):
    tok = register_student(client, 1, phone="9876543210")
    client.put("/api/profile/me", json={"phone": "9123456789"}, headers=H(tok))                 # e.g. a hijacked session swapping the number
    assert client.post("/api/auth/passcode/request", json={"channel": "sms"}, headers=H(tok)).status_code == 429
    assert client.post("/api/auth/forgot", json={"email": "s1@x.edu"}).status_code == 429 and not outbox.exists()
    with SessionLocal() as db:
        from app.models import StudentProfile
        sp = db.query(StudentProfile).one(); sp.phone_changed_at = None; db.commit()
    assert client.post("/api/auth/passcode/request", json={"channel": "sms"}, headers=H(tok)).status_code == 200


def test_forgot_by_email_works_even_without_a_phone(client, tmp_path):
    register_student(client, 1)                                                          # no phone saved
    assert client.post("/api/auth/forgot", json={"email": "s1@x.edu", "channel": "email"}).status_code == 200
    body = (tmp_path / "mail.log").read_text()
    assert "to s1@x.edu" in body and "Never share" in body
    assert client.post("/api/auth/reset", json={"email": "s1@x.edu", "code": mail_code(tmp_path), "new_password": "viaemail999"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "viaemail999"}).status_code == 200


def test_change_passcode_choose_email_or_sms(client, tmp_path, outbox):
    tok = register_student(client, 1, phone="9876543210")
    r = client.post("/api/auth/passcode/request", json={"channel": "email"}, headers=H(tok)); assert r.status_code == 200 and "@x.edu" in r.json()["message"] and "s1@" not in r.json()["message"]
    assert not outbox.exists()                                                           # chose email, so no text was sent
    assert client.post("/api/auth/passcode/request", json={"channel": "pigeon"}, headers=H(tok)).status_code == 422
    assert client.post("/api/auth/passcode/confirm", json={"code": mail_code(tmp_path), "new_password": "emailpass99"}, headers=H(tok)).status_code == 200


def test_two_step_sign_in_by_email(client, tmp_path):
    tok = register_student(client, 1)
    assert client.get("/api/auth/2fa", headers=H(tok)).json() == {"enabled": False, "channel": "email", "has_phone": False}
    assert client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).json().get("access_token")          # off by default
    client.post("/api/auth/2fa/request", json={"channel": "email"}, headers=H(tok))
    assert client.post("/api/auth/2fa/confirm", json={"code": "000000", "enabled": True, "channel": "email"}, headers=H(tok)).status_code == 400
    assert client.post("/api/auth/2fa/confirm", json={"code": mail_code(tmp_path), "enabled": True, "channel": "email"}, headers=H(tok)).json()["enabled"] is True
    r = client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).json()
    assert r["two_step"] is True and "access_token" not in r and r["challenge"]                                                       # password alone is not enough
    assert client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "wrong-pass1"}).status_code == 401
    assert client.post("/api/auth/login/verify", json={"challenge": r["challenge"], "code": "000000"}).status_code == 400
    assert client.post("/api/auth/login/verify", json={"challenge": "garbage", "code": mail_code(tmp_path)}).status_code == 401
    ok = client.post("/api/auth/login/verify", json={"challenge": r["challenge"], "code": mail_code(tmp_path)})
    assert ok.status_code == 200 and client.get("/api/auth/me", headers=H(ok.json())).status_code == 200
    assert client.post("/api/auth/login/verify", json={"challenge": r["challenge"], "code": mail_code(tmp_path)}).status_code == 400       # code is single-use
    assert client.post("/api/auth/login/resend", json={"challenge": r["challenge"]}).status_code == 200
    client.post("/api/auth/2fa/request", json={"channel": "email"}, headers=H(ok.json()))                                              # turning it off needs a code too
    assert client.post("/api/auth/2fa/confirm", json={"code": mail_code(tmp_path), "enabled": False, "channel": "email"}, headers=H(ok.json())).json()["enabled"] is False


def test_two_step_by_sms_falls_back_to_email(client, tmp_path, outbox):
    tok = register_student(client, 1, phone="9876543210")
    client.post("/api/auth/2fa/request", json={"channel": "sms"}, headers=H(tok))
    client.post("/api/auth/2fa/confirm", json={"code": code_from(outbox), "enabled": True, "channel": "sms"}, headers=H(tok))
    r = client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).json()
    assert r["channel"] == "sms" and "+919876543210" in outbox.read_text()
    assert client.post("/api/auth/login/verify", json={"challenge": r["challenge"], "code": code_from(outbox)}).status_code == 200
    with SessionLocal() as db:                                                                                                          # number removed: don't lock them out
        from app.models import StudentProfile
        sp = db.query(StudentProfile).one(); sp.phone = None; db.commit()
    import app.services.otp as o
    o.COOLDOWN_S = 0
    r2 = client.post("/api/auth/login", json={"email": "s1@x.edu", "password": "password123"}).json()
    assert r2["two_step"] and "to s1@x.edu" in (tmp_path / "mail.log").read_text()
