@echo off
setlocal
cd /d "%~dp0"

title Video Downloader Branco V10

echo.
echo ================================================
echo       Video Downloader Branco V10 - Iniciador
echo ================================================
echo.

if not exist "requirements.txt" (
    echo [ERRO] requirements.txt nao encontrado na pasta do programa.
    if /i not "%~1"=="--verificar" pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import sys, tkinter; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 (
    echo Criando ou reparando ambiente virtual .venv...
    py -3 -c "import sys, tkinter; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
    if errorlevel 1 (
        python -c "import sys, tkinter; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
        if errorlevel 1 (
            echo [ERRO] Instale Python 3.11 ou posterior com Tcl/Tk e o launcher py ou PATH.
            goto erro
        )
        python -m venv --upgrade .venv
    ) else (
        py -3 -m venv --upgrade .venv
    )
    if errorlevel 1 goto erro
)

echo Instalando/verificando dependencias...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --quiet -r requirements.txt
if errorlevel 1 goto erro
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto erro

echo.
set "CHECK_STATUS=0"
echo Verificando FFmpeg, JavaScript e EJS...
".venv\Scripts\python.exe" runtime_setup.py
if errorlevel 1 (
    set "CHECK_STATUS=1"
    echo [AVISO] Veja acima os recursos com dependencias ausentes.
)

echo.
echo Preparando integracao da extensao Brave / Chrome / Edge...
if /i "%~1"=="--verificar" (
    ".venv\Scripts\python.exe" setup_brave.py --no-open
) else (
    ".venv\Scripts\python.exe" setup_brave.py
)
if errorlevel 1 (
    set "CHECK_STATUS=1"
    echo [AVISO] Integracao nao registrada; modo publico continua disponivel.
)

echo.
if /i "%~1"=="--verificar" exit /b %CHECK_STATUS%
echo Abrindo o programa...
echo.
".venv\Scripts\python.exe" video_downloader_gui.py
if errorlevel 1 goto erro

exit /b 0

:erro
echo.
echo [ERRO] O programa fechou com erro. Veja as mensagens acima.
echo.
if /i not "%~1"=="--verificar" pause
exit /b 1
