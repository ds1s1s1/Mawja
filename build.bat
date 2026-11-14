@echo off
rem Builds dist\DS1-Router-Lock.exe

py -m pip install -r requirements.txt pyinstaller || exit /b 1

py -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name DS1-Router-Lock ^
  --icon assets\icon.ico ^
  --add-data "assets\icon.ico;assets" ^
  --collect-data customtkinter ^
  --collect-submodules tplinkrouterc6u ^
  run.py
