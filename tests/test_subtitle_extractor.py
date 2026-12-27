import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import subtitle_extractor as sub
import audiobook_chapters as cli


class SubtitleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.source = self.folder / "Movie (Extended).mp4"
        self.source.write_bytes(b"original source")
        self.track = sub.Track(4, "mov_text", "eng", "English Forced", ("Forced",))

    def test_probe_track_metadata_and_bitmap(self):
        data = {"streams": [
            {"index": 0, "codec_type": "video"},
            {"index": 4, "codec_type": "subtitle", "codec_name": "mov_text", "tags": {"language": "eng", "title": "SDH"}, "disposition": {"hearing_impaired": 1, "default": 1}},
            {"index": 7, "codec_type": "subtitle", "codec_name": "hdmv_pgs_subtitle", "tags": {"language": "fra"}},
            {"index": 9, "codec_type": "subtitle", "codec_name": "mov_text", "tags": {"language": "eng", "handler_name": "SubtitleHandler"}, "disposition": {"forced": 1}},
        ]}
        with patch.object(sub.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, json.dumps(data), "")):
            tracks = sub.probe_tracks("ffprobe", self.source)
        self.assertEqual([t.index for t in tracks], [4, 7, 9])
        self.assertEqual(tracks[0].name, "SDH")
        self.assertEqual(tracks[0].flags, ("Default", "SDH"))
        self.assertFalse(tracks[1].supported)
        self.assertEqual(tracks[1].compatibility, "Requires OCR")
        self.assertEqual(tracks[2].name, "English Forced")

    def test_empty_and_nonvideo(self):
        with patch.object(sub.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, '{"streams":[{"codec_type":"video"}]}', "")):
            self.assertEqual(sub.probe_tracks("ffprobe", self.source), [])
        with patch.object(sub.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, '{"streams":[{"codec_type":"audio"}]}', "")):
            with self.assertRaises(sub.SubtitleError):
                sub.probe_tracks("ffprobe", self.source)

    def test_names_unicode_duplicate_and_edition(self):
        duplicate = sub.Track(8, "subrip", "eng", "english forced")
        other = sub.Track(9, "ass", "fra", 'Français: SDH / "test"')
        plan = sub.plan_extractions(self.source, self.folder, [self.track, duplicate, other])
        self.assertEqual(plan[0].path.name, "Movie (Extended)_English Forced.srt")
        self.assertEqual(plan[1].path.name, "Movie (Extended)_english forced_2.srt")
        self.assertIn("Français", plan[2].path.name)
        self.assertNotIn(":", plan[2].path.name)
        self.assertEqual(sub.safe_name("CON"), "_CON")
        self.assertEqual(sub.plan_extractions(self.source, self.folder, [self.track], "Show S01E03")[0].path.name, "Show S01E03_English Forced.srt")

    def test_reject_unsupported(self):
        with self.assertRaises(sub.SubtitleError):
            sub.plan_extractions(self.source, self.folder, [sub.Track(3, "dvd_subtitle", "eng", "")])

    def test_skip_existing_and_cancel(self):
        item = sub.plan_extractions(self.source, self.folder, [self.track])[0]
        item.path.write_text("existing", encoding="utf-8")
        with patch.object(sub.subprocess, "Popen") as proc:
            self.assertEqual(sub.extract_one("ffmpeg", self.source, item).status, "Skipped")
            self.assertEqual(item.path.read_text(), "existing")
            stop = Event()
            stop.set()
            self.assertEqual(sub.extract_one("ffmpeg", self.source, item, cancel=stop).status, "Cancelled")
            proc.assert_not_called()

    def test_extract_success_exact_map_and_failure_cleanup(self):
        item = sub.plan_extractions(self.source, self.folder, [self.track])[0]
        cue = "1\n00:00:01,250 --> 00:00:02,500\nBonjour! Café\n\n"
        def fake_process(command, **kwargs):
            self.assertEqual(command[command.index("-map") + 1], "0:4")
            self.assertIn("-copyts", command)
            Path(command[-1]).write_text(cue, encoding="utf-8")
            class Process:
                returncode = 0
                def __enter__(self): return self
                def __exit__(self, *args): pass
                def communicate(self, **kwargs): return None, b""
            return Process()
        with patch.object(sub.subprocess, "Popen", side_effect=fake_process):
            self.assertEqual(sub.extract_one("ffmpeg", self.source, item).status, "Successful")
        self.assertEqual(item.path.read_text(encoding="utf-8"), cue)
        self.assertEqual(self.source.read_bytes(), b"original source")
        item.path.unlink()
        with patch.object(sub.subprocess, "Popen", side_effect=OSError("synthetic failure")):
            self.assertEqual(sub.extract_one("ffmpeg", self.source, item).status, "Failed")
        self.assertFalse(item.path.exists())
        self.assertFalse(list(self.folder.glob(".subtitle-*")))

    def test_validate_folder_and_cli_selection(self):
        sub.validate_folder(self.folder)
        with self.assertRaises(sub.SubtitleError):
            sub.validate_folder(self.folder / "missing")
        parser = cli.build_parser()
        args = parser.parse_args(["extract-subtitles", str(self.source), "--streams", "4", "8", "--output-dir", str(self.folder)])
        self.assertEqual(args.streams, [4, 8])
        self.assertEqual(parser.parse_args(["combine", str(self.folder)]).command, "combine")
        self.assertEqual(parser.parse_args(["fix-metadata", str(self.source)]).command, "fix-metadata")
        self.assertEqual(parser.parse_args(["add-chapters", str(self.source), "--chapter-map", "x.csv"]).command, "add-chapters")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/FFprobe not on PATH")
class MediaIntegrationTests(unittest.TestCase):
    def test_mp4_and_mkv_multiple_tracks_and_timing(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            first = folder / "first.srt"
            second = folder / "second.srt"
            first.write_text("1\n00:00:01,000 --> 00:00:02,000\nCafé\n\n2\n00:00:02,100 --> 00:00:02,500\nCafé\n\n", encoding="utf-8")
            second.write_text("1\n00:00:00,500 --> 00:00:01,500\nAnother cue\n\n", encoding="utf-8")
            for suffix, codec in (("mp4", "mov_text"), ("mkv", "srt")):
                with self.subTest(suffix=suffix):
                    source = folder / f"Movie (Extended).{suffix}"
                    output = folder / suffix
                    output.mkdir()
                    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=64x64:r=10:d=3", "-i", str(first), "-i", str(second), "-map", "0:v:0", "-map", "1:s:0", "-map", "2:s:0", "-c:v", "mpeg4", "-c:s", codec, "-metadata:s:s:0", "language=eng", "-metadata:s:s:1", "language=eng", "-disposition:s:1", "forced", str(source)], check=True)
                    original = hashlib.sha256(source.read_bytes()).hexdigest()
                    tracks = sub.probe_tracks("ffprobe", source)
                    self.assertEqual(len(tracks), 2)
                    plan = sub.plan_extractions(source, output, tracks)
                    results = [sub.extract_one("ffmpeg", source, item) for item in plan]
                    self.assertTrue(all(r.status == "Successful" for r in results), results)
                    text = plan[0].path.read_text(encoding="utf-8")
                    self.assertEqual(text.count("Café"), 2)
                    self.assertIn("00:00:01,000 --> 00:00:02,000", text)
                    self.assertIn("00:00:00,500 --> 00:00:01,500", plan[1].path.read_text(encoding="utf-8"))
                    self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original)
                    self.assertEqual(sub.extract_one("ffmpeg", source, plan[0]).status, "Skipped")


if __name__ == "__main__":
    unittest.main()
