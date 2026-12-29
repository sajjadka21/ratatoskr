@echo off
rem Puts Ratatoskr on GitHub as sajjadka21/ratatoskr (private at first).
rem Keep this file and ratatoskr.bundle together and double-click it.
setlocal
cd /d "%~dp0"

if not exist ratatoskr.bundle (
  echo ratatoskr.bundle is missing next to this file.
  exit /b 1
)
if exist "..\ratatoskr" (
  echo The folder ..\ratatoskr already exists. Rename or delete it first.
  exit /b 1
)

git clone ratatoskr.bundle "..\ratatoskr" || exit /b 1
set "SIGNKEY=%CD%\.signing\ratatosk-updater.key"
if exist "%CD%\.signing" xcopy /e /i /y "%CD%\.signing" "..\ratatoskr\.signing" >nul
cd /d "..\ratatoskr" || exit /b 1
git checkout -B main >nul 2>&1
git remote remove origin

where gh >nul 2>nul
if errorlevel 1 goto manual
gh auth status >nul 2>nul
if errorlevel 1 goto manual

gh repo create sajjadka21/ratatoskr --private --source . --remote origin --push --description "Ratatoskr: a fast, local-first, Persian-first download manager for Windows and Android."
if errorlevel 1 exit /b 1
if exist "%SIGNKEY%" (
  gh secret set TAURI_SIGNING_PRIVATE_KEY --repo sajjadka21/ratatoskr < "%SIGNKEY%"
  echo The update-signing secret was added.
) else (
  echo No .signing\ratatosk-updater.key found here: add the TAURI_SIGNING_PRIVATE_KEY secret yourself.
)
goto done

:manual
echo.
echo The GitHub CLI (gh) is not installed or not signed in.
echo 1. On github.com create an EMPTY repository named ratatoskr (no README, no license).
echo 2. Press any key here to push.
pause >nul
git remote add origin https://github.com/sajjadka21/ratatoskr.git
git push -u origin main || exit /b 1
echo Then add the secret TAURI_SIGNING_PRIVATE_KEY (see RELEASING.md).

:done
echo.
echo From now on work in D:\project\ratatoskr (the old folder can stay as a backup).
echo Done: https://github.com/sajjadka21/ratatoskr
endlocal
