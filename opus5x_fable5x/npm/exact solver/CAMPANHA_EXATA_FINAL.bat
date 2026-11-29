@echo off
rem Exact SSP-NPM-I campaign for makespan and total flow time: 160 instances, 3600 s, 16 processes.
cd /d "%~dp0"
python -c "import scipy, numpy; print('scipy', scipy.__version__, 'numpy', numpy.__version__)"
if errorlevel 1 (echo. & echo scipy and numpy are required: pip install numpy scipy & pause & exit /b 1)
echo.
echo === makespan (about 15 min) ===
python exato16.py --obj fmax --ids todas --time 3600 --workers 16 --kernel-time 30 --ub-file reference/setI_ub_fmax_heur.json --tag final
if errorlevel 1 (echo. & echo the makespan campaign stopped with an error & pause & exit /b 1)
echo.
echo === total flow time (about 6 h) ===
python exato16.py --obj tft --ids todas --time 3600 --workers 16 --kernel-time 30 --ub-file reference/setI_ub_tft_heur.json --tag final
if errorlevel 1 (echo. & echo the TFT campaign stopped with an error & pause & exit /b 1)
echo.
echo === report ===
python exato16.py --relatorio --obj fmax --tag final
python exato16.py --relatorio --obj tft --tag final
pause
