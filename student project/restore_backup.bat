@echo off
rem Puts a backup in place of the database. CLOSE THE APP FIRST (the black server window).
rem You can type the backup's file name from the server\backups folder, or drag a backup file onto this window.
cd /d "%~dp0server"
if "%~1"=="" (
  set /p F=Backup file name or path: 
) else (
  set F=%~1
)
python -m scripts.restore_backup "%F%"
pause
