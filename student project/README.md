# Campus

Student and teacher portal. Plain HTML/CSS/JS frontend + FastAPI/SQLite backend.

## Run

Double-click `start_server.bat` (or run `python -m uvicorn app.main:app --port 8000` inside `server/`), then open http://localhost:8000.
Teachers need the invite code set in `TEACHER_INVITE_CODE` (default in the .bat file: `teacher2026`).

## Demo data

`seed_demo.bat` (or `cd server && python -m scripts.seed_demo`) fills the database with made-up data: 6 teachers, 36 students in 3 classes,
weekly timetables, a month of attendance, home work with graded submissions, exams and results, events, leave requests, syllabus progress and to-dos.
Dates are relative to today. Use `--reset` to rebuild. All demo accounts use the password `Demo@1234`:

| Role | Login |
|---|---|
| Teacher (mentor of CSE 3rd Year A) | `teacher@campus365.demo` |
| Student (CSE 3rd Year A) | `student@campus365.demo` |
| Other teachers / students | `teacher2@campus365.demo` ... `teacher6@...`; student emails are listed in the Students page |

## Menus

Both panels use the same Preskool-style sidebar: Main, Peoples, Academic (Subject, Syllabus, Time Table, Home Work, Examinations, Attendance, Classes),
Applications (Chat), Management (Leaves), Announcements (Notice Board, Events), Personal (To-Do) and Account (My Profile). The admin-only modules of the
original kit (fees, library, sports, payroll, hostel) are not part of this project.

## Folder layout

```
index.html              thin shell: splash screen + <div id="views"> + script tags
views/                  one HTML file per panel (loaded by js/core/loader.js)
  auth/                   otp-login (offline demo), profile-setup, portal-login (role login/register)
  teacher/                teacher panel markup
  student/                student app markup (sidebar + pages)
  common/                 overlays: sidebar overlay, toasts, modal
css/
  base/                   design tokens + global styles, components, splash, dark theme
  auth/                   login screens
  shared/                 styles used by both panels (chips, rows, cards, forms)
  student/                student-only styles
  teacher/                teacher-only styles (shell, tools)
js/
  core/                   api client, theme switch, app shell (navigation, toasts, modal), view loader
  auth/                   offline OTP demo login, role login/register + session handling
  shared/                 helpers used by both panels (ui, widgets: page header/donut/calendar, datatable, quicknav search, audience picker, timetable board, notifications, avatars, profile, downloads)
  student/
    pages/                original local-only pages (offline demo mode)
    campus/               server-backed pages: timetable, assignments, attendance, announcements, dashboard snapshot
  teacher/                shell + dashboard, assignments, attendance, announcements
server/
  app/
    main.py               app + static files
    config.py database.py deps.py security.py schemas.py
    models/               tables by topic: user, timetable, assignment, announcement, attendance, notification
    routers/              HTTP endpoints by feature
    services/             reusable logic: targeting engine, uploads, attendance parser, schedule, notify
  tests/                  pytest suite
```

## Adding a feature

1. Table(s) in `server/app/models/<topic>.py` and export in `models/__init__.py`.
2. Endpoints in `server/app/routers/<feature>.py`, registered in `main.py`.
3. Teacher UI in `js/teacher/<feature>.js`, student UI in `js/student/campus/<feature>.js`, then add the script tags to `index.html`.
4. Reuse `shared/` helpers (audience picker, `act()`, `chip()`, `downloadFile()`) instead of copying them.

## Chat

Students and teachers can message each other privately; teachers create class groups (teacher = admin, everyone can post). Text, photos (JPG/PNG up to 5 MB) and
documents (PDF/Word/Excel/CSV up to 10 MB) are supported, with unread counts and "seen" ticks. Only members of a chat can read it, download its files or
see its photo; there are no student-to-student private chats. A teacher opening a student's chat sees the student's class, CRN and URN taken from the student's account.


