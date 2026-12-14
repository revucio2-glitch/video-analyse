# Video-Analyse

Ein kostenloses Werkzeug für die eigene Recherche mit einer lokalen Videodatei
oder einem Link zu einem öffentlichen Video. Es legt für jeden Lauf einen neuen
Ordner an:

- `metadata.json`: Dauer, Sprache, Quelle und bei Links die verfügbaren Eckdaten
- `frames/`: Standbilder, standardmäßig eins pro Sekunde
- `transcript.txt` und `transcript.srt`: Transkript und Untertitel mit Zeitmarken
- `summary.md`: Vorlage, um Einstieg, Schnitt, Tempo und Ende selbst zu untersuchen

Das Programm transkribiert, analysiert aber nicht automatisch den Stil. Bei
Videos ohne Ton bleiben die Transkriptdateien leer; Standbilder werden trotzdem
erstellt. Die Genauigkeit hängt von Sprache, Audioqualität und Modellgröße ab.

## Installation

Python 3.10 oder neuer und `ffmpeg` sowie `ffprobe` auf dem `PATH` installieren.
Dann im Projektordner:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Unter Windows statt `.venv/bin/python` den Pfad `.venv\Scripts\python.exe`
verwenden. Die direkten Python-Abhängigkeiten sind auf feste Versionen gesetzt;
transitive Abhängigkeiten und ffmpeg sind nicht vollständig eingefroren. Die
Datei `requirements.txt` kann bei einem Update von yt-dlp gezielt angepasst
werden. YouTube kann zusätzlich eine von yt-dlp unterstützte JavaScript-Laufzeit
wie Deno erfordern.

## Benutzung

```bash
# Automatische Spracherkennung (auch bei URL-Eingabe)
.venv/bin/python analyse.py "mein-video.mp4"
# Thai vorgeben, optional das etwas größere Modell wählen
.venv/bin/python analyse.py "mein-video.mp4" --lang th --model base
# Öffentliches Einzelvideo, wenn der Anbieter von yt-dlp unterstützt wird
.venv/bin/python analyse.py "https://www.youtube.com/shorts/VIDEO_ID"
```

- `--lang auto`: Sprache erkennen (Standard). Alternativ `--lang th` für Thai,
  `--lang de` für Deutsch. Das Transkript bleibt in der Originalsprache.
- `--model tiny|base|small`: Modellgröße (`tiny` ist Standard; größere Modelle
  benötigen länger und können genauer sein).
- `--fps 1`: Standbilder pro Sekunde, erlaubt sind 0.1 bis 10.
- `--max-duration 180`: Längenlimit in Sekunden, erlaubt sind 1 bis 900.
  Online-Quellen ohne bekannte Dauer, Livevideos und Playlists werden abgelehnt.
- `--out output`: Basisordner. Das Ergebnis liegt in `output/<name>-<suffix>/`.

Für lokale Dateien werden unter anderem MP4, MOV, MKV und WebM unterstützt,
sofern ffmpeg das verwendete Bild- und Tonformat lesen kann. Bei Links wird die
Dauer vor dem eigentlichen Download und danach an der Datei geprüft. Der
Download wählt maximal 720p; yt-dlp wendet bei bekannter Dateigröße ein Limit
von 200 MB pro Download-Datei an. Das ist kein garantierter Gesamtdeckel für
alle Anbieter. Download, Standbilder und WAV können lokal Platz beanspruchen;
der neu angelegte Ergebnisordner kann nach der Analyse gelöscht werden.

## Datenschutz und Rechte

Transkription und Standbilder entstehen lokal. Internet braucht das Programm
für öffentliche Videolinks sowie für den Erstbezug des gewählten Sprachmodells.
Es verwendet keine Browser-Cookies oder Anmeldedaten. Wenn ein Facebook-Link
nicht funktioniert, nutze eine lokale Datei, die du verwenden darfst. Lade
keine privaten Videos ohne Erlaubnis herunter und halte Plattformregeln sowie
Urheberrecht ein. Die heruntergeladenen Videos und Analyseergebnisse werden
nicht automatisch geteilt. Keine fremden Videos, Modelle oder Bilder werden
mitgeliefert. Der Programmcode steht unter der MIT-Lizenz (`LICENSE`).

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Die Tests erzeugen kurze lokale Videodateien mit und ohne Ton. Sie verwenden
kein echtes Video aus dem Internet und laden kein Sprachmodell. Für die
Sprachoptionen und SRT-Ausgabe wird ein Test-Transkript eingesetzt.
