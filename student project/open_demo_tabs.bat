@echo off
rem Opens the demo (start_demo.bat must be running) with one browser tab per person, each already signed in, to try how they work together.
rem Every tab keeps its own sign-in. Close a tab to drop that person; Logout signs out only that tab.
set U=http://localhost:8100/?demo=
start "" "%U%owner@demo.campus365.in"
timeout /t 2 /nobreak >nul
start "" "%U%CSE-012"
timeout /t 1 /nobreak >nul
start "" "%U%CSE-001"
timeout /t 1 /nobreak >nul
start "" "%U%teacher@campus365.demo"
timeout /t 1 /nobreak >nul
start "" "%U%CSE-011"
timeout /t 1 /nobreak >nul
start "" "%U%ECE-005"
timeout /t 1 /nobreak >nul
start "" "%U%student@campus365.demo"
timeout /t 1 /nobreak >nul
start "" "%U%riya.demo@campus365.demo"
