@echo off
rem Phat hanh phien ban moi: nhap dup tep nay. Gia tri mac dinh lay tu publish_settings.json.
rem Them tham so neu can, vi du:  publish.cmd --version 1.2.0 --force-restart
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if not exist ".venv_update\Scripts\python.exe" (
    echo Chua co moi truong ao .venv_update - xem update_app\README.md muc 3.
    pause
    exit /b 2
)
".venv_update\Scripts\python.exe" tools\publish.py %*
set CODE=%ERRORLEVEL%
pause
exit /b %CODE%
