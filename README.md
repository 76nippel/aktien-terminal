# Clausburg Terminal

Lokale Aktien-Analyse im Terminal-Look. Läuft auf deinem PC (http://127.0.0.1:5000) und ist im Heim-WLAN auch vom iPad erreichbar, Daten kommen kostenlos von Yahoo Finance.

## Starten
Voraussetzung: Python 3.10+ (python.org, beim Installieren „Add to PATH" anhaken).

- **Windows:** `start.bat` doppelklicken
- **Mac/Linux:** `./start.sh`

Beim ersten Start werden die Pakete installiert, danach öffnet sich der Browser.
Ticker eingeben (z.B. `AAPL`, `MSFT`, deutsche Aktien mit `.DE`: `SAP.DE`, `ALV.DE`) und Enter.
Oben unter dem Eingabefeld ist eine Reiter-Leiste: STARTSEITE, AKTIEN, ANALYSE, QUANT 3D, PAPER-TRADING, + WATCHLIST und NEU LADEN. Alles geht per Klick oder Finger, die roten Kürzel (ESC, F2, F3, F4, F5, F6) sind nur die Tastenkürzel dazu.

## Startseite
- **Laufband** oben: DAX, S&P 500, Nasdaq, Dow Jones, Euro Stoxx, Nikkei, Hang Seng, Bitcoin, Ethereum, Gold, Silber, Öl, Euro/Dollar, US-10-Jahres-Zins und VIX (Maus drauf hält es an).
- **Weltbörsen 3D:** drehbarer Globus, 18 Börsen leuchten grün oder rot je nach Tagesänderung. Die Bögen zeigen symbolisch den Kapitalfluss von den drei schwächsten zu den drei stärksten Börsen des Tages.
- **Markt-Heatmap:** alle Aktien aus `startseite.txt` und der Watchlist als Kacheln, Größe = Börsenwert, Farbe = heutige Änderung. Klick öffnet die Analyse.
- **US-Zinskurve 3D:** Renditen der US-Staatsanleihen je Laufzeit über 2 Jahre als Gebirge (Daten vom US-Finanzministerium, sonst Yahoo), mit Hinweis, ob die Kurve invertiert ist.
- **Markt-Volatilität:** Urteil RUHIG / NORMAL / VOLATIL / PANIK aus dem VIX, dazu Schwankung von S&P 500 und DAX im Jahresvergleich und die VIX-Laufzeitstruktur.
- **Marktentwicklung 3D:** Quant-Modell des Marktzyklus: jede Woche der letzten 2 Jahre als Punkt aus Rendite, Schwankung und Abstand zum Hoch, mit Einordnung der aktuellen Phase (z. B. ruhiger Aufschwung, Korrektur, Bärenmarkt).
- **Insider & Großinvestoren:** die neuesten Insider-Käufe und Fonds, die aufgestockt haben.

## Reiter AKTIEN (F3)
Die Liste **KAUFEN · BEOBACHTEN · NICHT KAUFEN** (je Land ein Block, beste zuerst) plus die vollständigen Listen der **Insider-Käufe und -Verkäufe** (180 Tage) und der **Großinvestoren**, die zuletzt aufgestockt haben. Insider-Daten hat Yahoo fast nur für US-Aktien.
Bewertet werden die Aktien aus `startseite.txt` (mit Editor öffnen, ein Ticker pro Zeile) plus deine Watchlist. Ergebnisse werden 1 Stunde gemerkt, `F5` lädt neu.

## Reiter FOREX, KRYPTO, ROHSTOFFE
Gleicher Aufbau wie AKTIEN: KAUFEN · BEOBACHTEN · NICHT KAUFEN, je Gruppe ein Block (z. B. Hauptwährungen, Euro-Kreuze, Schwellenländer · große Coins, Altcoins · Edelmetalle, Energie, Agrar). Klick öffnet die gleiche Analyse wie bei Aktien.
Weil es dort keine Bilanzen gibt, zählen nur Quant/Technik und News, und statt Bewertung, Profitabilität und Analysten-Kurszielen stehen Kacheln **PERFORMANCE** (1 Woche bis 2 Jahre) und **RISIKO** (Schwankung, Drawdown, Sharpe, RSI, Trend).
Die Listen stehen in `markets.py` unter `ASSETS`. Einzelne Werte kann man auch oben eingeben: Devisen mit `=X` (`EURUSD=X`), Krypto mit `-USD` (`BTC-USD`), Rohstoffe mit `=F` (`GC=F` = Gold).

## In der Analyse einer Aktie
Aufbau wie ein Profi-Terminal: oben Kursleiste mit Volumen, Tageshoch/-tief und Signal, darunter Reiter **ÜBERSICHT · ANALYSE · FINANZEN · VERGLEICH · NEWS · DATENQUELLEN · BACKTEST**.
Die Übersicht zeigt links Kacheln (Heute, Bewertung, Aktien), in der Mitte den Kurs-Chart und rechts Signal, Analysten-Kursziele, 52 Wochen, Profitabilität und Wachstum, darunter das Firmenprofil.
Im Reiter QUANT 3D gibt es zusätzlich einen **Orderbuch-Wasserfall 3D** (Kauf- und Verkaufsmauern je Tag im Zeitraffer, geschätzt aus dem Volumen, weil Yahoo kein Orderbuch hat) und ein **Fourier-Spektrum** (versteckte Kurszyklen als Equalizer, mit Fortschreibung).
Unter dem Chart stehen drei Quant-Grafiken (Rechnung in `quantgraphs.py`):
- **Volatilitäts-Oberfläche 3D:** implizite Volatilität aus Optionspreisen je Laufzeit und Strike, dazu Skew (wie teuer Crash-Absicherung ist). Optionen gibt es bei Yahoo meist nur für US-Aktien.
- **Monte-Carlo 6 Monate:** 2000 simulierte Kurspfade mit Rendite und Schwankung des letzten Jahres, Fächer mit 25–75 % und 5–95 %, Wahrscheinlichkeit für einen höheren Kurs und Value at Risk.
- **Korrelations-Netz 3D:** die Aktie zwischen den Startseiten- und Watchlist-Aktien; je ähnlicher die Tagesrenditen, desto näher die Kugeln. Der erste Aufruf lädt ein Jahr Kurse von ~30 Aktien und dauert etwas.

Rechts daneben läuft immer das **3D-Mikrostruktur-Modell** der Aktie (⛶ öffnet es groß). Auf schmalen Bildschirmen wie dem iPad im Hochformat rutscht es unter die Analyse.

- **Kurs-Chart** der letzten 2 Jahre mit 50- und 200-Tage-Linie.
- **Dividende & Termine:** Dividendenrendite, Ausschüttungsquote, Ex-Tag und das nächste Quartalszahlen-Datum (orange, wenn es in 14 Tagen oder früher kommt).
- **Branchenvergleich:** KGV, Forward-KGV, EV/EBITDA und KBV neben allen schon geladenen Aktien aus demselben Sektor. Im Score wird das KGV gegen ein typisches Branchen-KGV bewertet (Richtwerte in `analysis.py`, `SECTOR_PE`), nicht mehr absolut.
- **Backtest:** Knopf BACKTEST STARTEN rechnet das Signal für die letzten Jahre Tag für Tag nach und zeigt, wie es nach KAUFEN-Signalen weiterging, im Vergleich zu Kaufen & Halten und zum DAX bzw. S&P 500. Einschränkung: Kurs und Quant-Kennzahlen sind ehrlich nachgerechnet, Quartalszahlen und Bewertung zählen mit dem heutigen Stand, weil Yahoo keine alten Bilanzen liefert.

## Weitere Datenquellen
Neben Yahoo holt das Terminal kostenlos und ohne Anmeldung zusätzlich **Google News** (mehr Schlagzeilen für den News-Score) und bei US-Aktien die offiziellen Quartalszahlen der US-Börsenaufsicht **SEC**. Im Feld **DATENQUELLEN** jeder Analyse steht, welche Quelle geantwortet hat, und ob Yahoo-Zahlen zur zweiten Quelle passen (✓) oder deutlich abweichen (⚠).

Optional, ebenfalls kostenlos: **Finnhub** (zweiter Kurs, KGV, Analysten-Empfehlungen, mehr News, vor allem für US-Aktien).
1. Auf finnhub.io oben rechts **Get free API key** klicken und mit E-Mail registrieren.
2. Im Dashboard den angezeigten **API Key** kopieren.
3. Im Ordner `aktien-terminal` eine neue Textdatei `finnhub_key.txt` anlegen, nur den Schlüssel hineinkopieren, speichern.
4. `start.bat` neu starten. Online (Render) stattdessen die Umgebungsvariable `FINNHUB_KEY` setzen.

Ohne Schlüssel oder wenn eine Quelle ausfällt, läuft alles wie bisher mit Yahoo weiter.

## Quant 3D (Mikrostruktur)
Oben auf **QUANT 3D** klicken, `F6` drücken oder in der Analyse den Knopf **QUANT 3D**. Zeigt für den eingegebenen Ticker eine drehbare 3D-Landschaft aus 30-Minuten-Balken der letzten ~22 Handelstage:

- **VOLUMEN:** wie viel bei welchem Preis an welchem Tag gehandelt wurde (Volumenprofil über die Zeit). Weiße Linie = VWAP je Tag, orange gestrichelt = POC (meistgehandelter Preis).
- **ORDER-FLOW:** dieselbe Landschaft als Netto-Kauf- (grün, nach oben) oder Verkaufsdruck (rot, nach unten), geschätzt mit Bulk Volume Classification.
- **Kennzahlen:** VWAP, POC, Value Area (70 % des Volumens), VPIN, Kyle-Lambda, Amihud-Illiquidität, Roll- und Corwin-Schultz-Spread, Varianz-Quotient, realisierte Volatilität, dazu eine kurze **Lesart** in Worten.

Darunter stehen auch hier Volatilitäts-Oberfläche, Monte-Carlo-Fächer und Korrelations-Netz. Ziehen mit Maus oder Finger dreht, Mausrad oder zwei Finger zoomen. Enter mit einem neuen Ticker bleibt in der 3D-Ansicht.
Wichtig: Yahoo liefert kein echtes Orderbuch. Alles ist aus Kurs- und Volumenbalken geschätzt (Rechnung in `microstructure.py`). Das fließt nicht ins KAUFEN-Signal ein.

## Alarme
Links unter der Watchlist. Gemeldet wird, wenn eine Aktie neu auf KAUFEN springt (beim Laden der Startseite, einer Aktie oder stündlich im Hintergrund) und wenn das Paper-Trading einen Stop-Loss auslöst (alle 5 Minuten geprüft). Mit AUCH ALS WINDOWS-MELDUNG kommen sie zusätzlich unten rechts am Bildschirm. Funktioniert, solange das Terminal im Browser offen ist.

## Paper-Trading (Spielgeld)
Oben rechts auf **PAPER-TRADING** klicken oder `F4` drücken. Das Terminal handelt dort automatisch mit 1000 $ Spielgeld (Swingtrading, Tage bis Wochen):

- **Kauf:** die bestbewerteten Werte mit Signal KAUFEN, nur im Aufwärtstrend (Kurs über 50-Tage-Schnitt), höchstens 5 gleichzeitig. Gehandelt werden die Aktien aus `startseite.txt` und alle Werte der Reiter FOREX, KRYPTO und ROHSTOFFE.
- **Risiko:** jede Position ist so groß, dass beim Stop-Loss höchstens 1,5 % vom Konto verloren gehen. Stop 4–12 % unter Einstieg je nach Schwankung, zieht im Gewinn nach.
- **Hebel:** alle Positionen zusammen höchstens 2x Kontowert; geliehenes Geld kostet 6 % Zinsen p.a. Gebühr: 1 $ je Order (Kauf und Verkauf je 1 $).
- **Verkauf:** Stop-Loss, Kursziel (2x Stop-Abstand), Signal NICHT KAUFEN oder nach 30 Tagen.
- **Bremse:** fällt das Konto unter 80 % vom Höchststand, kauft es nichts Neues.

Gehandelt wird etwa jede Stunde, solange das Terminal läuft (am PC: solange das schwarze Fenster offen ist). **JETZT HANDELN** startet sofort einen Durchlauf, **ZURÜCKSETZEN** fängt wieder mit 1000 $ an.
Die **Statistik** zeigt Trefferquote, Ø Gewinn/Verlust, Profit-Faktor, Max Drawdown und was 1000 $ im selben Zeitraum im S&P 500 und DAX gebracht hätten (auch als Linien im Kontowert-Chart).
Der Kontostand liegt in `paper_konto.json` im Programmordner. Regeln ändern: Zahlen oben in `paper.py`.

Online bei Render löscht jeder Neustart diese Datei. Damit das Konto erhalten bleibt, speichert der Server es in einem geheimen GitHub-Gist, sobald er einen GitHub-Schlüssel hat (einmalig einrichten):
1. github.com → oben rechts dein Bild → **Settings** → ganz unten links **Developer settings** → **Personal access tokens** → **Tokens (classic)** → **Generate new token** → **Generate new token (classic)**.
2. Bei „Note“ `clausburg` eintragen, bei „Expiration“ **No expiration** wählen und nur das Häkchen **gist** setzen. Unten auf **Generate token** tippen und den Schlüssel (`ghp_…`) kopieren.
3. dashboard.render.com → `clausburg-terminal` → links **Environment** → **Add Environment Variable**: Key `GIST_TOKEN`, Value = der kopierte Schlüssel → **Save, rebuild, and deploy**.

PC-Konto und Online-Konto sind getrennt. Den Gist findest du auf gist.github.com.

## Vom iPad öffnen
1. `start.bat` am PC starten. Im schwarzen Fenster steht eine Zeile `Am iPad: http://192.168.…:5000`.
2. Beim ersten Mal fragt die Windows-Firewall, ob Python im Netzwerk kommunizieren darf: nur **Private Netzwerke** anhaken, **nicht** Öffentliche, dann „Zugriff zulassen“.
3. Auf dem iPad (im selben WLAN) diese Adresse in Safari eingeben. Tipp: Teilen → „Zum Home-Bildschirm“.

Das Terminal ist dann für alle Geräte in deinem WLAN erreichbar, solange das Fenster am PC offen ist.

## Online stellen (kostenlos, ohne PC)
Das Terminal kann gratis bei **Render** laufen. Dann geht es vom iPad überall, auch wenn der PC aus ist.
Einmalig einrichten (geht auch am iPad):

1. https://render.com öffnen → **Get Started** → **GitHub** wählen und mit deinem GitHub-Konto anmelden. Keine Kreditkarte nötig.
2. Oben **+ New** → **Blueprint** tippen.
3. Bei „Connect a repository“ `76nippel/aktien-terminal` auswählen (falls es fehlt: „Configure GitHub“ → Zugriff auf das Repo erlauben) → **Connect**.
4. Render zeigt den Dienst `clausburg-terminal` und fragt nach **APP_PASSWORT**: ein eigenes Passwort eintragen. Bei **FINNHUB_KEY** deinen Finnhub-Schlüssel einfügen (oder leer lassen).
5. **Deploy Blueprint** tippen und 3–5 Minuten warten.
6. Links auf `clausburg-terminal` tippen, oben steht deine Adresse `https://clausburg-terminal….onrender.com`. Öffnen, beim Benutzernamen irgendwas eingeben, beim Passwort dein Passwort. Tipp: Teilen → „Zum Home-Bildschirm“.

Gut zu wissen:
- Kostenlos heißt eigentlich: nach 15 Minuten ohne Aufruf schläft der Server ein. Damit das nicht passiert, ruft GitHub ihn alle 10 Minuten unter `/ping` auf (`.github/workflows/wachhalten.yml`, kostenlos, weil das Repo öffentlich ist). Andere Adresse bei Render? Dann die Adresse in dieser Datei ändern.
- Yahoo sperrt die Server von Render. Deshalb holt GitHub alle 30 Minuten die Daten für alle Listen (`.github/workflows/daten.yml` mit `vorladen.py`) und legt sie im Zweig `daten` ab. Render liest sie von dort, dadurch sind die Listen sofort da. Eine Aktie, die in keiner Liste steht, fragt Render selbst bei Yahoo an, und das kann online scheitern: dann auf die Watchlist am PC setzen oder in `startseite.txt` eintragen.
- Jede Änderung, die auf GitHub in `main` landet, geht automatisch online.
- Yahoo bremst manchmal Anfragen von Cloud-Servern. Kommen online Fehler wie „Too Many Requests“, später nochmal probieren; am PC geht es weiter wie bisher.
- Die Watchlist wird pro Gerät im Browser gespeichert.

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
