@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || goto incomplete
if not exist "pyproject.toml" goto incomplete
if not exist "uv.lock" goto incomplete
if not exist "src\tallydiff\__main__.py" goto incomplete

echo TallyDiff - Local reconciliation
echo.
echo The first start may download Python and the packages TallyDiff needs.
echo Keep this window open while you work. Save your review before closing it.
echo.
set "TD_UV="
for %%I in (uv.exe) do set "TD_UV=%%~$PATH:I"
if defined TD_UV goto launch
set "TD_UV=%USERPROFILE%\.local\bin\uv.exe"
if exist "%TD_UV%" goto launch
set "TD_UV=%LOCALAPPDATA%\Microsoft\WinGet\Links\uv.exe"
if exist "%TD_UV%" goto launch

echo TallyDiff needs uv to set up Python and its packages.
set "TD_WINGET=%LOCALAPPDATA%\Microsoft\WindowsApps\winget.exe"
if not exist "%TD_WINGET%" goto missing
"%SystemRoot%\System32\choice.exe" /C YN /M "Install uv with Windows Package Manager now?"
if errorlevel 2 goto missing
if not errorlevel 1 goto missing
"%TD_WINGET%" install --id=astral-sh.uv -e --source winget || goto missing
if exist "%TD_UV%" goto launch
echo Please reopen Start TallyDiff so Windows can find the newly installed uv.
pause
exit /b 0

:launch
echo Starting TallyDiff. Your browser should open when the app is ready.
"%TD_UV%" run --locked --no-dev python -I -m tallydiff --open-browser && exit /b 0
echo.
echo TallyDiff stopped. Check the message above and your internet connection
echo if this was the first start. Use a writable folder for the extracted files.
goto failed

:missing
echo Install uv using the Windows instructions at
echo https://docs.astral.sh/uv/getting-started/installation/
echo Then reopen Start TallyDiff.
goto failed

:incomplete
echo Extract the entire TallyDiff ZIP before starting the app.
echo Open Start TallyDiff in the folder that contains uv.lock.

:failed
pause
exit /b 1
