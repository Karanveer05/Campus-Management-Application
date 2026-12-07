@echo off
rem Runs the DEMO copy (built by make_demo.bat) at http://localhost:8100, next to the real app on port 8000. Logins are in server\demo\Campus365 Demo Guide.xlsx.
rem Phones on the same Wi-Fi can open it too: the address is shown below (allow Python through the Windows firewall if asked).
cd /d "%~dp0server"
if not exist "demo\campus_demo.db" (
  echo The demo is not built yet. Run make_demo.bat first.
  pause
  exit /b 1
)
set DATABASE_URL=sqlite:///./demo/campus_demo.db
set UPLOAD_DIR=demo\uploads
set BACKUP_DIR=demo\backups
set COLLEGE_SYNC=0
set DEMO_MODE=1
set TEACHER_INVITE_CODE=teacher2026
set JWT_SECRET=campus365-demo-only-secret-not-for-real-use-0123456789
echo.
echo  On this computer:            http://localhost:8100
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.PrefixOrigin -in 'Dhcp','Manual' -and $_.IPAddress -notlike '169.*' } | Select-Object -First 1).IPAddress"`) do echo  On your phone (same Wi-Fi):  http://%%i:8100
echo.
start "" http://localhost:8100
echo  To open every demo person in their own tab: double-click open_demo_tabs.bat
echo.
python -m uvicorn app.main:app --host 0.0.0.0 --port 8100
