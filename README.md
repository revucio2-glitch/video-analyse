# Video-Analyse

Ein kleines, kostenloses Werkzeug für die eigene Recherche: Es nimmt die
Adresse eines öffentlichen Videos und legt drei Dinge in einen Ordner:

- die Eckdaten des Videos (Titel, Kanal, Aufrufe, Dauer) als `metadata.json`
- ein Bild pro Sekunde im Ordner `frames/`
- den gesprochenen Text als `transcript.txt` und `transcript.srt`

Damit kann man in Ruhe ansehen, wie ein Video aufgebaut ist: Wie fängt es an?
Wie oft wechselt das Bild? Wie schnell wird gesprochen? Wie endet es?

## Voraussetzungen

- Python 3.10 oder neuer
- ffmpeg (muss auf dem Rechner installiert sein, wird nur aufgerufen)
- Internet für den Download des Videos und einmalig für das Sprachmodell

## Installation

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Benutzung

```bash
.venv/bin/python analyse.py "https://youtube.com/shorts/VIDEO_ID"
```

Optionen:

- `--fps 1` Bilder pro Sekunde (Standard: 1)
- `--model base` Größe des Sprachmodells: `tiny`, `base` oder `small`
  (größer ist genauer, aber langsamer)
- `--lang de` Sprache des Videos (Standard: Deutsch)
- `--out output` Zielordner

Das Ergebnis liegt danach in `output/<video_id>/` mit einer
`summary.md` als Vorlage für die eigene Auswertung.

## Wichtig: Rechte beachten

Dieses Werkzeug ist nur für die eigene Recherche und Analyse gedacht.

- Heruntergeladene Videos, Bilder und Texte gehören ihren Urhebern.
  Nicht weiterverbreiten, nicht neu hochladen, nicht als eigenes Werk ausgeben.
- Die Regeln der jeweiligen Plattform (z. B. YouTube) und das Urheberrecht
  sind einzuhalten. Was du mit den Ergebnissen machst, liegt in deiner
  Verantwortung.
- Analysiere nur öffentliche Videos und respektiere die Privatsphäre anderer.

## Genutzte Werkzeuge

Der eigene Code in diesem Repo steht unter der MIT-Lizenz (siehe `LICENSE`).
Er ruft nur externe Programme auf, es wird nichts davon mitgeliefert:

- yt-dlp (Unlicense) – Video und Eckdaten laden
- ffmpeg (LGPL/GPL, je nach Build) – Bilder und Ton herausziehen,
  muss getrennt installiert sein
- faster-whisper (MIT) und das Whisper-Modell von OpenAI (MIT) –
  Sprache in Text umwandeln, läuft lokal auf dem eigenen Rechner

Es werden keine fremden Modelle, Bilder oder Texte in diesem Repo verteilt.
Das Sprachmodell wird beim ersten Lauf von seiner offiziellen Quelle geladen.
