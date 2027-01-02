@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Execute iniciar.bat primeiro para preparar o ambiente.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m unittest discover -s tests -v
set "result=%errorlevel%"
if not "%result%"=="0" (
    echo Testes Python falharam.
    pause
    exit /b %result%
)
where node >nul 2>&1
if not errorlevel 1 (
    node --test tests/test_extension.js
    if errorlevel 1 (
        echo Testes da extensao falharam.
        pause
        exit /b 1
    )
) else (
    echo Node indisponivel; testes JavaScript nao executados.
)
echo Testes Python concluidos.
pause
