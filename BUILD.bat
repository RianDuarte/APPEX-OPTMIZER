@echo off
title APPEX OPTIMIZER — Build Script
color 0C

REM 🔥 Forçar uso da pasta do .bat
cd /d "%~dp0"

echo.
echo  =============================================================
echo         APPEX OPTIMIZER - BUILD PARA .EXE
echo         Este script instala e compila o app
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
pip install -r requirements.txt --quiet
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
if exist "assets\apex_optimize_logo.ico" set "APP_ICON_ARG=--icon assets\apex_optimize_logo.ico"
if exist "apex_optimize_logo.ico" set "APP_ICON_ARG=--icon apex_optimize_logo.ico"
if exist "assets\appex_logo.ico" set "APP_ICON_ARG=--icon assets\appex_logo.ico"
if exist "appex_logo.ico" set "APP_ICON_ARG=--icon appex_logo.ico"

set "APP_LOGO_DATA_ARG="
if exist "assets\apex_optimize_logo_transparent.png" set "APP_LOGO_DATA_ARG=--add-data assets\apex_optimize_logo_transparent.png;assets"
if exist "apex_optimize_logo_transparent.png" set "APP_LOGO_DATA_ARG=--add-data apex_optimize_logo_transparent.png;."
if exist "assets\apex_optimize_logo.png" set "APP_LOGO_DATA_ARG=--add-data assets\apex_optimize_logo.png;assets"
if exist "apex_optimize_logo.png" set "APP_LOGO_DATA_ARG=--add-data apex_optimize_logo.png;."
if exist "assets\appex_logo.png" set "APP_LOGO_DATA_ARG=--add-data assets\appex_logo.png;assets"
if exist "appex_logo.png" set "APP_LOGO_DATA_ARG=--add-data appex_logo.png;."

set "APP_WINDOW_ICONS_DATA_ARG="
if exist "assets\icones.png" set "APP_WINDOW_ICONS_DATA_ARG=--add-data assets\icones.png;assets"
if exist "icones.png" set "APP_WINDOW_ICONS_DATA_ARG=--add-data icones.png;."

REM 🔥 Usa python -m para não depender do PATH
python -m PyInstaller ^
    --onefile ^
    --windowed ^
    --name "AppexOptimizer" ^
    --uac-admin ^
    %APP_ICON_ARG% ^
    %APP_LOGO_DATA_ARG% ^
    %APP_WINDOW_ICONS_DATA_ARG% ^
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

echo  [*] Procurando backend de sensores para copiar para dist...
set "SENSOR_EXE="
set "SENSOR_DIR="
for %%F in ("LibreHardwareMonitor.exe" "OpenHardwareMonitor.exe" "LibreHardwareMonitorUI.exe") do (
    if exist "%%~fF" set "SENSOR_EXE=%%~fF"
    if not defined SENSOR_EXE if exist "assets\%%~F" set "SENSOR_EXE=%cd%\assets\%%~F"
)

if exist "assets\LibreHardwareMonitor\LibreHardwareMonitor.exe" set "SENSOR_DIR=%cd%\assets\LibreHardwareMonitor"
if not defined SENSOR_DIR if exist "LibreHardwareMonitor\LibreHardwareMonitor.exe" set "SENSOR_DIR=%cd%\LibreHardwareMonitor"

if defined SENSOR_EXE (
    echo  [OK] Backend encontrado: %SENSOR_EXE%
    copy /Y "%SENSOR_EXE%" "dist\" >nul
    if errorlevel 1 (
        echo  [AVISO] Nao foi possivel copiar o backend para dist.
    ) else (
        echo  [OK] Backend copiado para dist\
    )
) else (
    echo  [AVISO] Nenhum backend de sensores foi encontrado.
    echo  Coloque LibreHardwareMonitor.exe ou OpenHardwareMonitor.exe na pasta do projeto ou em assets\
)

if defined SENSOR_DIR (
    echo  [OK] Copiando pasta de sensores: %SENSOR_DIR%
    if not exist "dist\LibreHardwareMonitor" mkdir "dist\LibreHardwareMonitor"
    xcopy /E /I /Y "%SENSOR_DIR%\*" "dist\LibreHardwareMonitor\" >nul
    if errorlevel 1 (
        echo  [AVISO] Nao foi possivel copiar a pasta de sensores.
    ) else (
        echo  [OK] Pasta de sensores copiada para dist\LibreHardwareMonitor
    )
)

if exist dist\AppexOptimizer.exe (
    explorer dist
)

pause