## Meetings (live video classes)
Menu: Applications > Meetings, for students and teachers. Anyone can start a meeting and invite people; **only invited people can join**, even with the link.

- **Class** mode (default, for 50+ people): everyone watches, people raise a hand, the host lets them speak. **Open** mode: everyone may use camera and mic.
- In the call: video grid, screen sharing, chat, raise hand, reactions, people list. Host and invited teachers can mute everyone, admit people from a waiting room, lock the meeting, remove someone, and end it.
- Video flows through a LiveKit media server (`tools/livekit/livekit-server.exe`, v1.13.7). `start_server.bat` opens it in a second window; or run `start_meetings.bat` yourself. If it is not running, joining says so.
- Same Wi-Fi: works as is. Over the internet it needs HTTPS (browsers only allow camera and mic on HTTPS or localhost) and a public address. Set `LIVEKIT_PUBLIC_URL=wss://...`, and replace the dev secret in `tools/livekit/livekit.yaml` and `LIVEKIT_API_SECRET` with the same long random value.
- Open ports for LiveKit: 7880 (TCP), 7881 (TCP), 50000-50400 (UDP).
- **Chat in the call** works like WhatsApp: reply, emoji reactions, photos and documents (images up to 5 MB, files up to 10 MB), delete. It is kept after the meeting: Meetings > Chat.
- **Notes & screenshots** (private, next to Chat): notes autosave, and the camera button saves a picture of the meeting view. After the meeting: Meetings > My notes.
- **Activities:** the host or an invited teacher starts polls (live results, close, delete); everyone can ask questions in Q&A, upvote them, and the host marks them answered.
- **Recording:** More options > Record meeting (host and invited teachers). The host's browser captures the tab and uploads it in pieces to `server/uploads/meetings/`; everyone sees a red Recording badge; invited people watch it from Meetings > Recordings. Use Chrome or Edge on a computer, choose "This tab" and tick "Also share tab audio". Recordings are WebM, so seeking can be limited until the video has loaded.
- **Controls like Google Meet:** bottom bar = clock + code on the left; microphone and camera (each with a small arrow to pick a device), reactions, present, raise hand, More options and the red Leave button in the centre; Meeting details, People (badge), Chat, Activities, Notes and, for hosts, **Host controls** (shield) on the right. Hover a person's tile for round Pin / Mute / Remove buttons. People rows have a speak button and a small menu (Pin, Mute, Remove from call). People waiting to join appear in a "wants to join" card (Deny entry / Admit / View all) and in People. Host controls has switches for Ask to join, Share their screen, Send chat messages, Turn on their microphone, Turn on their video and Lock the meeting, plus Mute all, Attendance and Add people. More options > Change layout (Auto, Tiled, Spotlight, Sidebar + tile count), Full screen, Picture-in-picture, Take a screenshot, Record meeting, Settings. The host's Leave button offers "End call for everyone".
- **Attendance sheet:** Host controls > Attendance, or the Attendance button on a meeting's card afterwards (hosts and invited teachers). It lists everyone invited, Present or Absent, with first and last join times, minutes, attendance %, chat, questions and polls. **Download attendance sheet (CSV)** opens in Excel: a few lines about the meeting, then one row per person. Teachers also get email, teacher ID, CRN, URN, roll number, year, branch and section; a student who hosts gets the sheet without other students' ID numbers. Times are in the host's own time zone.
- **Layouts and tools:** Auto / Tiled / Sidebar / Spotlight, pin a person, full screen, picture-in-picture, meeting details with a joining link, add people during the call, People search, attendance with CSV download, and host switches to turn off guest chat or guest presenting.
- Not included yet: live captions, breakout rooms, whiteboard, background blur, and load testing with 50+ real viewers.

## Sign-in codes
Forgot passcode and changing it: the person chooses a code by **text message** or **email**. Optional **two-step verification** asks for a code after the password. Without real providers the codes are written to `server/sms_outbox.log` and `server/email_outbox.log`. For real delivery set `SMS_PROVIDER=twilio` (+ `TWILIO_*`) and `MAIL_PROVIDER=smtp` (+ `MAIL_*`).

