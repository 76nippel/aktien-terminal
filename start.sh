#!/bin/sh
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv || { echo "FEHLER: python3 nicht gefunden"; exit 1; }
# jedes Mal pruefen: repariert eine abgebrochene Erstinstallation
.venv/bin/python -m pip install -q -r requirements.txt || { echo "FEHLER: Pakete nicht installiert. Internet pruefen oder .venv loeschen."; exit 1; }
.venv/bin/python app.py
