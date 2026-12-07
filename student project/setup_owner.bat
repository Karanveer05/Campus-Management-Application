@echo off
rem Registers the college and its one owner (run this once). It asks for the college's official details.
cd /d "%~dp0server"
python -m scripts.setup_owner %*
pause
