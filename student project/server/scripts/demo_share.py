"""A demo student shares their screen (a small slide deck) in YOUR live meeting, so you can see screen sharing.

Run (app + meeting server running, and you are inside a live meeting):   python -m scripts.demo_share [meeting id]
The presenter appears in the call with a big "is presenting" tile. Press Ctrl+C to stop sharing."""
import os
import sys
import time

os.environ.setdefault("JWT_SECRET", "campus365-local-" + "x" * 30)          # must match the running server so the host token we mint is accepted

from playwright.sync_api import sync_playwright

from app.database import SessionLocal
from app.models import Meeting, MeetingMember, User
from app.security import create_token
from scripts.demo_meeting import call, login

SLIDES = [
    ("The First Law of Thermodynamics", ["Energy cannot be created or destroyed", "ΔU = Q − W", "Internal energy is a state function"]),
    ("Heat and Work", ["Q: heat added to the system", "W: work done by the system", "Sign convention matters"]),
    ("Worked example", ["A gas absorbs 500 J and does 200 J of work", "ΔU = 500 − 200 = 300 J", "Check the units!"]),
    ("Questions?", ["Raise your hand to ask", "Use the Q&A tab for written questions"]),
]
PAGE_JS = """(slides) => {
  document.title = 'DemoSlides'; document.documentElement.style.cssText = 'margin:0;height:100%';
  document.body.style.cssText = 'margin:0;height:100vh;font-family:Roboto,Arial,sans-serif;background:linear-gradient(135deg,#0b2a6b,#1a73e8);color:#fff;display:grid;place-items:center;overflow:hidden';
  document.body.innerHTML = '<div id="s" style="width:80%;text-align:left"></div><div id="n" style="position:fixed;right:24px;bottom:16px;opacity:.7;font-size:20px"></div>';
  let i = 0; const draw = () => { const [t, b] = slides[i % slides.length]; document.getElementById('s').innerHTML = '<h1 style="font-size:54px;margin:0 0 28px">' + t + '</h1>' + b.map(x => '<p style="font-size:34px;margin:12px 0">• ' + x + '</p>').join(''); document.getElementById('n').textContent = 'Slide ' + (i % slides.length + 1) + ' / ' + slides.length; i++; };
  draw(); setInterval(draw, 6000); }"""
SHARE_JS = """async (v) => { const r = new LivekitClient.Room({ adaptiveStream: true, dynacast: true }); await r.connect(v.url, v.token); window._r = r;
  await r.localParticipant.setScreenShareEnabled(true); return [...r.localParticipant.trackPublications.values()].map(t => t.source); }"""


def main():
    arg_id = int(sys.argv[1]) if len(sys.argv) > 1 else None
    with SessionLocal() as db:
        q = db.query(Meeting).filter(Meeting.status == "live")
        mt = db.get(Meeting, arg_id) if arg_id else (q.filter(~Meeting.title.like("DEMO:%")).order_by(Meeting.id.desc()).first() or q.order_by(Meeting.id.desc()).first())
        if not mt or mt.status != "live":
            raise SystemExit("No live meeting found. Start a meeting first (you as the host), then run this again.")
        host = db.get(User, mt.host_id)
        host_token = create_token(host.id, host.role, host.token_version)       # act as the host, so the presenter may speak (class meetings)
        have = {m.user_id: m for m in db.query(MeetingMember).filter(MeetingMember.meeting_id == mt.id)}
        pres = next((u for u in db.query(User).filter(User.role == "student", User.email.like("%@campus365.demo")).order_by(User.id)
                     if u.email != "student@campus365.demo" and u.id in have and have[u.id].state != "removed"), None)
        if not pres:
            raise SystemExit("No demo student is invited to this meeting.")
        mm = have[pres.id]
        mm.state = "admitted"                                                    # the presenter walks in; you do not have to admit them
        db.commit()
        mid, title, pid, pname, pemail, mode = mt.id, mt.title, pres.id, pres.name, pres.email, mt.mode
    print(f"Meeting {mid} '{title}': {pname} will share a slide deck.", flush=True)
    tok = login(pemail)
    if mode == "class":
        call("POST", f"/api/meetings/{mid}/join", tok)                           # becomes a member of the call
        call("POST", f"/api/meetings/{mid}/speaker/{pid}", host_token, body={"on": True})
    joined = call("POST", f"/api/meetings/{mid}/join", tok)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--auto-accept-this-tab-capture",
                                                                       "--auto-select-tab-capture-source-by-title=DemoSlides", "--enable-features=PreferCurrentTab"])
        pg = b.new_context(viewport={"width": 1280, "height": 720}, permissions=["camera", "microphone"]).new_page()
        pg.goto("http://localhost:8000"); pg.wait_for_function("window.LivekitClient"); pg.evaluate(PAGE_JS, SLIDES)
        print("  sharing:", pg.evaluate(SHARE_JS, {"url": joined["url"], "token": joined["token"]}), flush=True)
        print(f"  {pname} is presenting. Look for the big 'is presenting' tile. Ctrl+C stops it.", flush=True)
        try:
            while True:
                time.sleep(5)
        except KeyboardInterrupt:
            pass
        b.close()


if __name__ == "__main__":
    main()
