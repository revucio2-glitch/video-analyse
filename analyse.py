#!/usr/bin/env python3
"""
Eigene Viral-Video-Analyse (kostenlos, lokal).
Eingabe: YouTube-Short-URL
Ablauf: yt-dlp Metadaten + Download -> ffmpeg Frames 1 fps + Audio -> faster-whisper Transkript
Ausgabe: output/<video_id>/metadata.json, transcript.txt, transcript.srt, frames/*.jpg, summary.md
Keine API-Keys, keine Konten, keine fremden Dienste ausser YouTube selbst.
"""
import argparse, json, os, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
YTDLP = HERE / ".venv" / "bin" / "yt-dlp"
if not YTDLP.exists():
    YTDLP = Path("yt-dlp")

def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd, check=True, text=True, **kw)

def fmt_srt(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def main():
    ap = argparse.ArgumentParser(description="Video-Analyse: Metadaten, Frames, Transkript")
    ap.add_argument("url", help="YouTube-Short-URL")
    ap.add_argument("--fps", type=float, default=1.0, help="Frames pro Sekunde (Standard 1)")
    ap.add_argument("--model", default="tiny", help="Whisper-Modell: tiny/base/small (Standard tiny)")
    ap.add_argument("--lang", default="de", help="Sprache fuer Whisper (Standard de)")
    ap.add_argument("--out", default=str(HERE / "output"), help="Ausgabe-Ordner")
    args = ap.parse_args()

    # 1) Metadaten
    res = subprocess.run([str(YTDLP), "--dump-single-json", "--no-playlist", args.url],
                         capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stderr[-2000:], file=sys.stderr); sys.exit("yt-dlp Metadaten fehlgeschlagen")
    info = json.loads(res.stdout)
    vid = info.get("id") or "video"
    out = Path(args.out) / vid
    (out / "frames").mkdir(parents=True, exist_ok=True)
    meta = {k: info.get(k) for k in
            ["id","title","channel","uploader","view_count","like_count","comment_count",
             "duration","upload_date","webpage_url","description","tags","categories"]}
    (out / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Titel: {meta['title']} | Kanal: {meta['channel']} | Aufrufe: {meta['view_count']} | Dauer: {meta['duration']}s")

    # 2) Download (max 720p reicht fuer Frames)
    video = out / "video.mp4"
    if not video.exists():
        run([str(YTDLP), "--no-playlist", "-f", "bv*[height<=720]+ba/b[height<=720]/b",
             "--merge-output-format", "mp4", "-o", str(video), args.url])

    # 3) Frames + Audio
    run(["ffmpeg","-y","-v","error","-i",str(video),"-vf",f"fps={args.fps}",
         "-q:v","3",str(out/"frames"/"frame_%03d.jpg")])
    audio = out / "audio.wav"
    run(["ffmpeg","-y","-v","error","-i",str(video),"-vn","-ac","1","-ar","16000",str(audio)])
    n_frames = len(list((out/"frames").glob("*.jpg")))
    print(f"Frames: {n_frames}")

    # 4) Transkript lokal
    from faster_whisper import WhisperModel
    import wave as wavemod
    import numpy as np
    with wavemod.open(str(audio)) as wf:
        raw = wf.readframes(wf.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segments, winfo = model.transcribe(samples, language=args.lang, vad_filter=True)
    segs = list(segments)
    text = " ".join(s.text.strip() for s in segs).strip()
    (out / "transcript.txt").write_text(text + "\n", encoding="utf-8")
    with open(out / "transcript.srt", "w", encoding="utf-8") as f:
        for i, s in enumerate(segs, 1):
            f.write(f"{i}\n{fmt_srt(s.start)} --> {fmt_srt(s.end)}\n{s.text.strip()}\n\n")
    words = len(re.findall(r"\S+", text))
    dur = meta.get("duration") or 0
    wpm = round(words / dur * 60) if dur else 0
    print(f"Transkript: {words} Woerter, ca. {wpm} Woerter/Minute, Sprache erkannt: {winfo.language} ({winfo.language_probability:.2f})")
    print(text)

    # 5) summary-Vorlage
    (out / "summary.md").write_text(
        f"# Analyse: {meta['title']}\n\n- Kanal: {meta['channel']}\n- Aufrufe: {meta['view_count']}\n"
        f"- Likes: {meta['like_count']}\n- Dauer: {dur} s\n- Upload: {meta['upload_date']}\n"
        f"- Link: {meta['webpage_url']}\n- Woerter: {words} (ca. {wpm}/Minute)\n- Frames: {n_frames}\n\n"
        f"## Transkript\n\n{text}\n\n## Muster-Analyse (ausfuellen)\n\n"
        "- Hook Sekunde 0-2:\n- Titel-Formel:\n- Untertitel:\n- Schnitt/Bildwechsel:\n"
        "- Stimme/Tempo:\n- Aufbau:\n- Ende/Loop/Endfrage:\n- Uebernehmen / nicht uebernehmen:\n",
        encoding="utf-8")
    print(f"Fertig: {out}")

if __name__ == "__main__":
    main()
