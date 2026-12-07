"""The demo guide (every login, and a checklist of things to try with what should happen) and sample files for the upload screens. Built from the demo database
by make_demo, so the names, IDs and temporary passwords in it are the real ones."""
import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Department, DeptChangeRequest, LeaveRequest, MentorGroup, MentorStudent, StudentProfile, User
from app.services import org

PASSWORD = "Demo@1234"
HEAD = PatternFill("solid", fgColor="1F3A8A")
BAND = PatternFill("solid", fgColor="EEF2FF")
WHITE = Font(bold=True, color="FFFFFF")


def _sheet(wb, title, header, rows, widths):
    ws = wb.create_sheet(title)
    ws.append(header)
    for c in ws[1]:
        c.fill, c.font, c.alignment = HEAD, WHITE, Alignment(vertical="center", wrap_text=True)
    for r in rows:
        ws.append(list(r))
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def build(demo: Path) -> None:
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.role == "owner"))
        depts = list(db.scalars(select(Department).order_by(Department.code)))
        hod_of = {d.hod_user_id: d.code for d in depts if d.hod_user_id}
        load = {}
        for l in db.scalars(select(MentorStudent)):
            load[l.mentor_id] = load.get(l.mentor_id, 0) + 1
        own_groups = {g.mentor_id for g in db.scalars(select(MentorGroup))}
        staff = list(db.scalars(select(User).where(User.role == "teacher").order_by(User.name)))
        studs = db.execute(select(User, StudentProfile).join(StudentProfile, StudentProfile.user_id == User.id)
                           .order_by(StudentProfile.branch, StudentProfile.year, StudentProfile.section, StudentProfile.roll_number)).all()
        mentor_of = {l.student_id: l.mentor_id for l in db.scalars(select(MentorStudent))}
        names = {u.id: u.name for u in staff}
        open_dc = {r.student_id: r for r in db.scalars(select(DeptChangeRequest).where(DeptChangeRequest.status.in_(("open", "owner"))))}
        moved = {r.student_id: r for r in db.scalars(select(DeptChangeRequest).where(DeptChangeRequest.status == "approved"))}
        waiting_leave = {l.student_id for l in db.scalars(select(LeaveRequest).where(LeaveRequest.status == "verified"))}

        def roles(u):
            r = []
            if u.id in hod_of:
                r.append(f"HOD of {hod_of[u.id]}")
            if load.get(u.id):
                r.append(f"Mentor ({load[u.id]} mentees)")
            elif u.id in own_groups:
                r.append("Mentor (no mentees yet)")
            if u.is_admin and u.id not in hod_of:
                r.append("Admin")
            return ", ".join(r) or "Teacher"

        def state(u):
            if not u.is_active:
                return "Suspended: cannot sign in"
            if u.must_change_password:
                return "Not signed in yet: must set a new password"
            return "Active"

        def pw(u):
            if u.must_change_password:
                return org.read_temp_password(db, u.id) or "(reset it from Teachers & HODs)"
            return PASSWORD if u.is_active else "-"

        staff_rows = [(u.teacher.teacher_id, u.name, u.email, u.teacher.department, roles(u), state(u), pw(u)) for u in staff]

        def note(u, p):
            n = []
            if u.email == "student@campus365.demo":
                n.append("Main demo student: timetable, homework, exams, chat, expenses, gym planner all filled in")
            if u.id in open_dc:
                r = open_dc[u.id]
                n.append(f"Department change {r.from_dept} -> {r.to_dept} in progress ({'with the owner' if r.status == 'owner' else 'with the HODs'})")
            if u.id in moved:
                n.append(f"Moved from {moved[u.id].from_dept} by a department change")
            if u.id in waiting_leave:
                n.append("Has a 5-day leave verified by the mentor, waiting for the HOD")
            return "; ".join(n)

        student_rows = [(u.name, u.email, PASSWORD, p.branch, p.year, p.section, p.roll_number, names.get(mentor_of.get(u.id), ""), note(u, p)) for u, p in studs]

        hod = {code: next((u for u in staff if hod_of.get(u.id) == code), None) for code in ("CSE", "ECE", "IT", "ME")}
        plain = next(u for u in staff if u.is_active and not u.must_change_password and u.id not in hod_of and not load.get(u.id) and u.id not in own_groups and u.teacher.department == "CSE")
        mentor = next(u for u in staff if load.get(u.id) and u.id not in hod_of and u.teacher.department == "CSE")
        pending = next((u for u in staff if u.must_change_password), None)
        main_student = next(u for u, _ in studs if u.email == "student@campus365.demo")
        dc_student = next((u for u, _ in studs if u.id in open_dc), None)
        leave_student = next((u for u, _ in studs if u.id in waiting_leave), None)

        start = [("Owner", owner.name, OWNER_EMAIL_or(owner), PASSWORD, "Owner tab", "The whole college: departments, HODs, staff, reports, department changes, audit log"),
                 *[(f"HOD of {c}", u.name, f"{u.teacher.teacher_id} or {u.email}", pw(u), "Teacher tab", "HOD dashboard + Department menu") for c, u in hod.items() if u],
                 ("Mentor (CSE)", mentor.name, f"{mentor.teacher.teacher_id} or {mentor.email}", PASSWORD, "Teacher tab", f"Mentor dashboard, {load[mentor.id]} mentees, leave to answer"),
                 ("Plain teacher (CSE)", plain.name, f"{plain.teacher.teacher_id} or {plain.email}", PASSWORD, "Teacher tab", "Teacher dashboard only: use this person to test 'make HOD' and 'give mentees'"),
                 ("Main demo teacher", "Dr Neha Bansal", "teacher@campus365.demo", PASSWORD, "Teacher tab", "Timetable, homework, exams, lesson plans, chat all filled in"),
                 ("Main demo student", main_student.name, main_student.email, PASSWORD, "Student tab", "Every student page has data"),
                 ]
        if dc_student:
            start.append(("Student with a department change", dc_student.name, dc_student.email, PASSWORD, "Student tab", "My Profile shows the request and its steps"))
        if leave_student:
            start.append(("Student with a leave for the HOD", leave_student.name, leave_student.email, PASSWORD, "Student tab", "Leaves: verified by the mentor, waiting for the HOD"))
        if pending:
            start.append(("Staff not signed in yet", pending.name, f"{pending.teacher.teacher_id} or {pending.email}", pw(pending), "Teacher tab", "Must choose a new password at first sign-in"))

        ctx = {"hod_cse": hod["CSE"], "hod_ece": hod["ECE"], "hod_it": hod["IT"], "plain": plain, "mentor": mentor, "student": main_student, "dc": dc_student, "leave": leave_student, "pending": pending}
        samples = demo / "upload samples"
        samples.mkdir(exist_ok=True)
        cse3a = [(p.roll_number, u.name, p.crn or "", p.urn or "") for u, p in studs if p.branch == "CSE" and p.year == 3 and p.section == "A"]

    wb = Workbook()
    wb.remove(wb.active)
    ws = _sheet(wb, "Start here", ["Who", "Name", "Sign in with", "Password", "Login tab", "What you will see"], start, [26, 24, 44, 16, 13, 70])
    ws.insert_rows(1, 3)
    ws["A1"] = "Campus demo: start it with start_demo.bat, then open http://localhost:8100"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "This is a separate demo copy (server/demo). Your real data is not in it and is never changed. Rebuild it any time with make_demo.bat."
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = None
    _sheet(wb, "Checklist", ["#", "Area", "Sign in as", "What to do", "What you should see", "Result", "Notes"], checklist(ctx), [5, 20, 26, 70, 70, 10, 30])
    dv = DataValidation(type="list", formula1='"Pass,Fail,Skip"', allow_blank=True)
    wb["Checklist"].add_data_validation(dv)
    dv.add(f"F2:F{wb['Checklist'].max_row}")
    for i, row in enumerate(wb["Checklist"].iter_rows(min_row=2), start=2):
        if row[0].value is None:                                                  # section heading rows
            for c in row:
                c.fill, c.font = BAND, Font(bold=True)
    _sheet(wb, "All staff", ["Staff ID", "Name", "Email", "Department", "Role", "Account", "Password"], staff_rows, [10, 26, 40, 11, 30, 40, 18])
    _sheet(wb, "All students", ["Name", "Email", "Password", "Dept", "Year", "Section", "Roll", "Mentor", "Special in the demo"], student_rows, [22, 44, 12, 7, 6, 8, 8, 22, 60])
    _sheet(wb, "Upload samples", ["File (in 'upload samples')", "Upload it in", "Sign in as", "What should happen"], [
        ("Teacher list - new staff.xlsx", "Owner > Upload staff list (Teachers)", "Owner", "Preview shows 4 new teachers (EE, CE, CSE). Apply: each gets a staff ID like EE-003 and a temporary password; download the Excel to see them."),
        ("Teacher list - new staff.csv", "Owner > Upload staff list (Teachers)", "Owner", "Same as the Excel, other people: CSV works too."),
        ("HOD list.xlsx", "Owner > Upload staff list (HODs)", "Owner", "Makes Er Kiran Bajwa HOD of CE and Dr Ravi Kalra HOD of EE (both new). Departments & HODs then shows them; the 'no HOD' warning goes."),
        ("Teacher list - with mistakes.xlsx", "Owner > Upload staff list (Teachers)", "Owner", "Preview flags the missing email and the email listed twice before anything is saved; Biotechnology is offered as a NEW department (untick the row if you do not want it). Discard it afterwards."),
        ("Attendance CSE 3 A.xlsx", "Teacher > Attendance > Import sheet (class CSE year 3 section A)", "Main demo teacher", "Preview matches every roll number to a student; confirm to save; students see it on Attendance."),
        ("Notice attachment.pdf", "Owner > Notices to staff, or HOD > Notices & Documents", "Owner or a HOD", "Teachers can open the file from Staff Notices; students cannot."),
    ], [34, 50, 20, 90])
    out = demo / "Campus365 Demo Guide.xlsx"
    wb.save(out)
    write_samples(samples, cse3a)
    print("Demo guide:", out)


