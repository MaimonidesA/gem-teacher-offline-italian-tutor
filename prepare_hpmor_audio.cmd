@echo off
setlocal
pushd "%~dp0" || exit /b 1
echo Optional - prepare all six Italian HPMOR books with Nicola.
echo Start Parliamo first. This takes several hours and about 13 GB of disk space.
echo You can close this window now to cancel. Completed pages are reused on restart.
pause
call docker compose --project-name gemma-teacher-portable --file compose.yaml exec -T app python -u scripts/prepare_story_audio.py --book hpmor --voice nicola --workers 1
set "result=%errorlevel%"
popd
if "%result%"=="0" (
    echo Your six audiobooks are ready in Story Time.
) else (
    echo Audio preparation did not finish. Check that Parliamo is running and the books and Nicola are installed.
    echo Read the error above, then run this file again to resume.
)
pause
exit /b %result%