## College website import (timetable and syllabus)
Students and teachers get their timetable and syllabus from the public pages of their department's GNDEC website. Nothing is typed in by hand and nothing logs in anywhere.

- **Sign-up:** the form lists the departments and the real classes (year, section, batch) from the saved college timetable, and asks for the semester. After "Create account" the app
  reads the department's website (20-60 seconds), writes that student's timetable and loads the syllabus of the subjects on it (Syllabus page). If a class is not in the file, the student can
  upload a picture / PDF / Word / Excel timetable (read with text recognition, checked by the student before saving). For a timetable subject the app cannot match to a course (timetables use short
  names like DAA, DL_LAB, EMW), the student picks the course from their department's syllabus or uploads a syllabus PDF; both are private to them.
- **Teachers:** Time Table > "College website timetable" card: check now, review what would change, apply. A nightly check (around 02:07, `COLLEGE_SYNC=0` turns it off, `COLLEGE_SYNC_HOUR`
  moves it) applies a new timetable by itself only when nobody's hand-entered slots would be replaced; otherwise it notifies that department's teachers. Only departments somebody here belongs to are visited.
- **Departments:** CSE (addresses checked by hand), IT, ECE, EE, ME, CE (found by the finder). Add one in `server/app/services/gndec.py` `DEPARTMENTS` (site and branch names; the page address and the
  branch code used in the timetable file's group names are optional: the code is learned from the file). Each department's FET file names its classes differently ("D3 CS A1", "D2IT_A1", "D2A", "D4ECA1"),
  writes times differently ("08:30-09:30", "8.30 AM (1ST)") and may publish a year per lab batch only; `gndec.py` reads all of these. A student only ever gets slots from their own department's file.
- **First read of a department** (1-2 minutes, because of the sites' 10 second pace) happens at server start in the background and at the first sign-up from that department; after that a sign-up reuses a copy read within the last 6 hours.
- **The finder** (`server/app/services/finder.py`): given only a department's site address it ranks the links on its pages with a small text classifier (scikit-learn, trained on real GNDEC pages,
  `server/app/data/finder_model.joblib`), opens the best candidates and accepts a file only if its CONTENT is right (a FET timetable of classes, a syllabus with course outcomes and contents).
  It keeps working when a page moves. If the model file is missing, keyword rules stand in.
- **Retraining:** `python -m scripts.crawl_gndec CORPUS_DIR` (polite crawl of the department sites) then `python -m scripts.crawl_gndec CORPUS_DIR --deepen`, `python -m scripts.label_corpus CORPUS_DIR`,
  `python -m scripts.verify_corpus` (opens the candidates and keeps only content-confirmed ones; results cached in `app/data/finder_verified.json`), `python -m scripts.train_finder --eval`
  (the `--eval` flag tests each department as if the model had never seen it).
- **Politeness:** the site's robots.txt and Crawl-delay (10 s) are obeyed, one request at a time, a few requests per check, an identifying User-Agent.

## Self Study (Academic > Self Study)
A study planner for each student, built on the timetable and the syllabus.
- **My plan:** the student sets hours a day and a study window, then the date of MST 1, MST 2 and the final for each subject (dates can be taken from Examinations). MST 1 covers Part A of the syllabus, MST 2
  Part B, the final everything; "Units" changes what an exam covers. The plan gives each topic hours in proportion to the syllabus hours, spreads them day by day with the nearest exam first, with revision before each exam,
  and says plainly when the time is not enough.
- **Time slots:** for each study day the app shows the free stretches inside the study window, after removing classes (Time Table), timed events, meetings, exams, timed to-dos and other study sessions. The student taps a slot
  or types a time; anything that clashes is refused with the reason ("Clashes with Class: DAA (09:30-10:30)").
- **Daily quiz:** 10 to 20 questions a day per subject (MCQ, true/false, fill in the blank), made offline from the student's books (the explanation is the book's own sentence and page), or from the syllabus units when there is
  no book. Answers and explanations appear after the student finishes, and scores are kept.
