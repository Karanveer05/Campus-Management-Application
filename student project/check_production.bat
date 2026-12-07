@echo off
rem Is this installation ready for real use? Prints what is fine, what to look at, and what must be fixed before going live.
rem It reads the same settings the server uses (production_settings.bat, if you made one).
cd /d "%~dp0server"
rem The same default as start_server.bat, so the check sees what the server will see.
set TEACHER_INVITE_CODE=teacher2026
if exist "%~dp0production_settings.bat" call "%~dp0production_settings.bat"
python -m scripts.preflight
pause
