@echo off
rem THE SETTINGS FOR REAL USE.
rem Copy this file to production_settings.bat (same folder), remove the "rem " in front of the lines you need, and fill in your own values.
rem start_server.bat and check_production.bat read production_settings.bat automatically. Never share that file: it holds passwords.

rem --- HTTPS (the encryption is done by a proxy such as Caddy in front of the app: see DEPLOY.md) ---
rem set FORCE_HTTPS=1
rem set TRUST_PROXY=1

rem --- Email: the codes for password reset and two-step sign-in (the owner can also fill this in under Owner > Email setup) ---
rem set MAIL_PROVIDER=smtp
rem set MAIL_HOST=smtp.your-college.edu
rem set MAIL_PORT=587
rem set MAIL_USER=noreply@your-college.edu
rem set MAIL_PASSWORD=
rem set MAIL_FROM=Campus ^<noreply@your-college.edu^>

rem --- SMS through Twilio (optional) ---
rem set SMS_PROVIDER=twilio
rem set TWILIO_ACCOUNT_SID=
rem set TWILIO_AUTH_TOKEN=
rem set TWILIO_FROM=+1...

rem --- Video meetings: the address browsers use (wss:// when the site is https) ---
rem set LIVEKIT_PUBLIC_URL=wss://meet.your-college.edu

rem --- Teachers: start_server.bat sets a simple invite code for teacher self-sign-up. For real use close it, so only staff the owner uploads can sign in ---
rem set TEACHER_INVITE_CODE=
