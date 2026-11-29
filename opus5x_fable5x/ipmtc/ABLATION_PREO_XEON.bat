@echo off
rem Ablation of PR-EO v2 on the Xeon: rehearsal, prefix benchmark (two minutes), then the runs (resumes; run it again at any time).
cd /d "%~dp0"
rem Rebuild the instance inventory cache from this copy of the repository (seconds).
if exist "reference\.inventory_ipmtc_ii.csv" del /q "reference\.inventory_ipmtc_ii.csv"
python ablation_preo.py --rehearsal
if errorlevel 1 (
    echo.
    echo The rehearsal did not end with GO: the ablation was NOT started. Read the lines marked with !! above.
    pause
    exit /b 1
)
if not exist "..\..\results\ipmtc\opus5\ablation_44w_xeon\prefix_reuse_xeon.done" (
    python prefix_reuse_benchmark.py
    if not errorlevel 1 echo done> "..\..\results\ipmtc\opus5\ablation_44w_xeon\prefix_reuse_xeon.done"
)
python ablation_preo.py
echo.
echo Progress: python ablation_preo.py --status     Report: python ablation_preo.py --report
pause
