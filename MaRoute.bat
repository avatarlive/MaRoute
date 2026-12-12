@echo off
chcp 65001 >nul
cd /d "%~dp0"
title MaRoute
if not exist .venv\Scripts\python.exe (
  echo Premiere installation...
  python -m venv .venv || goto erreur
  .venv\Scripts\python -m pip install -q -r requirements.txt || goto erreur
)
if not exist assets\buisson_searsia_lucida.png (
  echo Telechargement des textures et des arbres, environ 400 Mo...
  .venv\Scripts\python assets.py || goto erreur
)
.venv\Scripts\python serveur.py
pause
exit /b
:erreur
echo Installation impossible : verifie que Python et Blender sont installes.
pause
