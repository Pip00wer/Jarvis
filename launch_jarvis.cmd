@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

if "%~1"=="" (
    if exist ".venv\Scripts\pythonw.exe" (
        start "" ".venv\Scripts\pythonw.exe" -m jarvis.launcher --tray
        exit /b 0
    )
    echo Erreur : environnement .venv introuvable.
    echo Executez "uv sync" depuis la racine du depot puis relancez Jarvis.
    echo.
    pause
    exit /b 1
)

where uv >nul 2>nul
if errorlevel 1 (
    echo Erreur : uv est introuvable dans le PATH.
    echo Installez uv puis relancez Jarvis.
    echo.
    pause
    exit /b 1
)

uv run --offline --no-sync python -m jarvis.launcher %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo Jarvis s'est arrete avec le code %EXIT_CODE%.
    pause
)

exit /b %EXIT_CODE%
