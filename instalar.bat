@echo off
setlocal
cd /d "%~dp0"
if not exist "requirements.txt" goto pasta_incorreta

rem Reuse a working project environment, if present.
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
    if not errorlevel 1 goto dependencias
    goto ambiente_invalido
)
if exist ".venv" goto ambiente_invalido

rem Prefer python on PATH; only try the launcher if it actually works.
python -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 goto criar_python
py -3 -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 goto criar_launcher
goto python_ausente

:criar_python
python -m venv .venv
if errorlevel 1 goto erro_venv
goto dependencias

:criar_launcher
py -3 -m venv .venv
if errorlevel 1 goto erro_venv

:dependencias
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto erro_dependencias
".venv\Scripts\python.exe" -c "import tkinter, openpyxl, pyautogui, pyperclip, win32print"
if errorlevel 1 goto erro_dependencias
echo Instalacao concluida. Execute abrir_sistema.bat.
pause
exit /b 0

:pasta_incorreta
echo Arquivo requirements.txt nao encontrado. Extraia todo o projeto antes de instalar.
goto falha

:python_ausente
echo Python 3.10 ou superior nao localizado. Teste python --version no CMD.
goto falha

:ambiente_invalido
echo O ambiente .venv existente esta incompleto ou invalido.
echo Renomeie apenas a pasta .venv para .venv_antigo e execute instalar.bat novamente.
goto falha

:erro_venv
echo Falha ao criar o ambiente virtual. Veja o erro acima.
goto falha

:erro_dependencias
echo Falha ao instalar ou importar as dependencias. Veja o erro acima.

:falha
pause
exit /b 1
