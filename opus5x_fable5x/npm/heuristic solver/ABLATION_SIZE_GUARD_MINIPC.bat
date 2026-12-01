@echo off
rem Size guard of the PX-EO selector (TFT, 24 evaluation instances of SSP-NPM-II, arms JT_MIN 6000 and 0, 3 seeds).
rem Mini-PC, 16 workers, about 3 h 23 min of budget. Resumes where it stopped: run it again at any time.
cd /d "%~dp0"
python ablation_size_guard.py --preflight
if errorlevel 1 (
    echo.
    echo The preflight did not end with READY: the experiment was NOT started.
    pause
    exit /b 1
)
python ablation_size_guard.py --run
echo.
echo Report again at any time: python ablation_size_guard.py --report
pause
