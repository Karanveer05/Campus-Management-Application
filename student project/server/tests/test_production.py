"""Going-live settings: the HTTPS switch, the private video key, and the readiness check."""
import json

from fastapi.testclient import TestClient

from app import config
from app.main import app
from scripts import preflight, secure_meetings


def test_https_is_redirected_only_when_switched_on(client, monkeypatch):
    assert client.get("/api/health").status_code == 200 and "strict-transport-security" not in client.get("/api/health").headers
    monkeypatch.setattr(config, "FORCE_HTTPS", True)
    r = client.get("/api/auth/me", follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"].startswith("https://")                      # a POST stays a POST: 308, not 301/302
    assert client.get("/api/health", follow_redirects=False).status_code == 200                       # monitors can still check
    assert client.post("/api/auth/login", json={"email": "a@b.cc", "password": "x"}, follow_redirects=False).status_code == 308


def test_a_proxy_that_says_https_is_believed_only_when_trusted(client, monkeypatch):
    monkeypatch.setattr(config, "FORCE_HTTPS", True)
    h = {"X-Forwarded-Proto": "https"}
    assert client.get("/api/auth/me", headers=h, follow_redirects=False).status_code == 308             # a header anyone could write is ignored by default
    monkeypatch.setattr(config, "TRUST_PROXY", True)
    r = client.get("/api/auth/me", headers=h, follow_redirects=False)
    assert r.status_code == 401 and r.headers["strict-transport-security"].startswith("max-age=")      # served (not signed in), with HSTS
    assert client.get("/api/auth/me", follow_redirects=False).status_code == 308                        # a request the proxy says is plain http


def test_meeting_keys_are_made_once_and_written_where_both_sides_read_them(tmp_path):
    yaml = tmp_path / "livekit.yaml"
    yaml.write_text('# Development settings for the Campus meeting server.\nport: 7880\nkeys:\n  campus365: campus365-dev-secret-change-me-in-production-0123456789\nlogging:\n  level: warn\n', encoding="utf-8")
    keys = tmp_path / ".livekit_keys"
    key, secret = secure_meetings.make_keys(keys, yaml)
    text = yaml.read_text(encoding="utf-8")
    assert key != config.DEV_LIVEKIT[0] and len(secret) >= 40 and config.DEV_LIVEKIT[1] not in text
    assert f'{key}: "{secret}"' in text and "logging:" in text and "port: 7880" in text                    # the rest of the file is untouched
    assert json.loads(keys.read_text(encoding="utf-8")) == {"key": key, "secret": secret}
    assert secure_meetings.make_keys(keys, yaml) is None                                                  # a second run changes nothing
    assert secure_meetings.make_keys(keys, yaml, force=True)[1] != secret                                  # --force makes a new pair


def test_the_app_reads_the_private_meeting_key_file(tmp_path, monkeypatch):
    monkeypatch.delenv("LIVEKIT_API_KEY", raising=False)
    monkeypatch.delenv("LIVEKIT_API_SECRET", raising=False)
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    assert config._livekit_keys() == config.DEV_LIVEKIT                                                    # nothing made yet: the development pair
    (tmp_path / ".livekit_keys").write_text(json.dumps({"key": "c365abc", "secret": "s" * 48}), encoding="utf-8")
    assert config._livekit_keys() == ("c365abc", "s" * 48)
    monkeypatch.setenv("LIVEKIT_API_KEY", "fromenv")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "envsecret")
    assert config._livekit_keys() == ("fromenv", "envsecret")                                              # the environment wins


def test_the_readiness_check_fails_a_development_setup_and_passes_a_good_one(monkeypatch):
    def levels():
        return {name: level for level, name, _, _ in preflight.checks()}
    monkeypatch.setattr(config, "FORCE_HTTPS", False)
    monkeypatch.setattr(config, "LIVEKIT_DEV_KEYS", True)
    monkeypatch.setattr(config, "TEACHER_INVITE_CODE", "teacher2026")
    monkeypatch.setattr(config, "SELF_SIGNUP", True)
    bad = levels()
    assert bad["HTTPS"] == "FAIL" and bad["Video meeting key"] == "FAIL" and bad["Email (reset codes)"] == "FAIL" and bad["Teacher self-sign-up"] == "WARN" and bad["Self sign-up"] == "FAIL"
    monkeypatch.setattr(config, "FORCE_HTTPS", True)
    monkeypatch.setattr(config, "TRUST_PROXY", True)
    monkeypatch.setattr(config, "LIVEKIT_DEV_KEYS", False)
    monkeypatch.setattr(config, "SELF_SIGNUP", False)                                                      # the invite code no longer matters once sign-up is closed
    good = levels()
    assert good["HTTPS"] == "PASS" and good["Video meeting key"] == "PASS" and good["Teacher self-sign-up"] == "PASS" and good["Self sign-up"] == "PASS" and good["Demo mode"] == "PASS"
    assert preflight.main() == 1                                                                           # no mail server is set up in the test: still a FAIL, so the exit code says so
