@echo off
title Sistema de Backups - APIShoes
color 0A
echo ===================================================
echo               GENERADOR DE BACKUPS                 
echo             (Seguridad de Datos JFStore)           
echo ===================================================
echo.
echo Iniciando proceso de copia segura...
cd /d "C:\Users\LENOVO\Desktop\APIShoes"
python backup_db.py
if %errorlevel% neq 0 (
    color 0C
    echo.
    echo Ocurrio un error al generar el backup.
    pause
    exit /b %errorlevel%
)
echo.
echo El backup ha sido guardado en C:\Backups_APIShoes\
echo (Si configuro Google Drive o OneDrive, el archivo ya se esta subiendo a la nube).
echo.
pause
