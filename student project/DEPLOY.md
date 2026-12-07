# Campus: going live

Written for the person who sets the server up (college IT). Do the steps in order; `check_production.bat` tells you what is still missing.

## 1. One-time setup on the server computer
1. Install **Python 3.11** (tick "Add Python to PATH").
2. Run `start_server.bat` once. It installs what the app needs and creates its private sign-in key.
3. Run `setup_owner.bat` to register the college and its one owner.
4. Run `secure_meetings.bat`: the video meetings get their own private key (the key that ships with the project is public).

## 2. Your settings
Copy `production_settings.example.bat` to **`production_settings.bat`** and fill in:

| Setting | What for |
|---|---|
| `FORCE_HTTPS=1`, `TRUST_PROXY=1` | Everything over HTTPS (step 3) |
| `MAIL_*` | Email for reset and two-step codes. The owner can also fill this in under **Owner → Email setup** |
| `TWILIO_*`, `SMS_PROVIDER=twilio` | SMS codes (optional if email is enough) |
| `LIVEKIT_PUBLIC_URL=wss://meet.your-college.edu` | The address browsers use for video |
| `set TEACHER_INVITE_CODE=` (empty) | Closes teacher self-sign-up: only staff the owner uploads can sign in |

`start_server.bat` and `check_production.bat` both read this file. Keep it private: it holds passwords.

## 3. HTTPS
The app does not make certificates itself. Put a small proxy in front of it. The easiest is **Caddy** (free, gets and renews certificates by itself). Point your college's web address (for example `campus.your-college.edu`) at the server, then use this `Caddyfile`:

```
campus.your-college.edu {
    reverse_proxy 127.0.0.1:8000
}
meet.your-college.edu {
    reverse_proxy 127.0.0.1:7880
}
```

Open ports 80 and 443 on the server (and **7881** TCP plus **50000–50400** UDP for video media). Then set `FORCE_HTTPS=1`, `TRUST_PROXY=1` and `LIVEKIT_PUBLIC_URL=wss://meet.your-college.edu`.
If the college uses nginx or a gateway instead of Caddy, the same two settings apply: it must pass `X-Forwarded-For` and `X-Forwarded-Proto`.

Run the app as **one** server process (as `start_server.bat` does). Do not add `--workers`: the app keeps double clicks and two HODs answering at the same moment apart inside that one process.

## 4. Check
Run **`check_production.bat`**. Every line must be PASS, or a WARN you have decided to accept. A FAIL means: do not go live yet.

## 5. Every day
- The nightly backup is on by default (Owner → Backups). Copy `server\backups\` somewhere else weekly.
- To put a backup back: `restore_backup.bat`.

## 6. A short test with real people (30 minutes)
Do this once with 2 teachers and 4 students, on their own phones (one Android, one iPhone if possible) and one tablet. The owner and HOD use a laptop.

| Who | Do this | You should see |
|---|---|---|
| Owner | Upload the staff list, then the HOD list | Staff IDs and temporary passwords; a HOD for each department |
| Teacher | Sign in with the staff ID, set a new password | The teacher dashboard |
| Owner | Upload the student list (Upload staff / student list → Student list) | A login sheet: each student's URN and temporary password |
| Student | Sign in with the URN and the temporary password, choose a new password | Their timetable and syllabus within 2 minutes |
| HOD | Upload the mentor list | Preview, then students have mentors |
| Student | Ask for a medical leave **without** a document, then add one | "Document needed", then the mentor can approve |
| Teacher | Send a notice with a file | Students see it with a "New" mark; the teacher sees who has read it |
| Teacher | Start a video meeting; a student joins from a phone | Video and sound both ways |
| Anyone | Press the browser's Back button | The previous page, not a sign-out |
| Anyone on a shared computer | Sign in **without** ticking "Keep me signed in", close the browser, open it again | The sign-in page |
| Anyone | Enter a wrong password 6 times | "Too many wrong passwords. Try again in 10 minutes" |

Write down anything that confuses a person (even if it works): it is the most useful result of the test.
