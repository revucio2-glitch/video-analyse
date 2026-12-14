import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import analyse


class ValidationTests(unittest.TestCase):
    def test_cli_language_and_limits(self):
        self.assertIsNone(analyse.parse_args(["clip.mp4"]).lang)
        self.assertEqual(analyse.parse_args(["clip.mp4", "--lang", "TH"]).lang, "th")
        for option, value in [("--fps", "nan"), ("--fps", "0"), ("--fps", "11"),
                              ("--lang", "invalid"), ("--max-duration", "901")]:
            with self.subTest(option=option, value=value), self.assertRaises(SystemExit):
                with patch("sys.stderr"):
                    analyse.parse_args(["clip.mp4", option, value])

    def test_duration_guard(self):
        self.assertEqual(analyse.duration_checked(180, 180), 180)
        for invalid in (None, 0, -1, "unknown", float("inf"), float("nan"), True, 181):
            with self.subTest(value=invalid), self.assertRaises(analyse.AnalysisError):
                analyse.duration_checked(invalid, 180)

    def test_url_rejected_before_download(self):
        with tempfile.TemporaryDirectory() as root:
            for info in ({"duration": 181}, {"duration": None}, {"duration": 30, "is_live": True},
                         {"duration": 30, "_type": "playlist", "entries": []}):
                with self.subTest(info=info), patch.object(analyse, "run_json", return_value=info), \
                        patch.object(analyse, "download") as download, self.assertRaises(analyse.AnalysisError):
                    analyse.analyse(analyse.parse_args(["https://example.invalid/video", "--out", root]))
                download.assert_not_called()
                self.assertEqual(list(Path(root).iterdir()), [])

    def test_credentials_in_url_rejected_without_network(self):
        with patch.object(analyse, "run_json") as metadata, self.assertRaises(analyse.AnalysisError):
            analyse.read_online("https://user:pass@example.invalid/video", 180)
        metadata.assert_not_called()

    def test_srt_timestamp_rounding(self):
        self.assertEqual(analyse.fmt_srt(59.9998), "00:01:00,000")
        self.assertEqual(analyse.fmt_srt(3661.125), "01:01:01,125")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe fehlen")
class LocalMediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.silent = cls.fixture("stumm ä.mp4", False)
        cls.audio = cls.fixture("mit Ton.mp4", True)
        cls.short = cls.fixture("kurz.mp4", False, duration="0.2")

    @classmethod
    def fixture(cls, name, audio, duration="2"):
        path = cls.root / name
        command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                   f"color=c=blue:s=160x120:r=10:d={duration}"]
        if audio:
            command += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}", "-c:a", "aac"]
        subprocess.run(command + ["-c:v", "mpeg4", str(path)], check=True, capture_output=True)
        return path

    def args(self, source, *options):
        return analyse.parse_args([str(source), "--out", str(self.root / "out"), *options])

    def test_separate_runs_no_mixed_frames_and_silent_video(self):
        with patch.object(analyse, "transcribe") as whisper:
            first = analyse.analyse(self.args(self.silent, "--fps", "3"))
            second = analyse.analyse(self.args(self.silent))
        whisper.assert_not_called()
        self.assertNotEqual(first, second)
        self.assertEqual(len(list((first / "frames").glob("*.jpg"))), 6)
        self.assertEqual(len(list((second / "frames").glob("*.jpg"))), 2)
        self.assertEqual((second / "transcript.srt").read_text(), "")
        self.assertEqual(json.loads((second / "metadata.json").read_text())["source_file"], self.silent.name)

    def test_short_video_still_gets_a_frame(self):
        out = analyse.analyse(self.args(self.short))
        self.assertEqual(len(list((out / "frames").glob("*.jpg"))), 1)

    def test_matroska(self):
        mkv = self.root / "clip.mkv"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(self.silent),
                        "-c", "copy", str(mkv)], check=True, capture_output=True)
        out = analyse.analyse(self.args(mkv))
        self.assertEqual(len(list((out / "frames").glob("*.jpg"))), 2)

    def test_actual_local_duration_limit(self):
        with self.assertRaisesRegex(analyse.AnalysisError, "höchstens 1 s"):
            analyse.analyse(self.args(self.silent, "--max-duration", "1"))

    def test_mocked_online_fails_actual_duration_after_download(self):
        prior = set((self.root / "out").glob("*"))

        def fake_download(_cmd, _source, out, _maximum):
            path = out / "video.mp4"
            shutil.copyfile(self.audio, path)
            return path

        real_run_json = analyse.run_json

        def fake_info(command, label):
            if label == "Video-Metadaten":
                return {"id": "example", "duration": 1}
            return real_run_json(command, label)

        with patch.object(analyse, "run_json", side_effect=fake_info), \
                patch.object(analyse, "download", side_effect=fake_download), \
                self.assertRaisesRegex(analyse.AnalysisError, "höchstens 1 s"):
            analyse.analyse(self.args("https://example.invalid/video", "--max-duration", "1"))
        self.assertEqual(set((self.root / "out").glob("*")), prior)

    def test_auto_and_thai_flags_with_real_audio_extraction(self):
        expected_segment = SimpleNamespace(text="สวัสดี", start=0.125, end=1.75)
        for requested, expected in [("auto", None), ("th", "th")]:
            with self.subTest(lang=requested):
                model = Mock()
                model.transcribe.return_value = (iter([expected_segment]), SimpleNamespace(language="th"))
                factory = Mock(return_value=model)
                with patch.dict(sys.modules, {"faster_whisper": SimpleNamespace(WhisperModel=factory)}):
                    out = analyse.analyse(self.args(self.audio, "--lang", requested))
                self.assertGreater((out / "audio.wav").stat().st_size, 1000)
                model.transcribe.assert_called_once_with(str(out / "audio.wav"), language=expected, vad_filter=True)
                self.assertEqual((out / "transcript.txt").read_text(encoding="utf-8"), "สวัสดี\n")
                self.assertIn("00:00:00,125 --> 00:00:01,750", (out / "transcript.srt").read_text(encoding="utf-8"))
                meta = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
                self.assertEqual(meta["requested_language"], expected)
                self.assertEqual(meta["transcript_language"], "th")

    def test_failed_run_cleans_up_without_touching_old_runs(self):
        existing = analyse.analyse(self.args(self.silent))
        before = set(existing.parent.iterdir())
        with patch.object(analyse, "transcribe", side_effect=analyse.AnalysisError("Testfehler")):
            with self.assertRaises(analyse.AnalysisError):
                analyse.analyse(self.args(self.audio))
        self.assertEqual(set(existing.parent.iterdir()), before)
        self.assertTrue((existing / "metadata.json").is_file())


if __name__ == "__main__":
    unittest.main()
