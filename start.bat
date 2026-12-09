@echo off
chcp 65001 >nul
setlocal EnableExtensions
title MineScope
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "VENV_PY=%~dp0.venv\Scripts\python.exe"

if exist "%VENV_PY%" goto run

echo.
echo  Перший запуск: створюю середовище Python і встановлюю залежності.
echo  Це займе 2-5 хвилин, потрібен інтернет.
echo.

set "PY="
for %%V in (3.12 3.13 3.11 3.10) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,14) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY goto nopython

echo  Використовую: %PY%
%PY% -m venv .venv
if errorlevel 1 goto fail
"%VENV_PY%" -m pip install --upgrade pip >nul 2>nul
"%VENV_PY%" -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo.
echo  Готово, залежності встановлено.
echo.

:run
set "HAVE_FFMPEG="
where ffmpeg >nul 2>nul && set "HAVE_FFMPEG=1"
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" set "HAVE_FFMPEG=1"
if not defined HAVE_FFMPEG echo  [i] ffmpeg не знайдено - аналіз відеофайлів з компʼютера буде неповним. Встановити: winget install Gyan.FFmpeg

set "HAVE_OLLAMA="
where ollama >nul 2>nul && set "HAVE_OLLAMA=1"
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "HAVE_OLLAMA=1"
if not defined HAVE_OLLAMA echo  [i] Ollama не знайдено - AI-функції вимкнені, решта працює. Завантажити: https://ollama.com/download

"%VENV_PY%" -m minescope %*
if errorlevel 1 goto crashed
exit /b 0

:crashed
echo.
echo  [!] MineScope завершився з помилкою. Подробиці у файлі data\minescope.log
pause
exit /b 1

:nopython
echo  [!] Не знайдено Python 3.10 або новіший, рекомендовано 3.12.
echo      Встанови його командою:  winget install Python.Python.3.12
echo      або з https://www.python.org/downloads/ - постав галочку "Add python.exe to PATH".
echo      Потім запусти start.bat ще раз.
pause
exit /b 1

:fail
echo.
echo  [!] Не вдалося встановити залежності. Перевір інтернет і спробуй ще раз.
echo      Якщо не допоможе - видали теку .venv і запусти start.bat знову.
pause
exit /b 1
