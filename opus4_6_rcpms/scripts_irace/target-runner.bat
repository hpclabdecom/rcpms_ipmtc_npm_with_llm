@echo off
setlocal
set "PROJECT_ROOT=%~dp0.."
if "%PYTHON_EXE%"=="" set "PYTHON_EXE=python"
"%PYTHON_EXE%" "%PROJECT_ROOT%\code\irace-runner.py" %*
set "EXIT_CODE=%ERRORLEVEL%"
endlocal & exit /b %EXIT_CODE%

