#!/usr/bin/env python3
"""Video oder lokale Videodatei in Metadaten, Standbilder und Untertitel zerlegen."""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
META_KEYS = (
    "id", "title", "channel", "uploader", "view_count", "like_count", "comment_count",
    "duration", "upload_date", "webpage_url", "description", "tags", "categories",
)
# Only selected local media containers. MOV external data references are off by default.
INPUT_OPTIONS = [
    "-protocol_whitelist", "file",
    "-format_whitelist", "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,flv,ogg",
]


class AnalysisError(Exception):
    pass


def run(command, label, timeout=60):
    try:
        return subprocess.run(command, check=True, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout).stdout
    except subprocess.TimeoutExpired as exc:
        raise AnalysisError(f"{label}: Zeitlimit erreicht.") from exc
    except FileNotFoundError as exc:
        raise AnalysisError(f"{label}: Programm nicht gefunden: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        detail = "\n".join(exc.stderr.strip().splitlines()[-4:])[-1000:]
        raise AnalysisError(f"{label} fehlgeschlagen." + (f"\n{detail}" if detail else "")) from exc


def run_json(command, label):
    try:
        result = json.loads(run(command, label))
    except json.JSONDecodeError as exc:
        raise AnalysisError(f"{label}: ungültige JSON-Ausgabe.") from exc
    if not isinstance(result, dict):
        raise AnalysisError(f"{label}: unerwartetes JSON-Format.")
    return result


def duration_checked(value, maximum):
    try:
        duration = float(value)
    except (TypeError, ValueError, OverflowError):
        duration = 0
    if isinstance(value, bool) or not math.isfinite(duration) or duration <= 0:
        raise AnalysisError("Videodauer unbekannt. Nutze eine fertige lokale Videodatei.")
    if duration > maximum:
        raise AnalysisError(f"Das Video ist {duration:.2f} s lang. Erlaubt sind höchstens {maximum} s.")
    return duration


def read_online(source, maximum):
    try:
        url = urlsplit(source)
        accepted = (url.scheme in {"http", "https"} and bool(url.hostname) and
                    url.username is None and url.password is None)
    except ValueError:
        accepted = False
    if not accepted:
        raise AnalysisError("Gib eine lokale Videodatei oder eine HTTP(S)-URL ohne Zugangsdaten an.")
    command = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist"]
    info = run_json(command + ["--dump-single-json", "--", source], "Video-Metadaten")
    if "entries" in info or info.get("_type") in {"playlist", "multi_video"}:
        raise AnalysisError("Playlists werden nicht unterstützt. Gib einen einzelnen Videolink an.")
    if info.get("is_live") or info.get("live_status") in {"is_live", "is_upcoming", "post_live"}:
        raise AnalysisError("Laufende oder geplante Livestreams werden nicht unterstützt.")
    duration_checked(info.get("duration"), maximum)
    return command, {key: info.get(key) for key in META_KEYS}


def download(command, source, out, maximum):
    run(command + ["--max-filesize", "200M", "--match-filter", f"duration <= {maximum}",
                   "-f", "bv*[height<=720]+ba/b[height<=720]", "--merge-output-format", "mp4",
                   "-o", str(out / "video.%(ext)s"), "--", source], "Video-Download", timeout=600)
    videos = [p for p in out.glob("video.*") if p.is_file() and p.suffix not in {".part", ".ytdl"}]
    if len(videos) != 1:
        raise AnalysisError("Kein einzelnes Video gespeichert. Länge, Größe oder Format der Quelle prüfen.")
    return videos[0]


def probe(path, maximum):
    info = run_json(["ffprobe", "-v", "error", *INPUT_OPTIONS,
                     "-show_entries", "format=duration:stream=codec_type:stream_disposition=attached_pic",
                     "-of", "json", str(path)], "Datei prüfen")
    streams = info.get("streams", [])
    if not any(s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
               for s in streams):
        raise AnalysisError("Die Datei enthält keine Videospur.")
    return (duration_checked(info.get("format", {}).get("duration"), maximum),
            any(s.get("codec_type") == "audio" for s in streams))


def extract_frames(video, out, fps, maximum):
    frames = out / "frames"
    frames.mkdir()
    cmd = ["ffmpeg", "-nostdin", "-v", "error", *INPUT_OPTIONS, "-i", str(video),
           "-map", "0:V:0", "-an", "-t", str(maximum)]
    run(cmd + ["-vf", f"fps={fps}:eof_action=pass", "-frames:v", str(math.ceil(maximum * fps)),
               "-q:v", "3", str(frames / "frame_%04d.jpg")], "Standbilder erstellen", timeout=180)
    count = sum(1 for _ in frames.glob("*.jpg"))
    if not count:
        run(cmd + ["-frames:v", "1", "-q:v", "3", str(frames / "frame_%04d.jpg")], "Erstes Standbild")
        count = sum(1 for _ in frames.glob("*.jpg"))
    if not count:
        raise AnalysisError("Es wurde kein Standbild erzeugt.")
    return count


def transcribe(video, out, args):
    audio = out / "audio.wav"
    run(["ffmpeg", "-nostdin", "-v", "error", *INPUT_OPTIONS, "-i", str(video),
         "-map", "0:a:0", "-vn", "-t", str(args.max_duration), "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", str(audio)], "Ton extrahieren", timeout=180)
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise AnalysisError("faster-whisper fehlt. Installiere zuerst requirements.txt.") from exc
    try:
        model = WhisperModel(args.model, device="cpu", compute_type="int8")
        segments, info = model.transcribe(str(audio), language=args.lang, vad_filter=True)
        return [s for s in segments if s.text.strip()], info.language
    except Exception as exc:
        raise AnalysisError(f"Transkription fehlgeschlagen: {exc}") from exc


def fmt_srt(seconds):
    millis = max(0, round(seconds * 1000))
    hours, millis = divmod(millis, 3600000)
    minutes, millis = divmod(millis, 60000)
    secs, millis = divmod(millis, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def write_results(out, meta, segments, frames):
    transcript = " ".join(s.text.strip() for s in segments)
    (out / "transcript.txt").write_text(transcript + ("\n" if transcript else ""), encoding="utf-8")
    with (out / "transcript.srt").open("w", encoding="utf-8") as handle:
        for number, segment in enumerate(segments, 1):
            handle.write(f"{number}\n{fmt_srt(segment.start)} --> {fmt_srt(segment.end)}\n"
                         f"{segment.text.strip()}\n\n")
    (out / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not meta["has_audio"]:
        language = "Keine Tonspur"
    elif not segments:
        language = "Keine Sprache gefunden"
    elif meta["requested_language"]:
        language = f'{meta["requested_language"]} (vorgegeben)'
    else:
        language = f'{meta["transcript_language"]} (automatisch)'
    (out / "summary.md").write_text(
        f"# Video-Analyse\n\n- Dauer: {meta['duration']:.2f} s\n- Standbilder: {frames}\n"
        f"- Sprache: {language}\n- Untertitel-Segmente: {len(segments)}\n\n"
        "Titel, Quelle und weitere Eckdaten stehen in `metadata.json`. "
        "Text und Zeitmarken stehen in `transcript.txt` und `transcript.srt`.\n\n"
        "## Muster-Analyse (selbst ausfüllen)\n\n"
        "- Einstieg (Sekunde 0–2):\n- Titel-Formel:\n- Untertitel:\n- Schnitt/Bildwechsel:\n"
        "- Stimme/Tempo:\n- Aufbau:\n- Ende/Loop/Endfrage:\n- Übernehmen / nicht übernehmen:\n",
        encoding="utf-8",
    )


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Video-Analyse: Metadaten, Standbilder, Transkript")
    parser.add_argument("source", help="Pfad zu einer lokalen Videodatei oder Link zu einem öffentlichen Video")
    parser.add_argument("--fps", type=float, default=1, help="Standbilder/Sekunde: 0.1–10 (Standard: 1)")
    parser.add_argument("--model", choices=("tiny", "base", "small"), default="tiny", help="Whisper-Modell (Standard: tiny)")
    parser.add_argument("--lang", default="auto", help="auto (Standard) oder Sprachkürzel, z. B. th oder de")
    parser.add_argument("--max-duration", type=int, default=180, help="Längenlimit in Sekunden: 1–900 (Standard: 180)")
    parser.add_argument("--out", type=Path, default=HERE / "output", help="Ausgabeordner")
    args = parser.parse_args(argv)
    if not math.isfinite(args.fps) or not 0.1 <= args.fps <= 10:
        parser.error("--fps muss eine Zahl zwischen 0.1 und 10 sein.")
    if not 1 <= args.max_duration <= 900:
        parser.error("--max-duration muss zwischen 1 und 900 liegen.")
    args.lang = args.lang.strip().lower()
    if args.lang == "auto":
        args.lang = None
    elif not re.fullmatch(r"[a-z]{2,3}", args.lang):
        parser.error("--lang erwartet 'auto' oder ein Sprachkürzel, z. B. th oder de.")
    return args


def analyse(args):
    source = Path(args.source).expanduser()
    if source.is_file():
        source = source.resolve()
        duration, has_audio = probe(source, args.max_duration)
        meta = {"id": None, "title": source.stem, "source_file": source.name, "source_type": "file"}
        command = None
        label = source.stem
    else:
        if not args.source.lower().startswith(("https://", "http://")):
            raise AnalysisError("Lokale Videodatei nicht gefunden. Prüfe den Pfad.")
        command, meta = read_online(args.source, args.max_duration)
        meta["source_type"] = "url"
        label = str(meta.get("id") or "video")
    output_root = args.out.expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    safe_label = re.sub(r"[^A-Za-z0-9_-]", "_", label).strip("_")[:48] or "video"
    out = Path(tempfile.mkdtemp(prefix=f"{safe_label}-", dir=output_root))
    try:
        if command:
            source = download(command, args.source, out, args.max_duration)
            duration, has_audio = probe(source, args.max_duration)
        frame_count = extract_frames(source, out, args.fps, args.max_duration)
        segments, language = transcribe(source, out, args) if has_audio else ([], None)
        meta.update(duration=duration, has_audio=has_audio, requested_language=args.lang,
                    transcript_language=language if segments else None, frame_count=frame_count)
        write_results(out, meta, segments, frame_count)
    except (Exception, KeyboardInterrupt):
        shutil.rmtree(out, ignore_errors=True)
        raise
    return out


def main(argv=None):
    args = parse_args(argv)
    try:
        out = analyse(args)
    except (AnalysisError, OSError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Abgebrochen.", file=sys.stderr)
        return 130
    print(f"Fertig: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
