@echo off
REM Build DotnetScanner.exe with PyInstaller (Windows)
setlocal
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :error
python tools\embed_readme.py
if errorlevel 1 goto :error
python -m PyInstaller --clean --noconfirm DotnetScanner.spec
if errorlevel 1 goto :error
echo.
echo Built: dist\DotnetScanner.exe
echo Note: the .exe asks for Administrator rights at startup (uac_admin)
echo so that deleting unused versions under Program Files works.
goto :end
:error
echo.
echo Build failed - see the errors above.
:end
pause
