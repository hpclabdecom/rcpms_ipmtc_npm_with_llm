@echo off
rem Exact makespan campaign on the 140 instances of Calmels (2022a): rehearsal, plan, campaign (resumes).
cd /d "%~dp0"
python -c "import scipy, numpy; print('scipy', scipy.__version__, 'numpy', numpy.__version__)"
if errorlevel 1 (echo. & echo scipy and numpy are required: pip install numpy scipy & pause & exit /b 1)
echo.
echo === rehearsal: one instance per group, seconds ===
python campanha_exata_calmels2022a.py --rehearsal
if errorlevel 1 (echo. & echo the rehearsal stopped with an error, see the message above & pause & exit /b 1)
echo.
python campanha_exata_calmels2022a.py --plan
echo.
echo === campaign: 140 instances, makespan, 16 processes, 3600 s (resumes where it stopped) ===
python campanha_exata_calmels2022a.py
if errorlevel 1 (echo. & echo the campaign stopped; run this file again to resume & pause & exit /b 1)
echo.
echo results: results\npm\calmels2022a\full_16w_minipc\w16_3600
pause
