"""Make "Campus365_Workflows.pdf": how Campus works, every main workflow as a flowchart, and how the parts depend on and link to each other.

    cd server
    python -m scripts.workflow_pdf          (needs Microsoft Edge; uses playwright to print)

The charts are drawn as SVG here, so the PDF stays sharp at any zoom. Update the text below when a workflow changes, then run this again."""
import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Campus365_Workflows.pdf"

# role colours: stroke, fill
C = {"owner": ("#7C3AED", "#F3EEFF"), "hod": ("#C2410C", "#FFF1E6"), "mentor": ("#0F766E", "#E6F7F5"), "teacher": ("#15803D", "#EAF7EE"), "student": ("#1D4ED8", "#EAF0FE"),
     "system": ("#475569", "#F1F5F9"), "decision": ("#B45309", "#FFF8E1"), "good": ("#15803D", "#DCFCE7"), "bad": ("#B91C1C", "#FEE2E2"), "ext": ("#BE185D", "#FDEBF3"), "data": ("#0E7490", "#E0F6FA")}


class Svg:
    """A tiny flowchart drawer: boxes, diamonds, arrows with labels."""

    def __init__(self, w, h):
        self.w, self.h, self.parts, self.nodes = w, h, [], {}

    def box(self, key, x, y, w, h, title, sub="", kind="system", round_=8):
        s, f = C[kind]
        self.nodes[key] = (x, y, w, h)
        lines = [title] + ([sub] if isinstance(sub, str) and sub else list(sub) if sub else [])
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{round_}" fill="{f}" stroke="{s}" stroke-width="1.6"/>')
        total = 14 + 12 * (len(lines) - 1)
        ty = y + h / 2 - total / 2 + 11
        self.parts.append(f'<text x="{x + w / 2}" y="{ty}" text-anchor="middle" class="t" fill="{s}">{html.escape(title)}</text>')
        for i, line in enumerate(lines[1:], 1):
            self.parts.append(f'<text x="{x + w / 2}" y="{ty + 2 + 12 * i}" text-anchor="middle" class="s">{html.escape(line)}</text>')
        return self

    def diamond(self, key, cx, cy, w, h, text, kind="decision"):
        s, f = C[kind]
        self.nodes[key] = (cx - w / 2, cy - h / 2, w, h)
        self.parts.append(f'<polygon points="{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}" fill="{f}" stroke="{s}" stroke-width="1.6"/>')
        lines = text.split("\n")
        for i, line in enumerate(lines):
            self.parts.append(f'<text x="{cx}" y="{cy + 4 + 12 * (i - (len(lines) - 1) / 2)}" text-anchor="middle" class="d">{html.escape(line)}</text>')
        return self

    def pt(self, key, side):
        x, y, w, h = self.nodes[key]
        return {"t": (x + w / 2, y), "b": (x + w / 2, y + h), "l": (x, y + h / 2), "r": (x + w, y + h / 2)}[side]

    def arrow(self, a, b, label="", sides="bt", dashed=False, color="#334155", via=None, lpos=0.5, ldx=0, ldy=0):
        (x1, y1), (x2, y2) = self.pt(a, sides[0]), self.pt(b, sides[1])
        if via == "h":                                                   # out sideways, then down/up
            pts = [(x1, y1), (x2, y1), (x2, y2)]
        elif via == "v":
            pts = [(x1, y1), (x1, y2), (x2, y2)]
        elif via == "z" and abs(x1 - x2) > 1:                            # down, across, down
            my = (y1 + y2) / 2
            pts = [(x1, y1), (x1, my), (x2, my), (x2, y2)]
        elif isinstance(via, list):
            pts = [(x1, y1)] + via + [(x2, y2)]
        else:
            pts = [(x1, y1), (x2, y2)]
        d = "M" + " L".join(f"{x},{y}" for x, y in pts)
        dash = 'stroke-dasharray="5 4"' if dashed else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.5" {dash} marker-end="url(#ah)"/>')
        if label:
            seg = max(range(len(pts) - 1), key=lambda i: abs(pts[i + 1][0] - pts[i][0]) + abs(pts[i + 1][1] - pts[i][1]))
            (ax, ay), (bx, by) = pts[seg], pts[seg + 1]
            lx, ly = ax + (bx - ax) * lpos + ldx, ay + (by - ay) * lpos + ldy
            wtxt = 6.2 * len(label) + 10
            self.parts.append(f'<rect x="{lx - wtxt / 2}" y="{ly - 9}" width="{wtxt}" height="15" rx="3" fill="#fff" stroke="#E2E8F0"/>'
                              f'<text x="{lx}" y="{ly + 2}" text-anchor="middle" class="l">{html.escape(label)}</text>')
        return self

    def note(self, x, y, text, color="#64748B", size=10.5, anchor="start"):
        self.parts.append(f'<text x="{x}" y="{y}" class="n" fill="{color}" font-size="{size}" text-anchor="{anchor}">{html.escape(text)}</text>')
        return self

    def band(self, x, y, w, h, label, color="#94A3B8"):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="none" stroke="{color}" stroke-dasharray="6 5"/>'
                          f'<text x="{x + 10}" y="{y + 15}" class="n" fill="{color}" font-size="10.5" font-weight="700">{html.escape(label)}</text>')
        return self

    def render(self):
        return (f'<svg viewBox="0 0 {self.w} {self.h}" width="100%" xmlns="http://www.w3.org/2000/svg"><defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                f'<path d="M0,0 L10,5 L0,10 z" fill="#334155"/></marker></defs>' + "".join(self.parts) + "</svg>")


# ---------------------------------------------------------------------------------- the charts
def chart_system():
    s = Svg(700, 470)
    s.band(5, 5, 690, 92, "Browser / phone app (one sign-in per tab)", "#1D4ED8")
    for i, (k, t, sub, kind) in enumerate((("st", "Student app", "21 pages", "student"), ("tc", "Teacher / Mentor", "22 pages", "teacher"), ("hd", "HOD", "+6 department pages", "hod"),
                                           ("ow", "Owner", "13 pages", "owner"))):
        s.box(k, 20 + i * 170, 30, 150, 52, t, sub, kind)
    s.box("api", 150, 135, 400, 60, "Campus server (FastAPI)", "397 API endpoints · role and ownership checked on every request", "system")
    for k in ("st", "tc", "hd", "ow"):
        s.arrow(k, "api", "", "bt", via="z")
    s.box("db", 20, 245, 150, 56, "Database", "campus.db (SQLite)", "data")
    s.box("up", 190, 245, 150, 56, "Uploaded files", "server/uploads (checked)", "data")
    s.box("bk", 360, 245, 150, 56, "Backups", "nightly + by hand", "data")
    s.box("jobs", 530, 245, 155, 56, "Background jobs", ("2 am: college timetables", "every min: reminders"), "system")
    for k in ("db", "up", "bk", "jobs"):
        s.arrow("api", k, "", "bt", via="z")
    s.band(5, 340, 690, 122, "Outside services the server talks to", "#BE185D")
    s.box("web", 20, 368, 150, 60, "College website", ("GNDEC dept timetables", "and syllabus PDFs"), "ext")
    s.box("lk", 190, 368, 150, 60, "LiveKit server", ("video meetings", "(join tokens)"), "ext")
    s.box("mail", 360, 368, 150, 60, "Email / SMS", ("codes, reset", "(outbox in testing)"), "ext")
    s.box("pwa", 530, 368, 155, 60, "Phone install (PWA)", ("icon, full screen,", "offline page"), "ext")
    s.note(350, 452, "The background jobs read the college website; meetings, codes and the phone install go through the server.", "#9D174D", 10, "middle")
    return s.render()


def chart_hierarchy():
    s = Svg(700, 405)
    s.box("o", 260, 10, 180, 54, "Owner (one per college)", "registers the college", "owner")
    s.box("d", 260, 105, 180, 54, "Departments", "CSE, IT, ECE, EE, ME, CE…", "system")
    s.box("h", 260, 200, 180, 54, "HOD (one per department)", "also a teacher / mentor", "hod")
    s.box("t", 60, 300, 170, 54, "Teachers", "staff ID like CSE-004", "teacher")
    s.box("m", 265, 300, 170, 54, "Mentors", "teachers with mentees", "mentor")
    s.box("s", 470, 300, 170, 54, "Students", "sign up themselves", "student")
    s.arrow("o", "d", "creates / renames", "bt")
    s.arrow("d", "h", "owner appoints", "bt")
    s.arrow("o", "t", "", "lt", via=[(145, 37)])
    s.note(20, 150, "staff list upload →", "#7C3AED", 10).note(20, 163, "staff IDs + temporary", "#7C3AED", 10).note(20, 176, "passwords", "#7C3AED", 10)
    s.arrow("h", "m", "assigns mentees", "bt")
    s.arrow("m", "s", "", "rl")
    s.note(452, 292, "mentees", "#0F766E", 10, "middle")
    s.arrow("t", "m", "", "rl")
    s.note(248, 292, "becomes", "#15803D", 10, "middle")
    s.note(555, 368, "join with their class's college timetable", "#1D4ED8", 10, "middle")
    s.note(350, 395, "A person has one role. A HOD heads one department and is a teacher of it. Mentors and mentees are always in the same department.", "#475569", 10.5, "middle")
    return s.render()


def chart_setup():
    s = Svg(700, 520)
    steps = [("1", "Register the college and its owner", "setup_owner.bat (refuses a second owner)", "owner"),
             ("2", "Departments", "starter list; code fixed, name editable", "owner"),
             ("3", "Upload the staff list (Excel / CSV / PDF)", "preview → apply: staff IDs, temporary passwords, staff Excel", "owner"),
             ("4", "Appoint a HOD for each department", "from the list, or a HOD list upload", "owner"),
             ("5", "Staff sign in and choose their own password", "staff ID or email · forced first password change", "teacher"),
             ("6", "Students sign up", "class picked from the real timetable → timetable + syllabus loaded", "student"),
             ("7", "HOD gives mentees to mentors", "or a teacher builds a mentee group", "hod"),
             ("8", "Everything is ready", "leave, notices, homework, forms, chat, reports…", "good")]
    for i, (n, t, sub, kind) in enumerate(steps):
        y = 8 + i * 63
        s.box(f"s{i}", 90, y, 360, 50, f"{n}. {t}", sub, kind)
        if i:
            s.arrow(f"s{i - 1}", f"s{i}", "", "bt")
    side = [(2, "Without step 3 there is nobody to make HOD"), (3, "No HOD → the mentor's answer is final,"), (3, "  and the owner decides department changes"),
            (5, "A student can sign up before mentors exist"), (6, "No mentor → the student cannot ask for leave yet"), (6, "  (the dashboard and HOD list show who has none)")]
    for i, (row, text) in enumerate(side):
        s.note(468, 8 + row * 63 + 22 + (14 if text.startswith("  ") else 0), text.strip(), "#B45309" if "No" in text or "Without" in text else "#475569", 10.5)
    return s.render()


def chart_signin():
    s = Svg(700, 560)
    s.box("a", 260, 5, 180, 44, "Sign-in page", "pick Student / Teacher / Owner tab", "system")
    s.box("b", 260, 75, 180, 44, "Email or staff ID + password", "(an old staff ID still works)", "system")
    s.diamond("c", 350, 168, 210, 62, "5 wrong passwords\nin 10 minutes?")
    s.box("c2", 500, 145, 185, 46, "Paused 10 minutes", "\"Too many wrong passwords\"", "bad")
    s.diamond("d", 350, 255, 210, 62, "Password right?")
    s.box("d2", 500, 232, 185, 46, "\"Incorrect email or password\"", "counted towards the pause", "bad")
    s.diamond("e", 350, 342, 210, 62, "Two-step sign-in on?")
    s.box("e2", 500, 319, 185, 46, "Code by email / SMS", "type it to continue", "system")
    s.diamond("f", 350, 429, 210, 62, "Temporary password?")
    s.box("f2", 500, 406, 185, 46, "Choose your own password", "cannot skip", "system")
    s.box("g", 240, 495, 220, 56, "Signed in (this tab only)", "panel for the role · page kept in the address", "good")
    s.arrow("a", "b").arrow("b", "c").arrow("c", "c2", "yes", "rl").arrow("c", "d", "no").arrow("d", "d2", "no", "rl").arrow("d", "e", "yes")
    s.arrow("e", "e2", "yes", "rl").arrow("e", "f", "no").arrow("e2", "f", "", "bt", via=[(592, 390), (420, 390)])
    s.arrow("f", "f2", "yes", "rl").arrow("f", "g", "no").arrow("f2", "g", "", "bt", via=[(592, 475), (440, 475)])
    s.box("w", 10, 300, 200, 110, "While signed in", ("every 15 s: who am I now?", "role changed → menu rebuilt", "suspended / signed out →", "back to the sign-in page", "Logout → only this tab"), "system")
    s.box("r", 10, 150, 200, 92, "Forgot password", ("code by email or SMS", "→ new password", "→ signed out everywhere", "(also: Sign out other devices)"), "system")
    s.arrow("g", "w", "", "lb", via=[(110, 523)])
    return s.render()


def chart_leave():
    s = Svg(700, 640)
    s.box("a", 230, 5, 240, 52, "Student applies for leave", ("type, dates, reason", "+ documents (certificate, photo…)"), "student")
    s.diamond("b", 350, 100, 190, 54, "Has a mentor?")
    s.box("b2", 520, 80, 170, 42, "Refused", "\"no mentor teacher yet\"", "bad")
    s.box("c", 230, 145, 240, 46, "Mentor's Leaves page: pending", "student can cancel or add files", "mentor")
    s.diamond("d", 350, 240, 190, 56, "Mentor's answer")
    s.box("d2", 520, 218, 170, 44, "Declined", "student told + note", "bad")
    s.diamond("e", 350, 330, 230, 60, "Medical, or 3+ days,\nand no document?")
    s.box("e2", 520, 308, 170, 46, "Cannot approve yet", "\"Document needed\"", "bad")
    s.diamond("f", 350, 425, 250, 62, "More than 2 days\nand the department has a HOD?")
    s.box("f2", 520, 400, 170, 48, "Approved by the mentor", "final · student told", "good")
    s.box("g", 230, 480, 240, 46, "Verified → HOD's Leave Approvals", "mentor's note kept", "hod")
    s.box("h", 230, 565, 240, 50, "HOD approves or declines", ("can attach a file", "(e.g. signed approval)"), "hod")
    s.box("x", 10, 230, 175, 82, "Mentor too slow", ("pending more than 3 days", "→ the HOD may answer", "it directly"), "hod")
    s.box("y", 520, 565, 170, 50, "Student and mentor told", "files: student, mentor, HOD, owner", "good")
    s.arrow("a", "b").arrow("b", "b2", "no", "rl").arrow("b", "c", "yes").arrow("c", "d").arrow("d", "d2", "decline", "rl").arrow("d", "e", "approve")
    s.arrow("e", "e2", "yes", "rl").arrow("e", "f", "no").arrow("f", "f2", "no", "rl").arrow("f", "g", "yes").arrow("g", "h").arrow("h", "y", "", "rl")
    s.arrow("c", "x", "", "lt", dashed=True, via=[(97, 168)])
    s.arrow("x", "h", "", "bl", dashed=True, via=[(97, 590)])
    s.note(350, 635, "Numbers are the college rules (Owner → College rules): mentor alone up to 2 days, document from 3 days or medical, escalate after 3 days.", "#475569", 10, "middle")
    return s.render()


def chart_deptchange():
    s = Svg(700, 520)
    s.box("a", 20, 5, 200, 52, "Student asks", "My Profile → Change of department", "student")
    s.box("a2", 250, 5, 200, 52, "Current HOD sends them", "Students table → Move dept", "hod")
    s.box("a3", 480, 5, 200, 52, "New HOD brings them in", "search + their new class", "hod")
    s.box("b", 210, 100, 280, 46, "One open request per student", "reason recorded · audit log", "system")
    for k in ("a", "a2", "a3"):
        s.arrow(k, "b", "", "bt", via="z")
    s.box("c", 40, 190, 260, 56, "Old department's HOD", ("Release  or  Refuse (with reason)", "starter's own side is answered already"), "hod")
    s.box("c2", 400, 190, 260, 56, "New department's HOD", ("Accept (year, section, roll, mentor)", "or Refuse (with reason)"), "hod")
    s.arrow("b", "c", "", "bt", via="z").arrow("b", "c2", "", "bt", via="z")
    s.diamond("d", 350, 310, 300, 64, "Both yes?  (a department with\nno HOD counts as \"owner decides\")")
    s.arrow("c", "d", "", "bl", via=[(170, 310)]).arrow("c2", "d", "", "br", via=[(530, 310)])
    s.box("e", 20, 400, 300, 104, "The student moves", ("department, year, section, roll number", "old mentor link removed; new mentor if given", "open leaves go to the new mentor (or close)", "college timetable rebuilt · both HODs + owner told"), "good")
    s.box("f", 380, 400, 300, 104, "Owner decides (final)", ("Approve: gives the class if nobody did", "Refuse: reason shown to the student", "and both HODs"), "owner")
    s.arrow("d", "e", "yes", "bt", via="z").arrow("d", "f", "no / a refusal", "bt", via="z")
    s.arrow("f", "e", "approve", "lr")
    return s.render()


def chart_roles():
    s = Svg(700, 500)
    s.box("o", 40, 10, 280, 66, "Owner: Departments & HODs", ("appoint / replace / remove HOD", "suspend or move staff"), "owner")
    s.box("h", 380, 10, 280, 66, "HOD: Teachers & Mentors", ("assign or remove mentees", "(search by name, roll, CRN)"), "hod")
    s.box("r", 200, 120, 300, 60, "Server records the change", ("audit log + notification to the person", "powers checked on every request"), "system")
    s.arrow("o", "r", "", "bt", via="z").arrow("h", "r", "", "bt", via="z")
    s.box("a", 10, 230, 215, 96, "Old HOD", ("HOD pages refused at once (403)", "menu + Department tab gone", "within 15 s, message shown", "keeps teacher / mentor pages"), "hod")
    s.box("b", 243, 230, 215, 96, "New HOD", ("Department menu + dashboard", "College Documents (admin)", "leave approvals, dept changes", "within 15 s, no sign-out"), "hod")
    s.box("c", 476, 230, 214, 96, "Mentees given / taken", ("Mentor tab appears / goes", "\"Assigned by HOD\" group", "leaves of moved students follow"), "mentor")
    for k in ("a", "b", "c"):
        s.arrow("r", k, "", "bt", via="z")
    s.box("d", 10, 360, 330, 74, "Moved to another department", ("new staff ID of that department (ECE-005)", "old ID (CSE-002) still signs in · told by notification"), "teacher")
    s.box("e", 360, 360, 330, 74, "Suspended", ("signed out everywhere (open tabs end within 15 s)", "stops being HOD · cannot sign in until reactivated"), "bad")
    s.note(350, 462, "How the open app knows: every tab asks the server \"who am I now?\" every 15 seconds and whenever a page is refused,", "#475569", 10.5, "middle")
    s.note(350, 479, "then rebuilds the menu and moves the person off any page they lost.", "#475569", 10.5, "middle")
    return s.render()


def chart_notices():
    s = Svg(700, 470)
    s.box("o", 10, 10, 210, 66, "Owner notice", ("all staff / HODs / teachers,", "chosen departments · files, links"), "owner")
    s.box("h", 245, 10, 210, 66, "HOD notice", ("teachers / students / both", "students by year + section · files"), "hod")
    s.box("t", 480, 10, 210, 66, "Teacher announcement", ("students by branch, year,", "section, names, roll numbers"), "teacher")
    s.box("sn", 70, 150, 240, 56, "Staff Notices (teachers)", "\"I have read this\" when asked", "teacher")
    s.box("nb", 390, 150, 240, 56, "Notice Board (students)", "files to download · New badge", "student")
    s.arrow("o", "sn", "", "bt", via="z").arrow("h", "sn", "", "bt", via="z").arrow("h", "nb", "", "bt", via="z").arrow("t", "nb", "", "bt", via="z")
    s.box("bell", 230, 245, 240, 44, "Notification bell (every role)", "tap → opens the right page", "system")
    s.arrow("sn", "bell", "", "bl", via=[(190, 267)]).arrow("nb", "bell", "", "br", via=[(510, 267)])
    s.box("seen", 200, 330, 300, 70, "\"Who has seen it\" (the sender)", ("Not seen / Seen / Confirmed, with times", "search · copy the names of those not seen"), "good")
    s.arrow("bell", "seen", "opening = seen", "bt")
    s.note(350, 430, "Chat (direct chats need accepting; groups, files, voice, pins) and Meetings (LiveKit) are separate channels; both also ring the bell.", "#475569", 10.5, "middle")
    return s.render()


def chart_academic():
    s = Svg(700, 560)
    s.box("web", 10, 10, 200, 56, "College website", ("FET timetable files,", "syllabus PDFs (nightly 2 am)"), "ext")
    s.box("up", 245, 10, 210, 56, "Timetable upload", ("photo / PDF / Word / Excel", "read with OCR, checked by you"), "teacher")
    s.box("tt", 160, 115, 380, 50, "Class timetable", "per student (year, section, batch) and per teacher", "data")
    s.arrow("web", "tt", "", "bt", via="z").arrow("up", "tt", "", "bt", via="z")
    s.box("syl", 500, 10, 190, 56, "Syllabus", ("courses matched to the", "timetable's short names"), "data")
    s.arrow("tt", "syl", "subjects", "rb", via=[(595, 140)])
    for i, (k, t, sub, kind) in enumerate((("att", "Attendance", ("mark by class, or import", "an Excel sheet"), "teacher"), ("ex", "Exams & marks", ("MST, results,", "absent / pass"), "teacher"),
                                          ("hw", "Homework", ("files, due date,", "submissions"), "teacher"), ("fm", "Forms & quizzes", ("5 types, Excel / ZIP", "auto marking"), "teacher"))):
        s.box(k, 10 + i * 172, 230, 160, 60, t, sub, kind)
        s.arrow("tt", k, "", "bt", via="z")
    s.box("sd", 10, 360, 330, 64, "Student dashboard & pages", ("today's classes, attendance %, homework due,", "marks, compulsory forms in To-Do"), "student")
    s.box("hd", 360, 360, 330, 64, "HOD dashboard, owner reports", ("class attendance & pass rate, below 75 %,", "leave by month, mentor load"), "hod")
    for k in ("att", "ex", "hw", "fm"):
        s.arrow(k, "sd", "", "bt", via="z")
    for k in ("att", "ex"):
        s.arrow(k, "hd", "", "bt", via="z", color="#C2410C")
    s.box("lp", 10, 470, 330, 56, "Lesson plans", "topics done → syllabus progress for students", "teacher")
    s.box("pl", 360, 470, 330, 56, "Self study & Gym planner", "fit around classes (free time from the timetable)", "student")
    s.arrow("tt", "pl", "", "rr", via=[(696, 140), (696, 498)])
    return s.render()


def chart_forms():
    s = Svg(700, 520)
    kinds = [("📝 Form", "answers & files"), ("🧠 Quiz", "marks · timer"), ("⭐ Feedback", "ratings · anonymous"), ("📤 Submission", "files · ZIP"), ("📊 Survey", "results to students")]
    for i, (t, sub) in enumerate(kinds):
        s.box(f"k{i}", 10 + i * 137, 5, 127, 46, t, sub, "teacher")
    s.box("b", 200, 95, 300, 46, "Builder: starter questions for the type", "10 question kinds · draft until sent", "teacher")
    for i in range(5):
        s.arrow(f"k{i}", "b", "", "bt", via="z")
    s.box("c", 200, 180, 300, 46, "Send to students (filters, live count)", "compulsory → To-Do + reminders 1 day / 1 hour", "teacher")
    s.box("d", 200, 265, 300, 46, "Student fills it", "draft saved · timer for a quiz · file uploads", "student")
    s.box("e", 200, 350, 300, 46, "Submitted", "quiz: marked automatically where possible", "student")
    s.arrow("b", "c").arrow("c", "d").arrow("d", "e")
    s.box("f", 10, 440, 215, 66, "Teacher: Responses", ("who submitted, filters, marks", "anonymous feedback: no answers per name"), "teacher")
    s.box("g", 243, 440, 215, 66, "Statistics / Results", ("counts and averages per question", "survey: shown to students too"), "data")
    s.box("h", 476, 440, 214, 66, "Downloads", ("Excel: student details + answers", "ZIP: a folder of files per student"), "data")
    for k in ("f", "g", "h"):
        s.arrow("e", k, "", "bt", via="z")
    return s.render()


def chart_data():
    s = Svg(700, 560)
    s.box("u", 260, 8, 180, 46, "users", "role · token version · active", "data")
    s.box("sp", 40, 90, 170, 42, "student_profiles", "branch, year, section, roll", "student")
    s.box("tp", 490, 90, 170, 42, "teacher_profiles", "staff ID (+old IDs), dept", "teacher")
    s.box("dp", 490, 170, 170, 42, "departments", "code · hod_user_id", "owner")
    s.box("ms", 265, 170, 170, 42, "mentor_students", "student → mentor, group", "mentor")
    s.arrow("u", "sp", "", "bt", via="z").arrow("u", "tp", "", "bt", via="z").arrow("tp", "dp", "HOD", "bt").arrow("sp", "ms", "", "rl", via=[(225, 111), (225, 191)]).arrow("tp", "ms", "mentor", "lr", via=[(470, 111), (470, 191)])
    rows = [("leave_requests → leave_files", "student, mentor, status, documents", "mentor"), ("dept_change_requests", "from/to dept, answers, new class", "hod"),
            ("staff_notices → recipients, files", "read / confirmed per teacher", "owner"), ("announcements → recipients, files", "read per student", "teacher"),
            ("forms → questions → responses → files", "kind, anonymous, marks", "teacher"), ("assignments → recipients → submissions", "files, marks", "teacher"),
            ("exams → results · attendance_records", "per student per subject", "teacher"), ("timetable_entries · user_syllabi", "per person, from college data", "data"),
            ("conversations → members → messages", "files, voice, pins, reactions", "system"), ("audit_log · notifications · revoked_sessions", "who did what · bell · Logout per tab", "system")]
    for i, (t, sub, kind) in enumerate(rows):
        col, row = i % 2, i // 2
        s.box(f"r{i}", 20 + col * 340, 255 + row * 58, 320, 46, t, sub, kind)
    s.note(350, 548, "Every row above points to users (who owns it / who it was sent to); deleting a person removes their private rows with them.", "#475569", 10.5, "middle")
    return s.render()


# ---------------------------------------------------------------------------------- the document
def table(head, rows, widths=None):
    th = "".join(f'<th style="width:{w}">{h}</th>' if w else f"<th>{h}</th>" for h, w in zip(head, widths or [None] * len(head)))
    return "<table><thead><tr>" + th + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>"


def steps(items):
    return '<ol class="steps">' + "".join(f"<li><b>{t}</b> {d}</li>" for t, d in items) + "</ol>"


def section(n, title, intro, chart, after=""):
    return f'<section><h2><span class="num">{n}</span>{title}</h2><p class="intro">{intro}</p><div class="chart">{chart}</div>{after}</section>'


LEGEND = "".join(f'<span class="lg" style="border-color:{C[k][0]};background:{C[k][1]};color:{C[k][0]}">{t}</span>' for k, t in
                 (("owner", "Owner"), ("hod", "HOD"), ("mentor", "Mentor"), ("teacher", "Teacher"), ("student", "Student"), ("system", "Server / system"), ("data", "Data"), ("ext", "Outside service"),
                  ("decision", "Decision"), ("good", "Done / allowed"), ("bad", "Refused / stopped")))

CSS = """
@page { size: A4; margin: 14mm 13mm 16mm; }
* { box-sizing: border-box; }
body { font-family: 'Segoe UI', Roboto, Arial, sans-serif; color: #1E293B; font-size: 10.5pt; line-height: 1.45; margin: 0; }
h1 { font-size: 26pt; color: #1E3A8A; margin: 0 0 4px; } h2 { font-size: 15pt; color: #1E3A8A; margin: 0 0 6px; border-bottom: 2px solid #3D5EE1; padding-bottom: 4px; }
h3 { font-size: 11.5pt; color: #1E3A8A; margin: 12px 0 4px; }
.num { display: inline-block; background: #3D5EE1; color: #fff; border-radius: 6px; padding: 0 8px; margin-right: 8px; font-size: 12pt; }
section { page-break-before: always; } section.first { page-break-before: auto; }
.intro { margin: 4px 0 8px; } .chart { border: 1px solid #E2E8F0; border-radius: 10px; padding: 8px; margin: 6px 0 10px; page-break-inside: avoid; }
svg .t { font-size: 12px; font-weight: 700; } svg .s { font-size: 10.5px; fill: #334155; } svg .d { font-size: 11px; font-weight: 600; fill: #78350F; } svg .l { font-size: 10px; fill: #334155; font-weight: 600; }
svg text { font-family: 'Segoe UI', Roboto, Arial, sans-serif; }
table { width: 100%; border-collapse: collapse; margin: 6px 0 10px; font-size: 9.5pt; page-break-inside: auto; } tr { page-break-inside: avoid; }
th { background: #1E3A8A; color: #fff; text-align: left; padding: 5px 7px; } td { border-bottom: 1px solid #E2E8F0; padding: 5px 7px; vertical-align: top; } tbody tr:nth-child(even) td { background: #F8FAFC; }
.steps { padding-left: 20px; margin: 6px 0; } .steps li { margin: 3px 0; }
.lg { display: inline-block; border: 1.5px solid; border-radius: 6px; padding: 1px 8px; margin: 2px 4px 2px 0; font-size: 9pt; font-weight: 700; }
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: center; }
.cover .tag { color: #3D5EE1; font-weight: 700; letter-spacing: .08em; } .cover p { font-size: 12pt; max-width: 150mm; }
.toc { columns: 2; font-size: 11pt; margin-top: 10mm; } .toc div { margin: 3px 0; }
.box { border: 1px solid #FCD34D; background: #FFFBEB; border-radius: 8px; padding: 8px 10px; margin: 8px 0; font-size: 9.8pt; }
.cards { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 8px; } .card { border: 1px solid #E2E8F0; border-radius: 8px; padding: 8px; font-size: 9.6pt; } .card b { color: #1E3A8A; }
"""

SECTIONS = [
    ("1", "The whole system", "Campus is one server and one web app. Every role uses the same app; what you see depends on who you are. The server checks the role and ownership on every request, "
     "so a page that is hidden in the menu is also refused if someone calls it directly.", chart_system,
     table(["Part", "What it does", "Depends on"], [
         ["Web / phone app", "The pages for each role; one sign-in per browser tab; Back / Forward between pages", "The server"],
         ["Server (FastAPI)", "All rules: who may see and change what; notifications; audit log", "Database, uploads folder"],
         ["Database (SQLite)", "Every person, class, leave, notice, form, mark… (one file: campus.db)", "Nightly backups protect it"],
         ["Background jobs", "2 am: read each department's timetable from the college website · every minute: gym and form reminders · nightly backup", "College website (for timetables)"],
         ["Outside services", "College website (timetables, syllabi), LiveKit (video), email / SMS (codes)", "Configured by the owner / admin"]], ["22%", "52%", "26%"])),
    ("2", "Roles and who creates whom", "The college has one owner. The owner sets up departments and staff and appoints one HOD per department. HODs give students to mentors. Students sign up themselves.", chart_hierarchy,
     table(["Role", "Main pages", "Can never"], [
         ["Owner", "Departments & HODs, staff list upload, staff, department changes, notices to staff, reports, audit log, college rules, backups", "Read students' chats; act as a HOD"],
         ["HOD", "Department dashboard, teachers & mentors, students & classes, leave approvals, department changes, notices & documents (plus everything a teacher has)", "See or change another department"],
         ["Mentor", "Mentor dashboard, mentees, leave requests of mentees (plus teacher pages)", "Answer leaves of students who are not their mentees"],
         ["Teacher", "Classes, timetable, homework, forms, exams, attendance, announcements, chat, meetings", "Change their own department or official details"],
         ["Student", "Dashboard, timetable, homework, forms, exams, attendance, leaves, notice board, chat, meetings, self study, gym, expenses, profile", "See another student's private data, marks or files"]], ["13%", "62%", "25%"])),
    ("3", "Setting up a college: the order things depend on", "Each step needs the one before it. The notes on the right say what happens if a step is missing; nothing breaks, but some features wait.", chart_setup, ""),
    ("4", "Signing in and staying signed in", "Sign-in works with an email or a staff ID. Each browser tab keeps its own sign-in, so different people can be signed in in different tabs. Logout ends only that tab.", chart_signin, ""),
    ("5", "Leave: student → mentor → HOD", "A leave always starts with the student's mentor. Short leaves end there; longer ones are verified by the mentor and decided by the HOD. Medical or long leaves need a document before anyone can approve them.", chart_leave,
     table(["College rule (Owner → College rules)", "Default", "Where it acts"], [
         ["Mentor may approve alone up to", "2 days", "Mentor's answer: approve (≤ 2 days) or verify (longer)"],
         ["Document needed from", "3 days, or any medical leave", "Approve is refused until the student adds a document"],
         ["Escalate to HOD after", "3 days unanswered", "HOD's Leave Approvals shows it as \"Mentor has not answered\""],
         ["No HOD in the department", "-", "The mentor's answer is final"]], ["42%", "22%", "36%"])),
    ("6", "Department change", "Three people can start it; both HODs must agree; any refusal, or a department with no HOD, sends it to the owner, whose answer is final.", chart_deptchange, ""),
    ("7", "When roles change", "Roles are never cached: the server checks them on every request, and every open app checks itself every 15 seconds. Nobody needs to sign out for a change to take effect.", chart_roles, ""),
    ("8", "Notices and who has seen them", "Three senders, two boards, one bell. Every notice remembers who opened it, and the sender can see the list.", chart_notices,
     table(["Sender", "Reaches", "Files", "Read tracking"], [
         ["Owner", "All staff, HODs only, or teachers only; optionally chosen departments", "Yes + links", "Read + \"I have read this\""],
         ["HOD", "Department teachers, its students (year / section), or both", "Yes (up to 5)", "Read (+ confirm for teachers)"],
         ["Teacher", "Students by branch, year, section, subsection, names or numbers", "-", "Read"]], ["14%", "48%", "16%", "22%"])),
    ("9", "Academic data: how the timetable feeds everything", "The class timetable is the root of a student's academic life: subjects, the syllabus, attendance, homework and exams all hang from it, and dashboards and reports read what they produce.", chart_academic, ""),
    ("10", "Forms, quizzes, feedback, submissions and surveys", "One builder, five types. The type decides the starting questions, the rules and what the teacher and students see afterwards.", chart_forms,
     table(["Type", "Special behaviour"], [
         ["Form", "Collect any answers and files"], ["Quiz", "Marks and answer key, timer, attempts (best or last), automatic marking; teacher marks written answers; results shown when allowed"],
         ["Feedback", "Rating questions; can be anonymous (the teacher sees who submitted, never who wrote what, also in the Excel); anonymity cannot be switched after answers arrive"],
         ["Submission", "Files first; ZIP download with a folder per student"], ["Survey / Poll", "Choice questions; students can see everyone's counts (never names) after submitting or after it closes"]], ["18%", "82%"])),
    ("11", "How the data is linked", "The main tables and what points to what. Every private record belongs to a person, which is how the server decides who may see it.", chart_data, ""),
]


def dependency_page():
    rows = [
        ["Leave request", "A mentor (HOD assigns, or a mentee group)", "Mentor dashboard, HOD approvals, attendance context, owner reports"],
        ["HOD approval of long leave", "A HOD for the student's department", "Student's leave status; department leave chart"],
        ["Department change", "Both HODs, or the owner", "Student's class, mentor, open leaves, timetable"],
        ["Student timetable", "Class picked at sign-up; department timetable (website or upload)", "Subjects, syllabus, attendance, dashboard, self study, gym slots"],
        ["Syllabus", "Timetable subject names", "Subject pages, books, lesson-plan progress"],
        ["Attendance %", "Teacher marks or imports", "Student dashboard, HOD class chart, owner low-attendance alert"],
        ["Exam results", "Exam created by a teacher", "Student exams & progress, HOD pass rate, owner reports"],
        ["Homework", "Students matched by the audience filter", "Student dashboard (due), teacher marking"],
        ["Forms / quizzes", "Audience filter; compulsory flag", "Student To-Do, reminders, Excel / ZIP, statistics"],
        ["Notices", "Sender's role and audience", "Bell, Staff Notices / Notice Board, \"Who has seen it\""],
        ["Staff IDs / temporary passwords", "Owner's staff list upload", "First sign-in, staff Excel, HOD appointment"],
        ["Mentor tab", "At least one mentee (or own mentee group)", "Mentor dashboard, mentee leave answers"],
        ["Gym planner / Self study", "Timetable, events, exams, meetings", "Planner and To-Do; they avoid each other's slots"],
        ["Reports (owner)", "Attendance, results, leave, mentor links", "Owner dashboard alerts"],
        ["Backups", "Database file", "Restore (restore_backup.bat)"]]
    return ('<section><h2><span class="num">12</span>Feature dependency table</h2><p class="intro">What each feature needs before it can work, and what it feeds. Read a row as '
            '"this needs that, and then shows up there".</p>' + table(["Feature", "Needs first", "Feeds / shows up in"], rows, ["22%", "36%", "42%"]) + "</section>")


def rules_page():
    files = [["Leave documents", "The student, their mentor, their department's HOD, the owner"], ["Notice files (staff)", "The sender, the people it was sent to, the owner"],
             ["Notice files (students)", "The sender and the students it was sent to"], ["Department documents", "Teachers of that department"],
             ["Homework file / a student's answer", "The teacher and the students it was sent to / that student and the teacher"],
             ["Form answers and uploads", "That student and the teacher (anonymous feedback: not per student)"], ["Chat files", "Members of that chat"],
             ["Notes & Files (a student's own)", "Only the student. If they choose Share, classmates can study its text in Self Study, but cannot download the file"], ["Backups", "Only the owner"]]
    tools = [["make_demo.bat", "Builds a separate demo database with every role and sample data, plus the demo guide (logins + checklist) and upload samples"],
             ["start_demo.bat", "Runs the demo on port 8100 (also reachable from a phone on the same Wi-Fi)"], ["open_demo_tabs.bat", "Opens 8 browser tabs, each signed in as a different demo person"],
             ["start_server.bat", "Runs the real app on port 8000 (makes its private sign-in key on first start)"], ["setup_owner.bat", "Registers the college and its one owner"],
             ["restore_backup.bat", "Puts a backup back"], ["QA_REPORT.md", "What was tested, what was fixed, what is still open"]]
    return ('<section><h2><span class="num">13</span>Who can open which files</h2><p class="intro">Files are never served from a public folder: every download asks the server, which checks the person first.</p>'
            + table(["File", "Who can open it"], files, ["32%", "68%"])
            + '<h3>Tools in the project folder</h3>' + table(["File", "What it is for"], tools, ["24%", "76%"])
            + '<div class="box"><b>Safety rules that apply everywhere:</b> sign-in is paused after 5 wrong passwords in 10 minutes; whitespace-only names and titles are refused; uploads are checked by '
              'their contents (a renamed program is refused); text people type is always shown as text, never run; a teacher cannot change their own department; every HOD and owner action is in the audit log.</div></section>')


def build() -> str:
    toc = "".join(f"<div>{n}. {t}</div>" for n, t, *_ in SECTIONS) + "<div>12. Feature dependency table</div><div>13. Who can open which files</div>"
    cover = (f'<div class="cover"><div class="tag">CAMPUS</div><h1>How it works</h1><p>Every main workflow as a flowchart, and how the parts depend on and link to each other: '
             f'roles, setting up a college, sign-in, leave, department change, role changes, notices, academic data, forms and the data behind them.</p>'
             f'<p><b>Colour key</b><br>{LEGEND}</p><div class="toc">{toc}</div></div>')
    body = cover + "".join(section(n, t, intro, fn(), after) for n, t, intro, fn, after in SECTIONS) + dependency_page() + rules_page()
    return f'<!doctype html><html><head><meta charset="utf-8"><title>Campus: how it works</title><style>{CSS}</style></head><body>{body}</body></html>'


def main() -> int:
    from playwright.sync_api import sync_playwright
    src = OUT.with_suffix(".html")
    src.write_text(build(), encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        pg = b.new_page()
        pg.goto(src.as_uri())
        pg.wait_for_timeout(500)
        pg.pdf(path=str(OUT), format="A4", print_background=True, display_header_footer=True, header_template="<span></span>",
               footer_template='<div style="font-size:8px;color:#94A3B8;width:100%;padding:0 13mm;display:flex;justify-content:space-between"><span>Campus · how it works</span>'
                               '<span>page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>',
               margin={"top": "14mm", "bottom": "16mm", "left": "13mm", "right": "13mm"})
        b.close()
    src.unlink(missing_ok=True)
    print("Made", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
