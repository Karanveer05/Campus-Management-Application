"""Sets up a demo you can look at: one LIVE class with people already in it, and one finished class with a recording.

Run it (the app and the meeting server must be running):   python -m scripts.demo_meeting
Then sign in as  teacher@campus365.demo  or  student@campus365.demo  (password Demo@1234) and open Applications > Meetings.
Leave this window running: the demo people stay in the live class until you press Ctrl+C.

Everyone in the demo is a bot using fake cameras. It uses the demo students and Prof Arjun Mehta (teacher2) as host,
so your own sign-ins (Dr Meera Rao / Aarav Sharma) are free for you to use."""
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
import struct

os.environ.setdefault("JWT_SECRET", "campus365-local-" + "x" * 30)           # the same secret the running server uses, so tokens made here are accepted

from playwright.sync_api import sync_playwright

from app.database import SessionLocal
from app.models import User

BASE = os.environ.get("C365_BASE", "http://localhost:8000").rstrip("/")
PW = "Demo@1234"


def call(method, path, token=None, body=None, form=None, multipart=None):
    headers = {"Authorization": "Bearer " + token} if token else {}
    data = None
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    elif form is not None:
        data, headers["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    elif multipart is not None:
        fields, (fname, fbytes, ctype) = multipart
        b = "----demo" + str(random.randint(10**9, 10**10))
        parts = [f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{fname}"\r\nContent-Type: {ctype}\r\n\r\n'.encode() + fbytes + f"\r\n--{b}--\r\n".encode())
        data, headers["Content-Type"] = b"".join(parts), f"multipart/form-data; boundary={b}"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path} failed: {e.code} {e.read().decode()[:200]}")


_FAST = {"ok": None}


def login(email):
    """A sign-in token. Made locally (instant) when this machine shares the server's secret, else a normal password sign-in (slow: bcrypt)."""
    if _FAST["ok"] is not False:
        try:
            from app.security import create_token
            with SessionLocal() as db:
                u = db.query(User).filter(User.email == email).one()
                tok = create_token(u.id, u.role, u.token_version)
            if _FAST["ok"] is None:
                call("GET", "/api/auth/me", tok)                      # accepted by the server? if not, fall back for good
                _FAST["ok"] = True
            return tok
        except (SystemExit, Exception):
            _FAST["ok"] = False
    return call("POST", "/api/auth/login", body={"email": email, "password": PW})["access_token"]


def png(rgb):
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    raw = b"".join(b"\x00" + bytes(rgb) * 120 for _ in range(80))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 120, 80, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def say(mid, tok, text, reply_to=None):
    form = {"body": text, **({"reply_to_id": reply_to} if reply_to else {})}
    return call("POST", f"/api/meetings/{mid}/messages", tok, form=form)


def react(msg_id, tok, emoji):
    call("PUT", f"/api/meetings/messages/{msg_id}/reaction", tok, body={"emoji": emoji})


RECORD_JS = """async ([mid, rid, token, secs]) => {
  const cv = document.createElement('canvas'); cv.width = 960; cv.height = 540; const c = cv.getContext('2d'), stream = cv.captureStream(15);
  const ac = new AudioContext(), dest = ac.createMediaStreamDestination(), osc = ac.createOscillator(), g = ac.createGain(); osc.frequency.value = 220; g.gain.value = 0.03; osc.connect(g).connect(dest); osc.start();
  const rec = new MediaRecorder(new MediaStream([...stream.getVideoTracks(), ...dest.stream.getAudioTracks()]), { mimeType: 'video/webm;codecs=vp8,opus' });
  let seq = 0, q = Promise.resolve(); const t0 = Date.now();
  rec.ondataavailable = e => { if (e.data.size) q = q.then(async () => { const r = await fetch(`/api/meetings/${mid}/recording/${rid}/chunk?seq=${seq}`, { method: 'PUT', headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/octet-stream' }, body: await e.data.arrayBuffer() }); if (r.ok) seq++; }); };
  const draw = () => { const t = (Date.now() - t0) / 1000; const grd = c.createLinearGradient(0, 0, 960, 540); grd.addColorStop(0, '#1a73e8'); grd.addColorStop(1, '#0b2a6b'); c.fillStyle = grd; c.fillRect(0, 0, 960, 540);
    c.fillStyle = '#fff'; c.font = '700 44px Roboto, Arial'; c.fillText('Kinematics revision', 60, 90); c.font = '28px Roboto, Arial'; c.fillText('Projectile motion: range R = u\\u00B2 sin 2\\u03B8 / g', 60, 150);
    c.strokeStyle = 'rgba(255,255,255,.4)'; c.lineWidth = 3; c.beginPath(); for (let x = 0; x <= 800; x += 10) { const y = 460 - 4 * (x / 8) * (1 - x / 800) * 1.9; x ? c.lineTo(100 + x, y) : c.moveTo(100 + x, y); } c.stroke();
    const x = (t * 90) % 800, y = 460 - 4 * (x / 8) * (1 - x / 800) * 1.9; c.fillStyle = '#fbbc04'; c.beginPath(); c.arc(100 + x, y, 14, 0, 7); c.fill(); c.fillStyle = '#fff'; c.font = '22px Roboto, Arial'; c.fillText('Demo recording  ' + t.toFixed(1) + ' s', 60, 510); };
  const iv = setInterval(draw, 66); rec.start(2000);
  await new Promise(r => setTimeout(r, secs * 1000)); const stopped = new Promise(r => rec.onstop = r); rec.stop(); await stopped; clearInterval(iv); await q; osc.stop(); return seq; }"""

CONNECT_JS = """async (list) => {
  window._demo = window._demo || {}; const out = [];
  await Promise.all(list.map(async v => { try { const r = new LivekitClient.Room({ adaptiveStream: true, dynacast: true }); await r.connect(v.url, v.token);
    if (v.publish) { await r.localParticipant.setCameraEnabled(true); await r.localParticipant.setMicrophoneEnabled(true); }
    window._demo[v.name] = r; out.push(v.name + (v.publish ? ' [' + [...r.localParticipant.trackPublications.values()].map(t => t.source).join(', ') + ']' : '')); } catch (e) { out.push('FAILED ' + v.name + ': ' + e.message); } }));
  return out; }"""


def main():
    with SessionLocal() as db:
        teacher_main = db.query(User).filter(User.email == "teacher@campus365.demo").one()
        host_user = db.query(User).filter(User.email == "teacher2@campus365.demo").one()
        students = [u for u in db.query(User).filter(User.role == "student", User.email.like("%@campus365.demo")).order_by(User.id) if u.email != "student@campus365.demo"]
        me_student = db.query(User).filter(User.email == "student@campus365.demo").one()
        info = {u.id: (u.email, u.name) for u in students}
    if len(students) < 12:
        raise SystemExit("Run the demo data first: python -m scripts.seed_demo")
    with SessionLocal() as db:                              # remove demo meetings from an earlier run so they do not pile up
        from app.models import Meeting
        for mt in db.query(Meeting).filter(Meeting.title.like("DEMO:%")).all():
            db.delete(mt)
        db.commit()
    print("Signing in demo people...")
    host = login(host_user.email)
    crew = students[:10]                                   # 0 = speaking student, 1..8 = viewers, 9 = chatterbox
    tokens = {u.id: login(u.email) for u in crew}
    invite = [u.id for u in students[:20]] + [me_student.id, teacher_main.id]

    # ---------------------------------------------------------------- 1. a finished class with chat, a poll, questions and a recording
    print("Creating the finished class with a recording...")
    a = call("POST", "/api/meetings", host, body={"title": "DEMO: Kinematics revision (recorded)", "mode": "class", "member_ids": invite})["id"]
    call("POST", f"/api/meetings/{a}/join", host)
    for u in crew[:8]:
        call("POST", f"/api/meetings/{a}/join", tokens[u.id])
    s = {i: tokens[crew[i].id] for i in range(10)}
    m1 = say(a, host, "Welcome everyone. Today we revise projectile motion.")
    m2 = say(a, s[1], "Sir, is the range maximum at 45 degrees?")
    m3 = say(a, host, "Yes, when launch and landing heights are the same.", reply_to=m2["id"])
    for i, e in ((2, "👍"), (3, "❤️"), (1, "🙏")):
        react(m3["id"], s[i], e)
    say(a, s[4], "Thank you sir, that cleared my doubt.")
    call("POST", f"/api/meetings/{a}/messages", s[2], multipart=({"body": "my diagram of the trajectory"}, ("trajectory.png", png((66, 133, 244)), "image/png")))
    poll = call("POST", f"/api/meetings/{a}/polls", host, body={"question": "Which formula gives the time of flight?", "options": ["2u sin(theta) / g", "u sin(theta) / g", "u cos(theta) / g"]})
    for i, pick in zip(range(1, 8), (0, 0, 0, 1, 0, 2, 0)):
        call("PUT", f"/api/meetings/polls/{poll['id']}/vote", s[i], body={"option_ids": [poll["options"][pick]["id"]]})
    call("POST", f"/api/meetings/polls/{poll['id']}/close", host)
    qs = call("POST", f"/api/meetings/{a}/questions", s[3], body={"text": "Will projectile problems come in the unit test?"})
    qid = next(q["id"] for q in qs)
    call("POST", f"/api/meetings/{a}/questions", s[5], body={"text": "Can you share the formula sheet?"})
    for i in (1, 2, 4, 6):
        call("PUT", f"/api/meetings/questions/{qid}/vote", s[i])
    call("PUT", f"/api/meetings/questions/{qid}/answered", host, body={"answered": True})
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"])
        ctx = b.new_context(permissions=["camera", "microphone"]); pg = ctx.new_page(); pg.goto(BASE); pg.wait_for_function("window.LivekitClient")
        for attempt in range(1, 4):                         # a recording that captured nothing is discarded by the server, so retry
            rid = call("POST", f"/api/meetings/{a}/recording/start", host)["id"]
            print(f"Recording a 14 second demo clip (try {attempt})...")
            chunks = pg.evaluate(RECORD_JS, [a, rid, host, 14])
            saved = call("POST", f"/api/meetings/{a}/recording/stop", host, body={"duration_s": 14})["saved"]
            if saved:
                break
        call("POST", f"/api/meetings/{a}/end", host)
        print(f"  finished class ready (recording saved: {saved}, {chunks} chunks)")

        # ------------------------------------------------------------ 2. the live class
        print("Starting the live class...")
        mid = call("POST", "/api/meetings", host, body={"title": "DEMO: Physics - Thermodynamics (LIVE class)", "mode": "class", "member_ids": invite})["id"]
        hj = call("POST", f"/api/meetings/{mid}/join", host)
        for u in crew[:9]:
            call("POST", f"/api/meetings/{mid}/join", tokens[u.id])
        call("POST", f"/api/meetings/{mid}/speaker/{crew[0].id}", host, body={"on": True})           # the first student may speak
        joins = [{"name": host_user.name, "url": hj["url"], "token": hj["token"], "publish": True}]
        for i, u in enumerate(crew[:9]):
            j = call("POST", f"/api/meetings/{mid}/join", tokens[u.id])                                  # a fresh ticket carries the new speaking right
            joins.append({"name": u.name, "url": j["url"], "token": j["token"], "publish": i == 0})
        print("  connecting", len(joins), "people:", pg.evaluate(CONNECT_JS, joins))
        time.sleep(2)
        c1 = say(mid, host, "Good morning! We start with the first law of thermodynamics.")
        c2 = say(mid, s[2], "Good morning sir.")
        c3 = say(mid, s[3], "Sir, does the first law apply to open systems too?")
        c4 = say(mid, host, "Yes, with mass flow terms added. I will show an example.", reply_to=c3["id"])
        react(c4["id"], s[3], "👍"); react(c4["id"], s[5], "🙏")
        call("POST", f"/api/meetings/{mid}/messages", host, multipart=({"body": "energy balance diagram"}, ("energy-balance.png", png((52, 168, 83)), "image/png")))
        call("POST", f"/api/meetings/{mid}/hand", s[6], body={"up": True})
        lp = call("POST", f"/api/meetings/{mid}/polls", host, body={"question": "Is internal energy a state function?", "options": ["Yes", "No", "Not sure"]})
        for i, pick in zip((1, 2, 3, 4), (0, 0, 0, 2)):
            call("PUT", f"/api/meetings/polls/{lp['id']}/vote", s[i], body={"option_ids": [lp["options"][pick]["id"]]})
        call("POST", f"/api/meetings/{mid}/questions", s[7], body={"text": "What is the difference between heat and temperature?"})
        call("POST", f"/api/meetings/{mid}/questions", s[8], body={"text": "Will we cover the second law today?"})
        with SessionLocal() as db:                          # you (the student account) walk straight in; the waiting room is on for everyone else
            from app.models import MeetingMember
            mm = db.get(MeetingMember, (mid, me_student.id))
            if mm:
                mm.state = "admitted"
            db.commit()
        call("PUT", f"/api/meetings/{mid}/settings", host, body={"lobby": True})
        print("\n" + "=" * 70)
        print(" DEMO READY.  Open http://localhost:8000 and go to Applications > Meetings")
        print("   Teacher:  teacher@campus365.demo / Demo@1234   (a moderator: sees host tools)")
        print("   Student:  student@campus365.demo / Demo@1234   (a viewer: can raise a hand)")
        print("   LIVE: 'DEMO: Physics - Thermodynamics' with 10 people, chat, poll, questions")
        print("   WAITING ROOM: about 25 seconds in, a student bot asks to join. As the teacher you get an Admit / Deny card and a chime.")
        print("   FINISHED: 'DEMO: Kinematics revision (recorded)' has Chat, Recordings, My notes")
        print(" Keep this window open. Press Ctrl+C to end the demo.")
        print("=" * 70, flush=True)
        lines = [(2, "Sir, can you repeat the last point?"), (4, "Is Q = delta U + W correct?"), (5, "Understood, thanks sir."), (3, "Could you share the slides?"), (8, "Yes sir, the sign convention matters."), (6, "Got it now.")]
        k, tick, asked, settled = 0, 0, False, False
        late = crew[9]                                      # joins through the waiting room
        try:
            while True:
                time.sleep(5)
                tick += 1
                try:
                    if tick == 5 and not asked:             # the host sees "wants to join" with Admit / Deny
                        asked = True
                        call("POST", f"/api/meetings/{mid}/join", tokens[late.id])
                        print("  a student bot is asking to join: admit or deny it as the teacher", flush=True)
                    elif asked and not settled:
                        j = call("POST", f"/api/meetings/{mid}/join", tokens[late.id])
                        if j["state"] == "ready":
                            settled = True
                            pg.evaluate(CONNECT_JS, [{"name": late.name, "url": j["url"], "token": j["token"], "publish": False}])
                            say(mid, tokens[late.id], "Thank you for letting me in, sir.")
                        elif j["state"] == "denied":
                            settled = True                  # a person said no, so stop asking
                    if tick % 9 == 0:                       # a new chat line about every 45 seconds
                        i, text = lines[k % len(lines)]
                        k += 1
                        say(mid, s[i], text)
                except SystemExit:
                    break                                   # the meeting was ended
        except KeyboardInterrupt:
            pass
        print("Ending the demo meeting...")
        try:
            call("POST", f"/api/meetings/{mid}/end", host)
        except SystemExit:
            pass
        b.close()


if __name__ == "__main__":
    sys.exit(main())