def OWNER_EMAIL_or(owner):
    return owner.email


def checklist(x) -> list:
    hc, he, hi, pl, me, st, dc, lv, pe = (x[k] for k in ("hod_cse", "hod_ece", "hod_it", "plain", "mentor", "student", "dc", "leave", "pending"))
    rows, n = [], 0

    def sec(title):
        rows.append((None, title, "", "", "", "", ""))

    def add(area, who, do, see):
        nonlocal n
        n += 1
        rows.append((n, area, who, do, see, "", ""))

    sec("1. Signing in")
    add("Sign in", "Owner", "Owner tab: sign in with the owner email and Demo@1234.", "Owner Dashboard: departments, HODs, alerts (department changes, departments with no HOD).")
    add("Sign in", f"HOD {hc.name}", f"Teacher tab: sign in with the staff ID {hc.teacher.teacher_id} (not the email).", "HOD Dashboard with tabs Department | Mentor | Teacher and a 'Department (HOD)' menu.")
    if pe:
        add("First sign-in", pe.name, f"Teacher tab: {pe.teacher.teacher_id} with the temporary password from 'All staff'.", "Must choose a new password before anything else. After that the temporary password no longer works.")
    add("Wrong role tab", st.name, "Try the student's email on the Teacher tab.", "'This is a student account. Switch to the student tab.'")
    add("Suspended", "Mr Karan Grewal", "Try to sign in (see All staff for the ID).", "Refused: the account is suspended.")

    sec("2. Roles switch by themselves (use two browsers: one normal, one private window)")
    add("Replace a HOD", f"Owner + {hc.name}", f"Window 1: sign in as {hc.name} (HOD of CSE). Window 2: Owner > Departments & HODs > CSE > replace the HOD with {pl.name}.",
        f"Within about 15 seconds window 1 says 'You are no longer the HOD of CSE', the Department menu disappears and the dashboard has no Department tab. HOD pages now refuse.")
    add("New HOD", pl.name, f"Sign in as {pl.name} (or keep them open while the owner appoints them).", "'You are now the HOD of CSE': Department menu, HOD dashboard, College Documents (admin) all appear without signing out. A notification says so too.")
    add("Put it back", "Owner", f"Make {hc.name} HOD of CSE again.", f"{hc.name} gets the HOD pages back; {pl.name} goes back to the Teacher dashboard.")
    add("Give mentees", f"HOD {hc.name} + another teacher", "HOD > Teachers & Mentors > 'Assign mentees' for a teacher who has none. Keep that teacher signed in elsewhere.", "Within 15 s the teacher sees 'You are now a mentor', a Mentor tab on the dashboard and the students on Mentees.")
    add("Take mentees away", f"HOD {hc.name}", "HOD > Students & Classes > 'Remove mentor' for all of that teacher's mentees.", "The teacher's Mentor tab disappears ('You no longer have mentees').")
    add("Suspend while signed in", "Owner + any teacher", "Sign the teacher in, then Owner > Teachers & HODs > Suspend them.", "The teacher's open app says the session has ended and goes to the sign-in page.")

    sec("3. HOD")
    add("Dashboard", f"HOD {hc.name}", "Dashboard > Department tab.", "Numbers, class charts, 'Needs your attention' (leave waiting, students without a mentor, low attendance).")
    if lv:
        add("Leave: two steps", f"HOD {hc.name}", "Department > Leave Approvals.", f"{lv.name}'s 5-day leave, verified by the mentor, waiting for you. Approve it: the student and mentor are told.")
    add("Correct details", f"HOD {hc.name}", "Students & Classes > Correct a student's section with a reason.", "Saved; the student and mentor get a notification; the owner's audit log shows it with the reason.")
    add("Notice to teachers", f"HOD {hc.name}", "Notices & Documents > send a notice with a PDF and 'ask them to confirm'.", "CSE teachers see it in Staff Notices with the file; your Sent list counts who read it.")
    add("Department documents", "A CSE teacher, then a student", "Teacher: Department Docs > open a file. Student: the menu has no Department Docs.", "Teachers of CSE can open them; teachers of other departments and students cannot.")
    add("Only own department", f"HOD {he.name if he else 'ECE'}", "Look at Students & Classes.", "Only ECE students. CSE students are not listed and cannot be changed.")

    sec("4. Department change")
    if dc:
        add("Student view", dc.name, "My Profile > Change of department.", "The request with its steps (who has answered, who is waiting).")
    add("HOD answers", f"HOD {hc.name}", "Department Changes > Waiting for you: Release one.", "Waits for the other HOD; the other HOD's menu shows a badge.")
    add("Accept with class", f"HOD {he.name if he else 'ECE'}", "Department Changes > Accept: give section, roll number, pick a mentor.", "The student moves at once: now in your Students list, the old mentor loses them, their open leave goes to the new mentor.")
    add("Owner decides", "Owner", "Department changes > Waiting for you (one was refused by CSE, one is to CE which has no HOD).", "Approve (give the class when the department has no HOD) or Refuse with a reason; the student is told.")
    add("Start from HOD side", f"HOD {hi.name if hi else 'IT'}", "Department Changes > 'Bring a student in' > search a name > fill the class.", "Request waits only for the student's current HOD.")
    add("Live update", "The moved student", "Keep the student signed in while the move is approved.", "Within 15 s: 'You are now in ...', and the sidebar shows the new department.")

    sec("5. Owner")
    add("Departments & HODs", "Owner", "Appoint a HOD for EE (no HOD yet).", "The 'no HOD' warning goes; the person gets the HOD pages.")
    add("Staff list upload", "Owner", "Upload staff list > 'Teacher list - new staff.xlsx' > Preview > Apply.", "New staff IDs and temporary passwords; 'Download Excel' lists them.")
    add("Mistakes in a list", "Owner", "Upload 'Teacher list - with mistakes.xlsx'.", "2 rows flagged (missing email, same email twice); Biotechnology shown as a new department. Nothing is saved until you apply.")
    add("Notices", "Owner", "Notices to staff: send to HODs only, with a file.", "Only HODs receive it; read / acknowledged counts update.")
    add("Reports", "Owner", "Reports.", "Attendance by department (CSE below 75%), results, leave, mentor load.")
    add("Audit log", "Owner", "Audit log: filter by department CSE.", "Every HOD and owner action above, with who, when and why.")
    add("Backups", "Owner", "Backups > Make a backup now.", "A new backup in the list (it is the demo database, kept in server/demo/backups).")

    sec("6. Teacher and mentor")
    add("Timetable", "Main demo teacher", "Time Table.", "A full week of classes.")
    add("Homework", "Main demo teacher", "Home Work: create one for CSE 3 A with a file.", "Students of 3 A get it with the file; others do not.")
    add("Exams", "Main demo teacher", "Examinations: enter marks for an exam.", "Students see their own marks only.")
    add("Attendance import", "Main demo teacher", "Attendance > import 'Attendance CSE 3 A.xlsx'.", "Every roll number matched; after confirming, students see the new numbers.")
    add("Mentor leave", f"Mentor {me.name}", "Leaves: approve a 1-day leave; approve a long one.", "Short: approved at once. Long: 'verified', goes to the HOD.")

    sec("7. Student")
    add("Dashboard", st.name, "Dashboard.", "Today's classes, homework due, attendance, notices.")
    add("Leave", st.name, "Leaves: ask for 1 day and for 5 days.", "1 day: the mentor decides. 5 days: mentor verifies, then the HOD.")
    add("Homework upload", st.name, "Home Work: submit a PDF.", "The teacher sees the file; other students cannot open it.")
    add("Notes & Files", st.name, "Notes & Files: upload a file.", "Only you see it. Another student signed in cannot open its link.")
    add("Chat files", st.name, "Chat: send a picture in a group.", "Group members see it; people outside the group cannot open it.")
    add("Expenses / Gym", st.name, "Expenses and Gym Planner.", "Demo groups (hostel, trip) and a workout plan placed in free timetable time.")

    sec("8. Sharing and permissions (file links)")
    add("Copy a file link", "Any two people", "Open a file (homework, notice file, department document), copy its address, paste it in the other person's browser.", "Refused unless that person is allowed to see it.")
    add("Signed out", "Nobody", "Paste a file link in a browser where nobody is signed in.", "Refused (sign in needed).")
    return rows


