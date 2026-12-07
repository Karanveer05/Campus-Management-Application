# Campus: QA report

**Date:** 10 Oct 2026 · **Build:** current working copy · **Tested on:** a separate copy of the demo database (port 8012). The real `campus.db` and the demo you use (port 8100) were never used for destructive tests.

## 1. Summary

**Ready for a demo** to students, faculty, HODs and college management, with the limits in section 7. Every page for every role opens without errors on desktop, tablet and phone. The main workflows work end to end, and nobody could reach data that isn't theirs.

The QA pass found **10 bugs**, all fixed and retested:
- **1 High:** a publicly known sign-in key.
- **4 Medium:** unlimited password guessing, whitespace-only names and titles accepted, the browser/phone Back button leaving the app, and the owner's profile crashing.
- **5 Low.**

**Not production-ready yet:** the video-meeting server still uses its development key, real email/SMS delivery is not configured, and video calls and the college-website import were not tested here (section 7).

## 2. What exists

| | |
|---|---|
| Roles | Owner, HOD, mentor, teacher, student (plus signed-out visitor) |
| Menu pages | Student 21, teacher 22 (+6 for a HOD, +1 for an admin), owner 13 |
| API endpoints | 397 (159 GET, 147 POST, 48 PUT, 43 DELETE) |
| Main features | Sign-up and sign-in (staff ID or email), 2-step codes, password reset; departments, HODs, staff lists; mentors and mentees; leave (two-step, with documents); department change; notices to staff and students with "who has seen it"; homework; forms (form, quiz, feedback, submission, survey) with Excel/ZIP; exams and marks; attendance (marking and import); timetable and syllabus (including from the college website); chat (groups, files, voice, pins); meetings; events; to-do; self study; expenses; gym planner; reports; audit log; backups; phone install (PWA) |
| Not in the app | Fee payments and receipts, admissions (so not tested) |

## 3. What was tested

