@echo off
cd /d "%~dp0"
python -c "import scipy, numpy; print('scipy', scipy.__version__, 'numpy', numpy.__version__)"
if errorlevel 1 (echo. & echo FALTA SCIPY/NUMPY -- rode: pip install scipy & pause & exit /b 1)
echo.
echo === makespan (~15 min) ===
python exato16.py --obj fmax --ids todas --time 3600 --workers 16 --kernel-time 30 --ub-file reference/setI_ub_fmax_heur.json --tag final
if errorlevel 1 (echo. & echo o makespan parou com erro -- leia a mensagem acima & pause & exit /b 1)
echo.
echo === TFT (~6 h) ===
python exato16.py --obj tft --ids todas --time 3600 --workers 16 --kernel-time 30 --ub-file reference/setI_ub_tft_heur.json --tag final
if errorlevel 1 (echo. & echo o TFT parou com erro -- leia a mensagem acima & pause & exit /b 1)
echo.
echo === relatorio ===
python exato16.py --relatorio --obj fmax --tag final
python exato16.py --relatorio --obj tft --tag final
echo.
echo campanha exata final concluida
pause

