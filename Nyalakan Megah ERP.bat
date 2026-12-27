@echo off
title Nyalakan Megah ERP
cd /d "%~dp0"
echo Menyalakan Megah ERP...
netstat -ano | findstr LISTENING | findstr ":8000 " >nul || start "Megah ERP - Server" /min cmd /k backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
if not exist dist\index.html call npm run build
netstat -ano | findstr LISTENING | findstr ":4173 " >nul || start "Megah ERP - Website" /min cmd /k npm run preview -- --port 4173 --strictPort
curl -s -o nul --retry 40 --retry-connrefused --retry-delay 1 http://127.0.0.1:8000/api/health
curl -s -o nul --retry 40 --retry-connrefused --retry-delay 1 http://localhost:4173/
netstat -ano | findstr LISTENING | findstr ":4040 " >nul || start "Megah ERP - Link ngrok" /min cmd /k ngrok http 4173 --host-header=rewrite
echo.
echo Selesai. Di laptop ini: http://localhost:4173
echo Link publik ada di jendela "Megah ERP - Link ngrok".
echo Jangan tutup tiga jendela Megah ERP selama website dipakai.
start "" http://localhost:4173
timeout /t 15 >nul