| Area | How | Result |
|---|---|---|
| Automated suite | 33 test files, run in full after every fix | **519 passed, 0 failed** (19 min) |
| Every GET endpoint × every role | 104 endpoints × 6 roles = 624 calls, run twice | 0 server errors, 0 role leaks, nothing slower than 1.5 s |
| Private data across users | Unrelated student and teacher tried IDs 1–40 on every ID-based GET endpoint | No leaks (every hit was the person's own data or a chat/meeting they belong to) |
| File permissions | 12 kinds of file × 9 people (right person, wrong person, other department, signed out) | All correct; database, backups and keys not reachable by URL |
| Hostile input | 8,694 requests per run with empty, wrong-type, 100,000-character, emoji/Unicode, script tags, SQL-injection and path strings, as owner/HOD/student, run twice | 1st run: 1 server error + blank records → fixed; 2nd run: **0 server errors** |
| Stored XSS | Script tags in notices, chat, leave reasons, form titles and options, the notification bell | Never ran; always shown as plain text |
| Uploads | Fake PDF (EXE inside), fake PNG (PHP inside), 11 MB file, HTML file | All refused with a clear message |
| UI, every page | 5 roles × 3 widths (1400, 820, 390) = 300 page views, then 212 again after the fixes | No script errors, failed requests, error boxes, empty pages or sideways scroll |
| Accessibility (automated) | Inputs without labels, buttons without names, images without alt | 8 unlabeled controls → fixed |
| Workflows (browser) | Sign-up with mistakes then correct; double-click submit; wrong password; reset by code; old session after reset; tampered token; student calling a HOD page; refresh; Back/Forward | 17/17 pass after the fix |
| Earlier today (same build) | Live role switching (23 checks), 8 tabs at once, Logout per tab, leave/notice/form/department-change flows across roles | All pass |
| Performance | 3,105 students | HOD student list 0.19 s (API) / 0.17 s (page); owner overview 0.15 s |
| Server down | Server stopped while the app was open | Clear "Cannot reach the server" message, no crash |

## 4. Bugs found in this pass (all fixed and retested)

| ID | Severity | Where | Problem | Fix | Retest |
|---|---|---|---|---|---|
| QA-01 | **High** | Sign-in security | `start_server.bat` set the token-signing key to a fixed text that is in the project files, so anyone who saw it could make a valid login for any user, including the owner. | The key is now random, created on first start and kept in `server/.jwt_secret` (git-ignored); the fixed text is gone and also rejected if set. | Pass |
| QA-02 | Medium | Sign-in | No limit on wrong passwords, so a password could be guessed endlessly. | After 5 wrong passwords in 10 minutes, that account's sign-in pauses for 10 minutes with a clear message. | Pass (regression test) |
| QA-03 | Medium | 31 text fields + sign-up/profile names | "   " passed the "at least 1 character" rule, creating blank group names, titles and student names. | One shared check (`NonBlank`) refuses whitespace-only text; passwords are untouched. | Pass (2nd fuzz run: no new blanks; regression test) |
| QA-04 | Medium | Navigation (all roles, phone) | Browser/phone Back left the app; a refresh always went to the dashboard. | Each page change is a history step (`#leaves`); Back/Forward move between pages, Back closes an open window, refresh keeps the page. | Pass |
| QA-05 | Medium | Owner profile | Saving the owner's profile or photo crashed (500): the owner has no student/teacher profile. | Owner can change the name; other fields give a clear message. | Pass (regression test) |
| QA-06 | Low | Chat | Opening the owner's chat card crashed (500). | Returns "Person not found" (the owner is not in chat). | Pass |
| QA-07 | Low | Profile | Phone number not checked (any text up to 20 characters). | Same check as at sign-up. | Pass |
| QA-08 | Low | Accessibility | 8 inputs/dropdowns with no label (owner staff filters, audit filter, import file, a rule, To-Do status). | Labels added. | Pass |
| QA-09 | Low | Security headers | No `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`. | Added to every response. | Pass |
| QA-10 | Low | API docs | `/docs` listed every endpoint to anyone. | Off by default; on for the demo copy or with `API_DOCS=1`. | Pass |

**Found afterwards, while charting the workflows:**

| ID | Severity | Where | Problem | Fix | Retest |
|---|---|---|---|---|---|
| QA-11 | Medium | Leave | The college rule "a medical leave, or one of 3+ days, needs a document" could be set by the owner but was never applied. | Approving (mentor or HOD) is now refused until the student attaches a document; declining still works; the student is told when applying; lists show "Document needed". | Pass (HOD tests updated) |

**Fixed earlier today (same build):**
- chat message box never drawn; voice messages and pinning broken (name clashes with the meetings code)
- owner panel unusable on a phone
- student pages wider than a phone screen
- HOD couldn't open their own notice's file
- suspended user's open app stayed signed in
- teachers could change their own department
- staff IDs not following a move to another department
- Logout signed the person out in every tab
- one sign-in shared by all tabs

## 5. Findings by type

- **Security:**
  - Roles are enforced on the server (UI checks are only convenience).
  - Private files are checked per person.
  - Uploads are checked by content, not just name.
  - Tokens are revoked on logout per tab and on password change everywhere.
  - Script tags are always shown as text.
  - Fixed: QA-01, QA-02, QA-09, QA-10.
- **Data integrity:**
  - Fixed: QA-03, QA-07.
  - Department change, HOD replacement, mentee moves and leave hand-over were checked across roles.
- **UI:** clean at three widths; Back/Forward fixed (QA-04).
- **Performance:** fast at 3,000+ students. The HOD student list sends everyone at once (~700 KB at 3,000), which is fine for one college but worth paging later.

## 6. Changes made (files)

`server/app/config.py`, `server/app/main.py`, `start_server.bat`, `server/.gitignore` (QA-01, 09, 10) · `server/app/routers/auth.py`, `tests/conftest.py` (QA-02) · `server/app/schemas.py` + 18 routers (QA-03) · `js/shared/history.js` (new), `js/core/app.js`, `js/teacher/shell.js`, `js/owner/shell.js`, `js/auth/portal.js`, `index.html` (QA-04) · `server/app/routers/profile.py` (QA-05, 07) · `server/app/routers/chat_extra.py` (QA-06) · owner/To-Do scripts (QA-08) · new regression tests `server/tests/test_qa_fixes.py`.

**After this update, everyone on the real app (port 8000) has to sign in once more:** the signing key changed from the fixed text to a private random one.

## 7. Not tested, limits and risks

| Item | Status | Why / what to do |
|---|---|---|
| Video meetings (LiveKit) | **Not tested end to end** | Needs the LiveKit server running; meeting pages and APIs load fine. Before real use, set `LIVEKIT_API_KEY`/`LIVEKIT_API_SECRET` (the defaults are development values). |
| Email / SMS delivery | Outbox only | Codes are written to `server/email_outbox.log`; a real mail/SMS provider must be configured for real use. |
| College website timetable/syllabus import | Not run here | Network job, switched off on test copies; covered by its own automated tests. |
| Many users at the same time | Not tested | Timing was for one user at a time. SQLite suits one college; plan PostgreSQL for larger use. |
| Wrong-password limit | Known limit | Kept in memory: resets on restart and is per account, so someone could lock a person out for 10 minutes on purpose. |
| Screen readers / full keyboard use | Partly | Only automated label checks; no manual screen-reader pass. |
| Fee payments, admissions | Not in the app | Not tested. |

## 8. Before the demo (checklist)

1. ☐ Rebuild a clean demo (`make_demo.bat`), then start it (`start_demo.bat`); `open_demo_tabs.bat` opens every role in its own tab.
2. ☐ Have the logins ready (`server/demo/Campus365 Demo Guide.xlsx`, "Start here").
3. ☐ For video meetings in the demo, start `start_meetings.bat` and try one call beforehand (not covered by this QA).
4. ☐ On the real app, restart `start_server.bat` once so the new private signing key is made (everyone signs in again once).
5. ☐ Before real (non-demo) use: set the LiveKit key/secret, configure email/SMS, and keep `API_DOCS` off.
