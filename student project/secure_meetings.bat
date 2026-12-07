@echo off
rem Gives the video meetings their own private key (instead of the development key that ships with the project).
rem Writes the same key to the app (server\.livekit_keys) and to the meeting server (tools\livekit\livekit.yaml).
rem Afterwards restart start_server.bat and start_meetings.bat.   To make a new key later:  secure_meetings.bat --force
cd /d "%~dp0server"
python -m scripts.secure_meetings %*
pause
