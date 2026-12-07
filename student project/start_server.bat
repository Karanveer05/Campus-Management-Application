@echo off
rem Starts the Campus at http://localhost:8000
rem Change the invite code below; teachers must enter it when they sign up.
set TEACHER_INVITE_CODE=teacher2026
rem Settings for real use (HTTPS, email, SMS, closing teacher sign-up) go in production_settings.bat: copy production_settings.example.bat and fill it in.
if exist "%~dp0production_settings.bat" call "%~dp0production_settings.bat"
rem The sign-in key is made at random on the first start and kept in server\.jwt_secret (set JWT_SECRET to use your own).
rem Video meetings need the LiveKit server too: it opens in its own window.
if exist "%~dp0tools\livekit\livekit-server.exe" start "Campus meetings" /min cmd /c "%~dp0start_meetings.bat"
cd /d "%~dp0server"
python -m pip install -q -r requirements.txt
start "" http://localhost:8000
python -m uvicorn app.main:app --port 8000
