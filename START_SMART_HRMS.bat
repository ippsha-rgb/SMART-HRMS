PS C:\Users\HP\Desktop\smart-hrms> npm run dev
npm error code ENOENT
npm error syscall open
npm error path C:\Users\HP\Desktop\smart-hrms\package.json
npm error errno -4058
npm error enoent Could not read package.json: Error: ENOENT: no such file or directory, open 'C:\Users\HP\Desktop\smart-hrms\package.json'
npm error enoent This is related to npm not being able to find a file.
npm error enoent
npm error A complete log of this run can be found in: C:\Users\HP\AppData\Local\npm-cache\_logs\2026-12-21T17_00_28_859Z-debug-0.log
PS C:\Users\HP\Desktop\smart-hrms> @echo off
title Smart HRMS Local Server
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_local_demo.ps1"
if errorlevel 1 pause
