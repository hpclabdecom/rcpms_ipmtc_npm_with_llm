@echo off
rem Exact SSP-NPM-I campaign for tool switches: 160 instances, 3600 s, 16 processes.
rem The search needs an upper bound per instance; it comes from PX-EO runs under TS (reference\setI_ub_ts_pxeo.json).
setlocal
cd /d "%~dp0"
set PY=python

echo === check 1/3: compiled kernel ===
%PY% -c "from npmx import Kernel; print('  npmx: ok')" || goto :error

echo === check 2/3: numpy and scipy ===
%PY% -c "import numpy, scipy; print('  numpy', numpy.__version__, '| scipy', scipy.__version__)" || (
  echo   numpy and scipy are recommended: pip install numpy scipy
)

echo === check 3/3: upper bounds from PX-EO ===
if not exist reference\setI_ub_ts_pxeo.json (
  echo   generating the upper bounds, about 1 h for the 160 instances
  %PY% gera_ub_setI_ts_pxeo.py --saida reference\setI_ub_ts_pxeo.json || goto :error
)
%PY% -c "import json;d=json.load(open('reference/setI_ub_ts_pxeo.json',encoding='utf-8'));assert len(d)==160,len(d);print('  upper bounds: 160 instances')" || goto :error

echo.
echo === campaign ===
%PY% exato16.py --obj ts --ids todas --time 3600 --workers 16 --kernel-time 30 ^
    --ub-file reference\setI_ub_ts_pxeo.json --tag final || goto :error

echo.
echo === report ===
%PY% exato16.py --obj ts --tag final --relatorio
%PY% mede_invariancia.py --fonte exato 2>nul
goto :end

:error
echo.
echo stopped; the campaign resumes when this file is run again.
exit /b 1

:end
endlocal