def write_samples(folder: Path, cse3a: list) -> None:
    def xlsx(name, header, rows):
        wb = Workbook()
        ws = wb.active
        ws.append(header)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(list(r))
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(12, max(len(str(c.value or "")) for c in col) + 2)
        wb.save(folder / name)

    head = ["Name", "Employee ID", "Email", "Phone", "Department", "Designation", "Qualification", "Subjects", "Date of joining"]
    xlsx("Teacher list - new staff.xlsx", head, [
        ("Dr Sunita Arora", "E1041", "sunita.arora@newstaff.campus365.demo", "9876500011", "EE", "Associate Professor", "PhD", "Power Systems, Machines", "2019-07-01"),
        ("Mr Deepak Saini", "E1042", "deepak.saini@newstaff.campus365.demo", "9876500012", "EE", "Assistant Professor", "M.Tech", "Control Systems", "2021-08-16"),
        ("Er Harjot Kaur", "E1043", "harjot.kaur@newstaff.campus365.demo", "9876500013", "Civil Engineering", "Assistant Professor", "M.E.", "Surveying", "2022-01-10"),
        ("Ms Nidhi Garg", "E1044", "nidhi.garg@newstaff.campus365.demo", "9876500014", "CSE", "Assistant Professor", "M.Tech", "Python, AI", "2023-07-20")])
    with open(folder / "Teacher list - new staff.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerow(["Prof Gagan Deep", "E1051", "gagan.deep@newstaff.campus365.demo", "9876500021", "ME", "Professor", "PhD", "Thermodynamics", "2010-06-01"])
        w.writerow(["Ms Aarti Jain", "E1052", "aarti.jain@newstaff.campus365.demo", "9876500022", "IT", "Assistant Professor", "M.Tech", "Web Technology", "2024-01-08"])
    xlsx("HOD list.xlsx", ["Name", "Employee ID", "Email", "Phone", "Department", "Designation", "Role"], [
        ("Er Kiran Bajwa", "E1061", "kiran.bajwa@newstaff.campus365.demo", "9876500031", "CE", "Professor", "HOD"),
        ("Dr Ravi Kalra", "E1062", "ravi.kalra@newstaff.campus365.demo", "9876500032", "EE", "Professor", "HOD")])
    xlsx("Teacher list - with mistakes.xlsx", head, [
        ("Mr No Email", "E1071", "", "9876500041", "CSE", "Assistant Professor", "M.Tech", "", ""),
        ("Ms Wrong Department", "E1072", "wrong.dept@newstaff.campus365.demo", "9876500042", "Biotechnology", "Assistant Professor", "PhD", "", ""),
        ("Mr Twice One", "E1073", "twice@newstaff.campus365.demo", "9876500043", "IT", "Lecturer", "M.Sc", "", ""),
        ("Mr Twice Two", "E1074", "twice@newstaff.campus365.demo", "9876500044", "IT", "Lecturer", "M.Sc", "", "")])
    xlsx("Attendance CSE 3 A.xlsx", ["Roll No", "Student Name", "CRN", "URN", "Classes Attended", "Total Classes"],
         [(r, n, crn, urn, 30 - (i * 3) % 11, 32) for i, (r, n, crn, urn) in enumerate(cse3a)])
    from scripts.make_demo import pdf
    (folder / "Notice attachment.pdf").write_bytes(pdf("Notice attachment (demo)", ["A sample file to attach to a notice.", "Teachers can open it; students cannot."]))
