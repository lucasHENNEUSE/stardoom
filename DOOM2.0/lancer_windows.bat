@echo off
REM ===================================================================
REM  STARDOOM - lancement sous Windows (souris capturee correctement)
REM  Double-cliquer sur ce fichier depuis l'explorateur Windows.
REM  (Sous WSL, la souris ne peut pas etre capturee : c'est une limite de WSL.)
REM ===================================================================
pushd "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    echo Python pour Windows est introuvable.
    echo Installe-le depuis https://www.python.org/downloads/ en cochant "Add Python to PATH",
    echo puis relance ce fichier.
    pause
    popd
    exit /b 1
)
echo Installation / verification des dependances...
py -3 -m pip install --user --quiet -r requirements.txt
echo Lancement de STARDOOM...
py -3 main.py
if errorlevel 1 pause
popd
