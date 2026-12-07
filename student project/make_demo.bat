@echo off
rem Builds the separate DEMO copy of Campus in server\demo: its own database, uploads and backups, full of demo data,
rem plus "Campus365 Demo Guide.xlsx" (every login + a checklist to try) and "upload samples". Your real campus.db is never touched.
rem Run it again any time to start the demo fresh.
cd /d "%~dp0server"
set DATABASE_URL=sqlite:///./demo/campus_demo.db
set UPLOAD_DIR=demo\uploads
set BACKUP_DIR=demo\backups
set COLLEGE_SYNC=0
python -m scripts.make_demo
if exist "demo\Campus365 Demo Guide.xlsx" start "" "demo"
pause