- **Ask about a topic:** searches the books of the subject and quotes the best passages with book and page (a definition first when the question asks for one). It writes no text of its own, needs no AI service and no internet.
- **Books:** teachers add PDFs per subject (Teacher > Study Books); students can add private ones. Scanned books are read with text recognition (first 40 pages). The syllabus's textbooks are listed but never downloaded; only
  PDFs it links to on open sources (`OPEN_HOSTS` in `bookfetch.py`, or `OPEN_BOOK_HOSTS`) are fetched, by a teacher's button.
- **Days and time per subject (My plan, step 1):** for each subject the student ticks the weekdays, picks a start time and how long. The plan puts the syllabus topics into those sessions (no exam date needed; with
  exam dates it finishes each exam's units first and adds revision). A session that clashes with a class or anything else moves to the nearest free time that day and the student is told which and why.
- **Week timetable:** the college timetable and the self study sessions together for a week, day by day, colour-coded by category (class, self study, event, exam, meeting, to-do, break); categories can be hidden.
- **Find free books online:** searches the Internet Archive for books whose record says Creative Commons or public domain, and adds the chosen one (shared when a teacher adds it, private for a student). The licence is
  only what the uploader wrote, so the person confirms before adding.
- **Quiz:** after finishing, the quiz closes to a score card with "Check the quiz" (every answer and reason) and "Attempt another quiz" (as many a day as wanted; new questions where possible). Questions come only from the
  units covered till today: units with a study session done or planned for today or earlier (the whole syllabus when there is no plan). Finished quizzes can be checked again from the score history.
- **Previous papers (Self Study > Previous papers; teachers: Study Books):** upload past question papers per subject (PDF, Word, text or a photo; students' are private unless shared). Questions are split at their
  numbers, marks are read, and each question is matched to a syllabus topic (TF-IDF, offline). The page shows a strategy (units to give most time, repeated questions, best marks for the time, lower priority), the
  share of marks per unit and topic, and the questions repeated across papers. A paper set only for MST 1 or MST 2 does not make the other units look "never asked". When papers exist, the study plan gives units that
  carry more marks more hours (0.7 to 1.5 times) and says so.
- **Notes & Files (Personal > Notes & Files):** real uploads kept on the server per student (PDF, Word, PowerPoint, text, photo; 30 MB). The subject is chosen from the timetable subjects (or "Other"). Notes and
  assignments are read at once and become study material (quiz, Ask about a topic); a PYQ becomes a previous paper (weightage, repeated questions, strategy); lab files and "Other" are only stored. Files are private
  unless the student ticks "Share with my class"; deleting a file removes what Self Study made from it. API: `/api/files`.

## College assistant (top search bar)
Type a question in the search bar at the top (students and teachers) and choose "Ask the college assistant" (it is offered first when the text looks like a question). A chat panel opens. The assistant writes no
text of its own: it **quotes** the best passages, with the document name and page, from
- the **college documents** an admin uploaded (rules, fees, admission, hostel, holidays, circulars...; PDF, Word, PowerPoint, text or photo; for the whole college or one department),
- the **Notice Board and Events** the person can see (holidays included),
- and for questions about the person themselves, **their own data**: timetable ("my classes tomorrow", "next class"), exams ("when is my next exam"), attendance and syllabus (students). Only their own rows are read.
A question none of these can answer gets an honest "not found" message. Search folds plurals and word forms ("hostel fees" finds "Hostel fee").

**Admins** are teachers with the admin flag. Make the first one with `cd server && python -m scripts.make_admin teacher@college.edu` (add `--remove` to undo), or set `ADMIN_EMAILS=a@college.edu,b@college.edu`
(applied at every start). Admins get **College Documents** in the teacher menu (add/remove documents, tick other teachers as admins). Students and other teachers cannot upload. API: `/api/college-ai`.
