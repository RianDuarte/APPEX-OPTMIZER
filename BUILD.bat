@echo off
title APEX OPTIMIZER — Build Script
color 0C

REM 🔥 Forçar uso da pasta do .bat
cd /d "%~dp0"

echo.
echo  =============================================================
echo         APEX OPTIMIZER - BUILD PARA .EXE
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
pip install pyinstaller psutil --quiet
if errorlevel 1 (
    echo  [ERRO] Falha ao instalar dependencias
    pause
    exit /b 1
)
echo  [OK] Dependencias instaladas
echo.

:: Compilar .exe
echo  [*] Compilando ApexOptimizer.exe...
echo  (Isso pode demorar 1-3 minutos...)
echo.

REM 🔥 Usa python -m para não depender do PATH
python -m PyInstaller ^
    --onefile ^
    --windowed ^
    --name "ApexOptimizer" ^
    --uac-admin ^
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
echo  [OK] ApexOptimizer.exe criado em: dist\ApexOptimizer.exe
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

if exist dist\ApexOptimizer.exe (
    explorer dist
)

pause