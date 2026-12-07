@echo off
rem Adds demo HODs, teachers, students, attendance, results, leave, mentors, notices and a backup so every owner page has data.
rem Re-make it:   seed_owner_demo.bat --reset        Remove it:   seed_owner_demo.bat --remove
cd /d "%~dp0server"
python -m scripts.seed_owner_demo %*
pause
