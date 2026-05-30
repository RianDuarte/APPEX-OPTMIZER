@echo off
setlocal enableextensions
title APPEX OPTIMIZER - Build Script
color 0C

set "ROOT=%~dp0"
pushd "%ROOT%"

taskkill /f /im AppexOptimizer.exe >nul 2>&1

if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo  =============================================================
echo.

:: Verificar Python
python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERRO] Python nao encontrado!
    echo  Instale Python 3.9+ em https://python.org
    echo  IMPORTANTE: Marque "Add Python to PATH" na instalacao!
    pause
    exit /b 1
)

echo  [OK] Python encontrado
python --version

:: Verificar pip
pip --version >nul 2>&1
if errorlevel 1 (
    echo  [ERRO] pip nao encontrado!
    pause
    exit /b 1
)

echo  [OK] pip encontrado
echo.

:: Instalar dependências
echo  [*] Instalando dependencias...
python -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo  [ERRO] Falha ao instalar dependencias
    pause
    exit /b 1
)
echo  [OK] Dependencias instaladas
echo.

:: Compile using PyInstaller (onefile) to produce AppexOptimizer.exe and LicenseGenerator.exe
echo  [*] Compilando AppexOptimizer.exe com PyInstaller (onefile)...
echo.

:: Use the active python/venv
set PY=python

echo  [*] Building AppexOptimizer (main.py)...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --add-data "assets;assets" --add-binary "tools\lhm_bridge\publish\lhm_bridge.exe;tools\lhm_bridge\publish" --icon "assets\apex_optimize_logo.ico" --name "AppexOptimizer" main.py
if errorlevel 1 (
    echo.
    echo  [ERRO] Falha na compilacao com PyInstaller (AppexOptimizer)!
    pause
    exit /b 1
)

echo  [*] Building LicenseGenerator (license_generator_gui.py)...
if exist "%ROOT%license_generator_gui.py" (
    %PY% -m PyInstaller --noconfirm --clean --onefile --windowed --add-data "assets;assets" --add-binary "tools\lhm_bridge\publish\lhm_bridge.exe;tools\lhm_bridge\publish" --icon "assets\apex_optimize_logo.ico" --name "LicenseGenerator" license_generator_gui.py
    if errorlevel 1 (
        echo.
        echo  [ERRO] Falha na compilacao com PyInstaller (LicenseGenerator)!
        pause
        exit /b 1
    )
) else (
    echo  [WARN] license_generator_gui.py nao encontrado; pulando gerador.
)

:: Move produced EXE(s) to project root
if exist "%ROOT%dist\AppexOptimizer.exe" (
    copy /y "%ROOT%dist\AppexOptimizer.exe" "%ROOT%AppexOptimizer.exe" >nul
    echo  [OK] AppexOptimizer.exe criado em %ROOT%
) else (
    echo  [ERRO] dist\AppexOptimizer.exe nao encontrado apos o build.
    pause
    exit /b 1
)
if exist "%ROOT%dist\LicenseGenerator.exe" (
    copy /y "%ROOT%dist\LicenseGenerator.exe" "%ROOT%LicenseGenerator.exe" >nul
    echo  [OK] LicenseGenerator.exe criado em %ROOT% (developer only)
) else (
    echo  [WARN] dist\LicenseGenerator.exe nao encontrado; talvez o gerador nao foi construído.
)

echo  ============================================================
echo  [OK] AppexOptimizer.exe criado na raiz do projeto
echo  ============================================================
echo.

if exist "AppexOptimizer.exe" if not defined APPEX_SKIP_OPEN_DIST (
    start "" "%ROOT%AppexOptimizer.exe"
)

popd
if not defined APPEX_SKIP_OPEN_DIST pause