"""Demo students ask to join YOUR live meeting, one after another, so you can see the waiting room fill up.

Run (app + meeting server running, and you are the host inside a live meeting):   python -m scripts.demo_waiting [meeting id] [how many]
Admit or Deny them from the hourglass (Waiting room) button. Admitted ones appear in the call; denied ones stay out.
Leave it running; press Ctrl+C to stop. Uses the demo students (password Demo@1234)."""
import sys
import time

from playwright.sync_api import sync_playwright

from app.database import SessionLocal
from app.models import Meeting, MeetingMember, User
from scripts.demo_meeting import CONNECT_JS, call, login, say


def main():
    arg_id = int(sys.argv[1]) if len(sys.argv) > 1 else None
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    with SessionLocal() as db:
        q = db.query(Meeting).filter(Meeting.status == "live")
        mt = db.get(Meeting, arg_id) if arg_id else (q.filter(~Meeting.title.like("DEMO:%")).order_by(Meeting.id.desc()).first() or q.order_by(Meeting.id.desc()).first())
        if not mt or mt.status != "live":
            raise SystemExit("No live meeting found. Start a meeting first (you as the host), then run this again.")
        host = db.get(User, mt.host_id)
        mt.lobby = True                                                  # people must ask to join, otherwise there is nothing to see
        have = {m.user_id: m for m in db.query(MeetingMember).filter(MeetingMember.meeting_id == mt.id)}
        pool = [u for u in db.query(User).filter(User.role == "student", User.email.like("%@campus365.demo")).order_by(User.id)
                if u.email != "student@campus365.demo" and (u.id not in have or have[u.id].state in ("invited", "denied"))][:count]
        for u in pool:                                                   # make sure they are invited, and reset an old answer
            if u.id in have:
                have[u.id].state, have[u.id].hand, have[u.id].speaker = "invited", False, False
            else:
                db.add(MeetingMember(meeting_id=mt.id, user_id=u.id, role="guest", state="invited"))
        db.commit()
        mid, title, host_name = mt.id, mt.title, host.name
        bots = [(u.id, u.name, u.email) for u in pool]
    if not bots:
        raise SystemExit("No demo students are free to use for this meeting.")
    print(f"Meeting {mid} '{title}' (host {host_name}). {len(bots)} demo students will ask to join, one every 8 seconds.", flush=True)
    tokens = {uid: login(email) for uid, _, email in bots}
    state = {uid: "idle" for uid, _, _ in bots}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
        pg = b.new_page(); pg.goto("http://localhost:8000"); pg.wait_for_function("window.LivekitClient")
        last_ask, idx = 0.0, 0
        try:
            while True:
                now = time.time()
                if idx < len(bots) and now - last_ask >= 8:
                    uid, name, _ = bots[idx]
                    r = call("POST", f"/api/meetings/{mid}/join", tokens[uid])
                    state[uid] = r["state"]
                    print(f"  {name} is asking to join ({r['state']})", flush=True)
                    idx, last_ask = idx + 1, now
                for uid, name, _ in bots:
                    if state[uid] != "waiting":
                        continue
                    r = call("POST", f"/api/meetings/{mid}/join", tokens[uid])
                    if r["state"] == "ready":
                        state[uid] = "in"
                        pg.evaluate(CONNECT_JS, [{"name": name, "url": r["url"], "token": r["token"], "publish": False}])
                        say(mid, tokens[uid], "Thank you for letting me in, sir.")
                        print(f"  {name} was admitted and joined", flush=True)
                    elif r["state"] == "denied":
                        state[uid] = "denied"
                        print(f"  {name} was denied", flush=True)
                time.sleep(3)
        except (KeyboardInterrupt, SystemExit):
            pass
        b.close()


if __name__ == "__main__":
    main()
