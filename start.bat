@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Agent Company - Mohamed
py run.py
if errorlevel 1 python run.py
pause
