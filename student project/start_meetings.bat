@echo off
rem Starts the video meeting server (LiveKit) used by Campus Meetings. Keep this window open while meetings are running.
cd /d "%~dp0tools\livekit"
echo Meeting server running on port 7880. Press Ctrl+C to stop.
livekit-server.exe --config livekit.yaml
