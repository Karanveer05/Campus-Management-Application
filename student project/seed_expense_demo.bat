@echo off
rem Adds demo classmates and demo expense groups so the Expenses > Groups page has something to try.
rem Re-run with --reset to rebuild them:   seed_expense_demo.bat --reset
rem Remove them completely:                seed_expense_demo.bat --remove
rem For a specific student:                seed_expense_demo.bat you@example.com
cd /d "%~dp0server"
python -m scripts.seed_expense_demo %*
pause
