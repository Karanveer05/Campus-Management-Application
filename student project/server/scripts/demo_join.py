"""Demo students JOIN YOUR live meeting (no waiting room), so the call has people in it.

Run (app + meeting server running, and you are the host inside a live meeting):   python -m scripts.demo_join [meeting id] [how many]
The first student also turns on a (fake) camera and microphone so you see a video tile; one raises a hand; a few say hello in chat.
Leave it running; press Ctrl+C to make them leave. Uses the demo students (password Demo@1234)."""
import os
import sys
import time

os.environ.setdefault("JWT_SECRET", "campus365-local-" + "x" * 30)             # must match the running server so the host token we mint is accepted

from concurrent.futures import ThreadPoolExecutor

from playwright.sync_api import sync_playwright

from app.database import SessionLocal
from app.models import Meeting, MeetingMember, User
from app.security import create_token
from scripts.demo_meeting import CONNECT_JS, call, login, say


def start_browser():
    p = sync_playwright().start()
    b = p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
    pg = b.new_context(permissions=["camera", "microphone"]).new_page()
    pg.goto("http://localhost:8000")
    pg.wait_for_function("window.LivekitClient")
    return p, b, pg


def main():
    arg_id = int(sys.argv[1]) if len(sys.argv) > 1 else None
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    with SessionLocal() as db:
        q = db.query(Meeting).filter(Meeting.status == "live")
        mt = db.get(Meeting, arg_id) if arg_id else (q.filter(~Meeting.title.like("DEMO:%")).order_by(Meeting.id.desc()).first() or q.order_by(Meeting.id.desc()).first())
        if not mt or mt.status != "live":
            raise SystemExit("No live meeting found. Start a meeting first (you as the host), then run this again.")
        host = db.get(User, mt.host_id)
        host_token = create_token(host.id, host.role, host.token_version)       # act as the host so the first student may speak (class meetings)
        have = {m.user_id: m for m in db.query(MeetingMember).filter(MeetingMember.meeting_id == mt.id)}
        pool = [u for u in db.query(User).filter(User.role == "student", User.email.like("%@campus365.demo")).order_by(User.id)
                if u.email != "student@campus365.demo" and (u.id not in have or have[u.id].state != "removed")][:count]
        for u in pool:                                                          # invited and let in, so no waiting room stops them
            if u.id in have:
                have[u.id].state = "admitted"
            else:
                db.add(MeetingMember(meeting_id=mt.id, user_id=u.id, role="guest", state="admitted"))
        db.commit()
        mid, title, mode, host_name = mt.id, mt.title, mt.mode, host.name
        bots = [(u.id, u.name, u.email) for u in pool]
    if not bots:
        raise SystemExit("No demo students are available.")
    print(f"Meeting {mid} '{title}' (host {host_name}): {len(bots)} demo students are joining...", flush=True)
    t0 = time.time()

    def prepare(i):                                                              # one student: sign in, join, (first one may speak), get the final ticket
        uid, name, email = bots[i]
        tok = login(email)
        call("POST", f"/api/meetings/{mid}/join", tok)
        if i == 0 and mode == "class":
            call("POST", f"/api/meetings/{mid}/speaker/{uid}", host_token, body={"on": True})
        return tok, call("POST", f"/api/meetings/{mid}/join", tok)

    with ThreadPoolExecutor(max_workers=len(bots)) as pool_ex:                  # every student at the same time
        futures = [pool_ex.submit(prepare, i) for i in range(len(bots))]
        p, b, pg = start_browser()                                              # Chrome starts meanwhile (it must live in this thread)
        results = [f.result() for f in futures]
    tokens = {bots[i][0]: results[i][0] for i in range(len(bots))}
    joins = [{"name": bots[i][1], "url": results[i][1]["url"], "token": results[i][1]["token"], "publish": i == 0} for i in range(len(bots))]
    print(f"  tickets ready in {time.time() - t0:.1f} s", flush=True)
    if True:
        print("  connected:", pg.evaluate(CONNECT_JS, joins), flush=True)
        time.sleep(2)
        if len(bots) > 2:
            call("POST", f"/api/meetings/{mid}/hand", tokens[bots[2][0]], body={"up": True})
        greetings = ["Good morning sir.", "Good morning, ma'am.", "Present sir.", "Hello everyone.", "Can everyone hear me?"]
        for k, (uid, name, _) in enumerate(bots[1:5]):
            try:
                say(mid, tokens[uid], greetings[k % len(greetings)])
            except SystemExit:
                pass                                                              # chat may be switched off for guests
        print(f"\n DONE. {len(bots)} students are in the call now. Press Ctrl+C to make them leave.", flush=True)
        try:
            while True:
                time.sleep(10)
        except KeyboardInterrupt:
            pass
        for uid, _, _ in bots:
            try:
                call("POST", f"/api/meetings/{mid}/leave", tokens[uid])
            except SystemExit:
                pass
        b.close()
        p.stop()


if __name__ == "__main__":
    main()
