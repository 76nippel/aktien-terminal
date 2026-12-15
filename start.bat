@echo off
cd /d "%~dp0"
rem Neueste Version von GitHub holen, dann diese Datei neu starten (sie kann sich beim Update selbst geaendert haben).
rem Ohne git, ohne Internet oder bei ZIP-Download geht es einfach mit dem vorhandenen Stand weiter.
if exist .git if not "%~1"=="updated" (git pull --ff-only || echo Hinweis: Update nicht moeglich, starte vorhandenen Stand.& "%~f0" updated)
rem py-Launcher bevorzugen, sonst python
set PY=py
where py >nul 2>nul || set PY=python
if not exist .venv\Scripts\python.exe (
  %PY% -m venv .venv || goto nopython
)
rem jedes Mal pruefen: repariert eine abgebrochene Erstinstallation, dauert sonst nur Sekunden
.venv\Scripts\python -m pip install -q -r requirements.txt || goto nopip
.venv\Scripts\python app.py
pause
exit /b

:nopython
echo FEHLER: Python nicht gefunden. Installiere Python 3.10+ von python.org und hake "Add to PATH" an.
pause
exit /b 1

:nopip
echo FEHLER: Pakete konnten nicht installiert werden. Internetverbindung pruefen und start.bat erneut starten.
echo Hilft das nicht: Ordner .venv loeschen und start.bat erneut starten.
pause
exit /b 1
