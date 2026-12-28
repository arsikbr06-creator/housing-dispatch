@echo off
cd /d "%~dp0"
chcp 65001 >nul
py -3 -X utf8 run.py test
pause
