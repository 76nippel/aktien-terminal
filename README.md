# Clausburg Terminal

Lokale Aktien-Analyse im Terminal-Look. Läuft auf deinem PC (http://127.0.0.1:5000) und ist im Heim-WLAN auch vom iPad erreichbar, Daten kommen kostenlos von Yahoo Finance.

## Starten
Voraussetzung: Python 3.10+ (python.org, beim Installieren „Add to PATH" anhaken).

- **Windows:** `start.bat` doppelklicken
- **Mac/Linux:** `./start.sh`

Beim ersten Start werden die Pakete installiert, danach öffnet sich der Browser.
Ticker eingeben (z.B. `AAPL`, `MSFT`, deutsche Aktien mit `.DE`: `SAP.DE`, `ALV.DE`) und Enter.
`F2` legt die Aktie auf die Watchlist, `F5` lädt neu.

## Startseite
Beim Öffnen zeigt das Terminal drei Tabellen: links **KAUFEN**, Mitte **BEOBACHTEN**, rechts **NICHT KAUFEN**.
Bewertet werden die Aktien aus `startseite.txt` (mit Editor öffnen, ein Ticker pro Zeile) plus deine Watchlist.
Klick auf eine Aktie öffnet die Analyse, `Esc` oder Klick auf „CLAUSBURG“ führt zurück. Ergebnisse werden 1 Stunde gemerkt, `F5` lädt neu.

## Vom iPad öffnen
1. `start.bat` am PC starten. Im schwarzen Fenster steht eine Zeile `Am iPad: http://192.168.…:5000`.
2. Beim ersten Mal fragt die Windows-Firewall, ob Python im Netzwerk kommunizieren darf: nur **Private Netzwerke** anhaken, **nicht** Öffentliche, dann „Zugriff zulassen“.
3. Auf dem iPad (im selben WLAN) diese Adresse in Safari eingeben. Tipp: Teilen → „Zum Home-Bildschirm“.

Das Terminal ist dann für alle Geräte in deinem WLAN erreichbar, solange das Fenster am PC offen ist.

## Automatische Updates (Windows, einmalig einrichten)
Wenn der Ordner per git geholt wurde, lädt `start.bat` bei jedem Start die neueste Version von GitHub.

1. Git installieren: https://git-scm.com/download/win , alles mit „Next“ bestätigen.
2. Windows-Taste drücken, `cmd` eingeben, Enter.
3. Diese Zeile einfügen und Enter drücken:
   `cd /d %USERPROFILE% && git clone https://github.com/76nippel/aktien-terminal && explorer aktien-terminal`
4. Beim ersten Mal öffnet sich ein GitHub-Anmeldefenster: „Sign in with your browser“ klicken und bestätigen.
5. Der neue Ordner öffnet sich. Ab jetzt dort `start.bat` starten (Tipp: Rechtsklick → „Verknüpfung erstellen“ und die Verknüpfung auf den Desktop ziehen). Den alten ZIP-Ordner kannst du löschen.

## Wie das Signal entsteht
Jede Kennzahl bekommt 0–1 Punkte, jeder Bereich 0–100:

| Bereich | Gewicht | Inhalt |
|---|---|---|
| Quartalszahlen | 30% | Umsatz-/EPS-Wachstum YoY, Margen und Trend, Free Cashflow, Gewinnqualität, Verschuldung, Liquidität |
| Bewertung | 30% | KGV, Forward-KGV, PEG, KBV, EV/EBITDA, FCF-Rendite, DCF-Sicherheitsmarge, Graham-Zahl, Analysten-Kursziel |
| Quant/Technik | 25% | Piotroski F-Score, Altman Z, Momentum 12-1, Trend SMA50/200, RSI, Volatilität, Sharpe, Max Drawdown, Beta |
| News | 15% | Stimmung der aktuellen Schlagzeilen (Stichwortliste) |

Gesamt ≥ 65 → **KAUFEN**, 45–64 → **BEOBACHTEN**, < 45 → **NICHT KAUFEN**.
Wenn Bewertung oder Quartalszahlen unter 30 liegen, gibt es nie KAUFEN.
Schwellen und Gewichte stehen in `analysis.py` (`scale(...)`-Aufrufe und `WEIGHTS`).

## Test
`python test_offline.py` prüft die Logik mit erfundenen Daten, ohne Internet.

Keine Anlageberatung.
