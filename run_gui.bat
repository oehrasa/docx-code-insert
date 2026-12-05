@echo off
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" insert_code_gui.py
if errorlevel 1 (
  echo.
  echo Could not start the GUI. Try:
  echo   .venv\Scripts\python.exe insert_code_gui.py
  echo   py -3 insert_code_gui.py
  echo Make sure the venv has the dependencies: python -m pip install -r requirements.txt
  pause
)
