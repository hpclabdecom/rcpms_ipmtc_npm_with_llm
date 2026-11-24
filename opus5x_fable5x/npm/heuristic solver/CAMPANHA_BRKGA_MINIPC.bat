@echo off
rem PX-EO at the BRKGA+VND time on SSP-NPM-I, mini-PC: rehearsal first, then the campaign (resumes; run it again at any time).
cd /d "%~dp0"
python campanha_brkga_minipc.py --rehearsal
if errorlevel 1 (
    echo.
    echo The rehearsal did not end with GO: the campaign was NOT started. Read the lines marked with !! above.
    pause
    exit /b 1
)
python campanha_brkga_minipc.py
echo.
echo Progress: python campanha_brkga_minipc.py --status     Report: python campanha_brkga_minipc.py --report
pause
