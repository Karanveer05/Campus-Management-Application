@echo off
rem Adds demo teachers, students, timetables, attendance, exams, etc. so every page has data.
rem Re-run with --reset to wipe and rebuild the demo data:  seed_demo.bat --reset
cd /d "%~dp0server"
python -m scripts.seed_demo %*
pause
