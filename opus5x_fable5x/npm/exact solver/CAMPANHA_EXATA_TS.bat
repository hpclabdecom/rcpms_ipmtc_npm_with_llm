@echo off
setlocal

cd /d "%~dp0"
set PY=python

echo === pre-voo 1/4: kernel compilado ===
%PY% -c "from npmx import Kernel; print('  npmx: ok')" || goto :erro

echo === pre-voo 2/4: numpy e scipy ===
%PY% -c "import numpy, scipy; print('  numpy', numpy.__version__, '| scipy', scipy.__version__)" || (
  echo   AVISO: sem scipy/numpy as cotas ficam mais fracas.  Para ts a cota
  echo   afetada e a de TFT, que nao se aplica -- mas instale se puder:
  echo       pip install scipy
)

echo === pre-voo 3/4: cota superior APERTADA (PX-EO) ===
if not exist reference\setI_ub_ts_pxeo.json (
  echo   ausente: gerando agora -- cerca de 1 h para as 160
  %PY% gera_ub_setI_ts_pxeo.py || goto :erro
)
%PY% -c "import json;d=json.load(open('reference/setI_ub_ts_pxeo.json',encoding='utf-8'));assert len(d)==160,len(d);print('  cota superior: 160 instancias, ok')" || goto :erro

echo === pre-voo 4/4: manifesto anterior compativel ===
%PY% -c "import json,os;from paths import RESULTS;p=os.path.join(RESULTS,'protocol_setI_exato_ts_final.json');print('  novo' if not os.path.exists(p) else '  existente, hash '+json.load(open(p,encoding='utf-8'))['hash'])"

echo.
echo === campanha: 160 instancias, 3600 s cada, 16 processos ===
echo     Sem cota superior o solver SALTA a instancia -- por isso --ub-file
echo     e obrigatorio aqui: nao ha valor publicado para ts.
echo     A cota vem do PX-EO, como no fmax e no TFT ela vem do heuristico.
echo.
%PY% exato16.py --obj ts --ids todas --time 3600 --workers 16 --kernel-time 30 ^
    --ub-file reference\setI_ub_ts_pxeo.json --tag final || goto :erro

echo.
echo === relatorio ===
%PY% exato16.py --obj ts --tag final --relatorio
%PY% mede_invariancia.py --fonte exato 2>nul

echo.
echo Terminado.
goto :fim

:erro
echo.
echo FALHOU no pre-voo ou na campanha.  Nada foi perdido: a campanha e retomavel.
exit /b 1

:fim
endlocal

