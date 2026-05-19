@echo off
setlocal enableextensions
title APPEX OPTIMIZER - Build Script
color 0C

set "ROOT=%~dp0"
pushd "%ROOT%"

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

:: Compilar .exe
echo  [*] Compilando AppexOptimizer.exe...
echo  (Isso pode demorar 1-3 minutos...)
echo.

set "APP_ICON_ARG="
if exist "%ROOT%assets\apex_optimize_logo.ico" set "APP_ICON_ARG=--icon %ROOT%assets\apex_optimize_logo.ico"
if not defined APP_ICON_ARG if exist "%ROOT%assets\appex_logo.ico" set "APP_ICON_ARG=--icon %ROOT%assets\appex_logo.ico"

set "APP_DATA_ARGS="
if exist "%ROOT%assets" set "APP_DATA_ARGS=%APP_DATA_ARGS% --add-data %ROOT%assets;assets"
if exist "%ROOT%tools\lhm_bridge\publish" set "APP_DATA_ARGS=%APP_DATA_ARGS% --add-data %ROOT%tools\lhm_bridge\publish;tools\lhm_bridge\publish"

REM Usa python -m para nao depender do PATH
python -m PyInstaller ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "AppexOptimizer" ^
    --uac-admin ^
    %APP_ICON_ARG% ^
    %APP_DATA_ARGS% ^
    --noconfirm ^
    main.py

if errorlevel 1 (
    echo.
    echo  [ERRO] Falha na compilacao!
    pause
    exit /b 1
)

echo.
echo  ============================================================
echo  [OK] AppexOptimizer.exe criado em: dist\AppexOptimizer.exe
echo  ============================================================
echo.

if exist dist\AppexOptimizer.exe if not defined APPEX_SKIP_OPEN_DIST (
    explorer dist
)

popd
if not defined APPEX_SKIP_OPEN_DIST pause