"""Regression coverage for configurable AAC encoding and unchanged stream-copy paths."""
import argparse
import json
import shutil
import struct
import threading
import subprocess
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

import audiobook_chapters as cli
from audiobook_app import AudioBookApp


class EncodingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.parser = cli.build_parser()

    def test_bitrate_validation_and_defaults(self):
        for value, expected in [("96k", "96k"), ("128K", "128k"), ("96000", "96k"), ("112.5k", "112500")]:
            self.assertEqual(cli.normalize_aac_bitrate(value), expected)
        for value in ("", "abc", "0k", "-96k", "7k", "513k", "nan", "96k; echo", "8.0001k"):
            with self.subTest(value=value), self.assertRaises(cli.ChapterToolError):
                cli.normalize_aac_bitrate(value)
        for command in (["combine", "book"], ["add-chapters", "book.mp3", "--chapter-map", "map.csv"],
                        ["batch-add-chapters", "books", "--mode", "interval"], ["batch-run-manifest", "manifest.json"]):
            with self.subTest(command=command):
                args = self.parser.parse_args(command)
                self.assertEqual((args.encoder, args.bitrate), ("aac", None))
                self.assertEqual(cli.effective_bitrate_mode(args), "match")
                args = self.parser.parse_args([*command, "--encoder", "libfdk_aac", "--bitrate", "128k"])
                self.assertEqual((args.encoder, args.bitrate), ("libfdk_aac", "128k"))
                self.assertEqual(cli.effective_bitrate_mode(args), "fixed")

    def test_bitrate_plans(self):
        low = (Path("low.mp3"), 100, {"streams": [{"codec_type": "audio", "bit_rate": "64000"}, {"codec_type": "video", "bit_rate": "999999"}]})
        high = (Path("high.mp3"), 300, {"streams": [{"codec_type": "audio", "bit_rate": "128000"}]})
        self.assertEqual(cli.plan_encoding([low], "match", "invalid").target_rates, (64000,))
        self.assertEqual(cli.plan_encoding([low], "fixed", "96k").estimated_bytes, 1200000)
        self.assertEqual(cli.plan_encoding([low], "maximum", "96k").target_rates, (64000,))
        self.assertEqual(cli.plan_encoding([high], "maximum", "96k").target_rates, (96000,))
        self.assertEqual(cli.plan_encoding([low, high], "match", "96k", combine=True).target_rates, (112000,))
        unknown = (Path("unknown.opus"), 100, {"streams": [{"codec_type": "audio"}], "format": {"bit_rate": "999999"}})
        with self.assertRaisesRegex(cli.ChapterToolError, "Choose Fixed bitrate"):
            cli.plan_encoding([unknown], "match", "96k")
        self.assertEqual(cli.plan_encoding([unknown], "fixed", "48k").target_rates, (48000,))
        pcm = (Path("pcm.wav"), 100, {"streams": [{"codec_type": "audio", "bit_rate": "1536000"}]})
        self.assertEqual(cli.plan_encoding([pcm], "match", "96k").target_rates, (512000,))

    def test_detect_selected_ffmpeg_and_no_fallback(self):
        listing = "Encoders:\n A....D aac Native AAC\n A..... libfdk_aac FDK AAC\n V..... libfdk_xhe_aac Other\n A..... libopus Opus\n"
        with patch.object(cli, "resolve_tool", return_value="custom ffmpeg.exe"), patch.object(cli.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, listing, "")) as run:
            self.assertEqual(cli.detect_aac_encoders("specified"), {"aac", "libfdk_aac"})
            self.assertEqual(run.call_args.args[0], ["custom ffmpeg.exe", "-hide_banner", "-encoders"])
        with patch.object(cli, "detect_aac_encoders", return_value={"aac"}):
            with self.assertRaisesRegex(cli.ChapterToolError, "No substitute encoder"):
                cli.validate_aac_encoding("ffmpeg", "libfdk_aac", "96k")
        with patch.object(cli, "resolve_tool", return_value="bad"), patch.object(cli.subprocess, "run", side_effect=subprocess.TimeoutExpired("bad", 8)):
            with self.assertRaises(cli.ChapterToolError):
                cli.detect_aac_encoders("bad")

    def test_vbr_and_profile_flags(self):
        source = (Path("source.wav"), 10, {"streams": [{"codec_type": "audio", "channels": 2, "bit_rate": "64000"}]})
        for encoder, quality, flag in [("aac", 1.5, "-q:a"), ("libfdk_aac", 4, "-vbr")]:
            args = self.parser.parse_args(["combine", "book", "--encoder", encoder, "--bitrate-mode", "vbr", "--quality", str(quality)])
            plan = cli.plan_encoding([source], "vbr", "96k", **cli.encoding_settings(args))
            self.assertIsNone(plan.estimated_bytes)
            with patch.object(cli, "detect_aac_encoders", return_value={encoder}):
                flags = cli.encoding_args(args, "ffmpeg", plan, preflight=False)
            self.assertIn(flag, flags)
            self.assertNotIn("-b:a", flags)
        for profile in cli.AAC_PROFILES:
            args = self.parser.parse_args(["combine", "book", "--encoder", "libfdk_aac", "--profile", profile, "--bitrate", "64k"])
            plan = cli.plan_encoding([source], "fixed", "64k", **cli.encoding_settings(args))
            with patch.object(cli, "detect_aac_encoders", return_value={"libfdk_aac"}):
                flags = cli.encoding_args(args, "ffmpeg", plan, preflight=False)
            self.assertEqual(flags[flags.index("-profile:a")+1], profile)
        for encoder, profile, mode, quality in [("aac", "aac_he", "fixed", None), ("libfdk_aac", "aac_he", "vbr", 2), ("libfdk_aac", "aac_low", "vbr", 2.5), ("aac", "aac_low", "vbr", 0)]:
            with self.assertRaises(cli.ChapterToolError):
                cli.validate_options(encoder, profile, mode, quality)
        mono = (Path("mono.wav"), 10, {"streams": [{"codec_type": "audio", "channels": 1}]})
        with self.assertRaisesRegex(cli.ChapterToolError, "stereo"):
            cli.plan_encoding([mono], "fixed", "64k", encoder="libfdk_aac", profile="aac_he_v2")

    def test_optional_aac_copy(self):
        path = self.root / "book.m4a"
        path.write_bytes(b"audio")
        stream = {"codec_type": "audio", "codec_name": "aac", "profile": "LC", "sample_rate": "44100", "channels": 2,
                  "channel_layout": "stereo", "time_base": "1/44100", "extradata_hash": "SHA256:abc", "bit_rate": "64000",
                  "start_time": "0", "duration": "10"}
        info = {"streams": [stream], "format": {"format_name": "mov,mp4,m4a"}}
        source = (path, 10, info)
        self.assertFalse(cli.plan_encoding([source], "match", "96k").copy)
        self.assertTrue(cli.plan_encoding([source], "match", "96k", preserve_aac=True).copy)
        self.assertFalse(cli.plan_encoding([source, source], "match", "96k", combine=True, preserve_aac=True).copy)
        info["_aac_packet_timing"] = (440320, 1024)
        self.assertTrue(cli.plan_encoding([source, source], "match", "96k", combine=True, preserve_aac=True).copy)
        trimmed = (path, 10, {**info, "_aac_packet_timing": (None, "priming or padding detected")})
        plan = cli.plan_encoding([source, trimmed], "match", "96k", combine=True, preserve_aac=True)
        self.assertFalse(plan.copy)
        self.assertIn("priming or padding", plan.note)
        other = (path, 10, {"streams": [dict(stream, extradata_hash="SHA256:different")], "format": info["format"]})
        plan = cli.plan_encoding([source, other], "match", "96k", combine=True, preserve_aac=True)
        self.assertFalse(plan.copy)
        self.assertIn("different AAC configurations", plan.note)

    def _fake_ffmpeg(self, command):
        Path(command[-1]).write_bytes(b"encoded output")
        return subprocess.CompletedProcess(command, 0)

    def test_combine_passes_selected_encoder_and_bitrate(self):
        folder = self.root / "Book"
        folder.mkdir()
        for name in ("01.mp3", "02.mp3"):
            (folder / name).write_bytes(b"original")
        args = self.parser.parse_args(["combine", str(folder), "--author", "Author", "--encoder", "libfdk_aac", "--bitrate", "128k", "--yes"])
        with patch.object(cli, "resolve_tool", side_effect=lambda value, label: value), patch.object(cli, "detect_aac_encoders", return_value={"aac", "libfdk_aac"}), patch.object(cli, "probe_audio", return_value=(2.0, {})), patch.object(cli, "verify_output"), patch.object(cli, "run_ffmpeg", side_effect=self._fake_ffmpeg) as run:
            cli.combine_audio(args)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("-c:a") + 1], "libfdk_aac")
        self.assertEqual(command[command.index("-b:a") + 1], "128k")
        self.assertEqual((folder / "01.mp3").read_bytes(), b"original")

    def test_add_chapters_encode_and_stream_copy(self):
        mapping = self.root / "chapters.csv"
        mapping.write_text("start,title\n00:00:00,Intro\n", encoding="utf-8")
        for suffix in (".mp3", ".m4b"):
            with self.subTest(suffix=suffix):
                source = self.root / ("source" + suffix)
                source.write_bytes(b"original")
                output = self.root / (suffix[1:] + "-output.m4b")
                args = self.parser.parse_args(["add-chapters", str(source), "--chapter-map", str(mapping), "--output", str(output), "--encoder", "libfdk_aac", "--bitrate", "64k", "--yes"])
                with patch.object(cli, "resolve_tool", side_effect=lambda value, label: value), patch.object(cli, "detect_aac_encoders", return_value={"libfdk_aac"}) as detect, patch.object(cli, "probe_audio", return_value=(2.0, {})), patch.object(cli, "verify_output"), patch.object(cli, "run_ffmpeg", side_effect=self._fake_ffmpeg) as run:
                    cli.add_chapters(args)
                command = run.call_args.args[0]
                if suffix == ".m4b":
                    detect.assert_not_called()
                    self.assertEqual(command[command.index("-c") + 1], "copy")
                    self.assertNotIn("-b:a", command)
                else:
                    self.assertEqual(command[command.index("-c:a") + 1], "libfdk_aac")
                    self.assertEqual(command[command.index("-b:a") + 1], "64k")
                self.assertEqual(source.read_bytes(), b"original")

    def test_batch_and_fallback_propagation(self):
        source = self.root / "Book.mp3"
        source.write_bytes(b"original")
        manifest = self.root / "jobs.json"
        manifest.write_text(json.dumps([{"audio": str(source)}]), encoding="utf-8")
        with patch.object(cli, "add_chapters") as add:
            cli.batch_run_manifest(self.parser.parse_args(["batch-run-manifest", str(manifest), "--encoder", "libfdk_aac", "--bitrate", "80k", "--profile", "aac_he", "--preserve-aac"]))
            job = add.call_args.args[0]
            self.assertEqual((job.encoder, job.bitrate), ("libfdk_aac", "80k"))
            self.assertEqual((job.profile, job.preserve_aac), ("aac_he", True))
        args = self.parser.parse_args(["batch-add-chapters", str(self.root), "--mode", "interval", "--encoder", "libfdk_aac", "--bitrate", "80k", "--yes"])
        with patch.object(cli, "resolve_tool", side_effect=lambda value, label: value), patch.object(cli, "probe_audio", return_value=(120.0, {})), patch.object(cli, "detect_aac_encoders", return_value={"libfdk_aac"}), patch("builtins.input", return_value=""), patch.object(cli, "batch_run_manifest") as batch:
            cli.batch_add_chapters(args)
            self.assertEqual((batch.call_args.args[0].encoder, batch.call_args.args[0].bitrate), ("libfdk_aac", "80k"))
        with patch.object(cli, "resolve_tool", side_effect=lambda value, label: value), patch.object(cli, "probe_audio", return_value=(120.0, {})), patch.object(cli, "detect_aac_encoders", return_value={"libfdk_aac"}), patch("builtins.input", side_effect=["y", "ALL", ""]), patch.object(cli, "batch_run_manifest") as batch:
            cli.run_periodic_fallback(args, [{"audio": source, "duration": 120.0, "reason": "No match"}], self.root, self.root / "Output", "ffmpeg", "ffprobe")
            self.assertEqual((batch.call_args.args[0].encoder, batch.call_args.args[0].bitrate), ("libfdk_aac", "80k"))


class EncodingPreferencesTests(unittest.TestCase):
    def setUp(self):
        try:
            with patch("audiobook_app.load_preferences", return_value={}):
                self.app = AudioBookApp()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.app.destroy)

    @staticmethod
    def widgets(parent):
        for child in parent.winfo_children():
            yield child
            yield from EncodingPreferencesTests.widgets(child)

    def test_optional_encoder_help_opens_packaged_guide(self):
        import audiobook_app
        with patch.object(cli, "detect_aac_encoders", return_value={"aac"}), patch.object(self.app, "open_encoder_setup_guide") as open_guide:
            dialog = self.app.show_preferences()
            button = next(w for w in self.widgets(dialog) if isinstance(w, ttk.Button) and w.cget("text") == "How to enable additional encoders")
            self.app.update()
            self.assertTrue(button.winfo_ismapped())
            self.assertLessEqual(button.winfo_rooty() + button.winfo_height(), dialog.winfo_rooty() + dialog.winfo_height())
            button.invoke()
            open_guide.assert_called_once_with(dialog)
            dialog.destroy()
        guide = audiobook_app.APP_DIR / audiobook_app.ENCODER_SETUP_GUIDE
        self.assertTrue(guide.is_file())
        if audiobook_app.os.name == "nt":
            with patch("audiobook_app.os.startfile") as opener:
                self.app.open_encoder_setup_guide()
                opener.assert_called_once_with(str(guide))
        else:
            with patch("audiobook_app.webbrowser.open", return_value=True) as opener:
                self.app.open_encoder_setup_guide()
                opener.assert_called_once_with(guide.as_uri())

    def test_preferences_detect_save_and_restore(self):
        with patch.object(cli, "detect_aac_encoders", return_value={"aac", "libfdk_aac"}), patch.object(cli, "available_fdk_profiles", return_value=set(cli.AAC_PROFILES)), patch("audiobook_app.save_preferences") as save:
            dialog = self.app.show_preferences()
            widgets = list(self.widgets(dialog))
            fdk = next(w for w in widgets if isinstance(w, ttk.Radiobutton) and str(w.cget("value")) == "libfdk_aac")
            self.assertTrue(fdk.instate(["disabled"]))
            deadline = time.monotonic() + 3
            while fdk.instate(["disabled"]) and time.monotonic() < deadline:
                self.app.update()
                time.sleep(.02)
            self.assertFalse(fdk.instate(["disabled"]))
            fdk.invoke()
            profile = next(w for w in widgets if isinstance(w, ttk.Combobox) and "HE-AAC v1" in w.cget("values"))
            profile.set("HE-AAC v1")
            mode = next(w for w in widgets if isinstance(w, ttk.Combobox) and "Match source bitrate" in w.cget("values"))
            bitrate = next(w for w in widgets if isinstance(w, ttk.Combobox) and "96" in tuple(map(str, w.cget("values"))))
            self.assertEqual(mode.get(), "Match source bitrate")
            self.assertNotIn("Quality-based VBR", mode.cget("values"))
            profile.set("AAC-LC")
            self.assertIn("Quality-based VBR", mode.cget("values"))
            self.assertTrue(bitrate.instate(["disabled"]))
            mode.set("Fixed bitrate")
            self.assertFalse(bitrate.instate(["disabled"]))
            bitrate.set("112")
            preserve = next(w for w in widgets if isinstance(w, ttk.Checkbutton) and "Preserve compatible" in w.cget("text"))
            preserve.invoke()
            mode.set("Quality-based VBR")
            quality = next(w for w in widgets if isinstance(w, ttk.Combobox) and tuple(map(str, w.cget("values"))) == ("1", "2", "3", "4", "5"))
            quality.set("4")
            mode.set("Fixed bitrate")
            next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == "Save").invoke()
            self.assertEqual(save.call_args.args[0]["aac_encoder"], "libfdk_aac")
            self.assertEqual(save.call_args.args[0]["aac_bitrate"], "112k")
            self.assertEqual(save.call_args.args[0]["aac_bitrate_mode"], "fixed")
            self.assertEqual(save.call_args.args[0]["aac_fdk_quality"], "4")
            self.assertTrue(save.call_args.args[0]["preserve_aac"])
            dialog = self.app.show_preferences()
            widgets = list(self.widgets(dialog))
            next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == "Restore Defaults").invoke()
            next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == "Save").invoke()
            self.assertEqual((self.app.preferences["aac_encoder"], self.app.preferences["aac_bitrate"]), ("aac", "96k"))
            self.assertEqual(self.app.preferences["aac_bitrate_mode"], "match")
            self.assertEqual(self.app.preferences["aac_fdk_quality"], "3")
            self.assertFalse(self.app.preferences["preserve_aac"])

    def test_review_stream_copy_ignores_unavailable_encoder(self):
        self.app.preferences.update(aac_encoder="libfdk_aac", aac_bitrate="invalid")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "book.m4b"
            path.write_bytes(b"original")
            def inspect_dialog():
                dialog = next(w for w in self.app.winfo_children() if isinstance(w, tk.Toplevel))
                widgets = list(self.widgets(dialog))
                self.assertTrue(all(w.instate(["disabled"]) for w in widgets if isinstance(w, ttk.Combobox)))
                tree = next(w for w in widgets if isinstance(w, ttk.Treeview))
                self.assertIn("stream copy", tree.item(tree.get_children()[0], "values")[2])
                next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == "Continue").invoke()
            with patch.object(cli, "resolve_tool", return_value="ffprobe"), patch.object(cli, "probe_audio", return_value=(60, {"streams": [{"codec_type": "audio", "bit_rate": "64000"}]})), patch.object(cli, "detect_aac_encoders") as detect:
                self.app.after(100, inspect_dialog)
                summary, flags = self.app._review_encoding([path], self.app)
                self.assertIn("Stream copy", summary)
                self.assertEqual(flags, [])
                detect.assert_not_called()

    def test_live_review_modes(self):
        def inspect_dialog():
            dialog = next(w for w in self.app.winfo_children() if isinstance(w, tk.Toplevel))
            widgets = list(self.widgets(dialog))
            mode = next(w for w in widgets if isinstance(w, ttk.Combobox) and "Match source bitrate" in w.cget("values"))
            bitrate = next(w for w in widgets if isinstance(w, ttk.Combobox) and "96" in tuple(map(str, w.cget("values"))))
            tree = next(w for w in widgets if isinstance(w, ttk.Treeview))
            def row():
                return tree.item(tree.get_children()[0], "values")
            self.assertEqual(row()[1:], ("64 kbps", "64 kbps", "782.9 MB"))
            self.assertTrue(bitrate.instate(["disabled"]))
            mode.set("Fixed bitrate")
            bitrate.set("96")
            self.assertEqual(row()[2:], ("96 kbps", "1,174.3 MB"))
            mode.set("Maximum bitrate")
            self.assertEqual(row()[2], "64 kbps")
            bitrate.set("48")
            self.assertEqual(row()[2:], ("48 kbps", "587.2 MB"))
            mode.set("Quality-based VBR")
            self.assertEqual(row()[2:], ("VBR quality 1", "Content-dependent"))
            self.assertTrue(bitrate.instate(["disabled"]))
            mode.set("Maximum bitrate")
            self.assertEqual(row()[2:], ("48 kbps", "587.2 MB"))
            next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == "Continue").invoke()
        with patch.object(cli, "resolve_tool", return_value="ffprobe"), patch.object(cli, "probe_audio", return_value=(97859.556, {"streams": [{"codec_type": "audio", "bit_rate": "64000"}]})), patch.object(cli, "detect_aac_encoders", return_value={"aac"}):
            self.app.after(100, inspect_dialog)
            timeout = self.app.after(3000, lambda: [w.destroy() for w in self.app.winfo_children() if isinstance(w, tk.Toplevel)])
            try:
                summary, flags = self.app._review_encoding(["book.mp3"], self.app)
            finally:
                self.app.after_cancel(timeout)
            self.assertNotIn(timeout, self.app.tk.call("after", "info"))
            self.assertIn("587.2 MB", summary)
            self.assertEqual(flags, ["--encoder", "aac", "--bitrate-mode", "maximum", "--bitrate", "48k", "--profile", "aac_low"])

    def test_combined_review_waits_for_packet_timing(self):
        self.app.preferences["preserve_aac"] = True
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("01.m4a", "02.m4a")]
            for path in paths:
                path.write_bytes(b"audio")
            stream = {"codec_type": "audio", "codec_name": "aac", "profile": "LC",
                      "sample_rate": "44100", "channels": 1, "channel_layout": "mono",
                      "time_base": "1/44100", "extradata_hash": "SHA256:abc",
                      "bit_rate": "64000", "start_time": "0", "duration": "2", "duration_ts": 88200}
            def probe(*_):
                return 2, {"streams": [dict(stream)], "format": {"format_name": "mov,mp4,m4a"}}
            release = threading.Event()
            def timing(_ffprobe, sources, **_kwargs):
                release.wait(2)
                sources[0][2]["_aac_packet_timing"] = (None, "AAC priming or padding detected")
            observed = []
            jobs = []
            def inspect_pending():
                dialog = next(w for w in self.app.winfo_children() if isinstance(w, tk.Toplevel))
                button = next(w for w in self.widgets(dialog) if isinstance(w, ttk.Button) and w.cget("text") == "Continue")
                observed.append(button.instate(["disabled"]))
                release.set()
                def inspect_ready():
                    if button.instate(["disabled"]):
                        jobs.append(self.app.after(50, inspect_ready))
                        return
                    observed.append(any(isinstance(w, ttk.Label) and "priming or padding" in w.cget("text")
                                        for w in self.widgets(dialog)))
                    button.invoke()
                jobs.append(self.app.after(150, inspect_ready))
            with patch.object(cli, "resolve_tool", return_value="ffprobe"), patch.object(cli, "probe_audio", side_effect=probe), patch.object(cli, "detect_aac_encoders", return_value={"aac"}), patch.object(cli, "prepare_combined_aac_timing", side_effect=timing):
                jobs.append(self.app.after(50, inspect_pending))
                jobs.append(self.app.after(3000, lambda: [w.destroy() for w in self.app.winfo_children() if isinstance(w, tk.Toplevel)]))
                try:
                    result = self.app._review_encoding(paths, self.app, combine=True)
                finally:
                    release.set()
                    for job in jobs:
                        self.app.after_cancel(job)
                self.assertEqual(observed, [True, True])
                self.assertIsNotNone(result)
                self.assertIn("--preserve-aac", result[1])

    def test_unavailable_saved_fdk_stays_selected_and_layout_fits(self):
        self.app.preferences.update(aac_encoder="libfdk_aac", aac_bitrate="128k")
        with patch.object(cli, "detect_aac_encoders", return_value={"aac"}), patch("audiobook_app.save_preferences") as save, patch("audiobook_app.messagebox.showerror") as error:
            dialog = self.app.show_preferences()
            widgets = list(self.widgets(dialog))
            fdk = next(w for w in widgets if isinstance(w, ttk.Radiobutton) and str(w.cget("value")) == "libfdk_aac")
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                self.app.update()
                if any(isinstance(w, ttk.Label) and "FDK AAC: unavailable" in str(w.cget("text")) for w in widgets):
                    break
                time.sleep(.02)
            self.assertTrue(fdk.instate(["disabled", "selected"]))
            save_button = next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == "Save")
            self.assertTrue(save_button.winfo_ismapped())
            self.assertLessEqual(save_button.winfo_rooty() + save_button.winfo_height(), dialog.winfo_rooty() + dialog.winfo_height())
            save_button.invoke()
            error.assert_called_once()
            save.assert_not_called()
            dialog.destroy()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/FFprobe not on PATH")
class EncodingIntegrationTests(unittest.TestCase):
    def test_real_vbr_and_preserve_m4a(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.m4a"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "3", "-c:a", "aac", str(source)], check=True)
            mapping = root / "map.csv"
            mapping.write_text("start,title\n00:00:00,Intro\n00:00:01,Second\n", encoding="utf-8")
            original = source.read_bytes()
            output = root / "copy.m4b"
            self.assertEqual(cli.main(["add-chapters", str(source), "--chapter-map", str(mapping), "--output", str(output), "--preserve-aac", "--yes"]), 0)
            def audio_hash(path):
                return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-c", "copy", "-f", "hash", "-"], text=True)
            self.assertEqual(audio_hash(source), audio_hash(output))
            self.assertEqual(source.read_bytes(), original)
            vbr = root / "vbr.m4b"
            self.assertEqual(cli.main(["add-chapters", str(source), "--chapter-map", str(mapping), "--output", str(vbr), "--bitrate-mode", "vbr", "--quality", "1.5", "--yes"]), 0)
            self.assertEqual(len(cli.ffprobe_output("ffprobe", vbr)["chapters"]), 2)

    @staticmethod
    def decoded_pcm(path, *, seek=None, length=None):
        args = ["ffmpeg", "-v", "error"]
        if seek is not None:
            args += ["-ss", str(seek)]
        args += ["-i", str(path), "-map", "0:a:0"]
        if length is not None:
            args += ["-t", str(length)]
        return subprocess.check_output([*args, "-f", "s16le", "-acodec", "pcm_s16le", "-"])

    @staticmethod
    def packet_hashes(path):
        result = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_packets",
                                          "-show_data_hash", "sha256", "-show_entries", "packet=data_hash", "-of", "json", str(path)])
        return [packet["data_hash"] for packet in json.loads(result)["packets"]]

    def assert_seek_second_tone(self, output, chapter_start=2.0):
        # Seek to the second chapter and confirm that the following audio is the
        # second, distinguishable 880 Hz test tone rather than the first 440 Hz.
        data = self.decoded_pcm(output, seek=chapter_start + .05, length=.1)
        samples = struct.unpack(f"<{len(data)//2}h", data)
        crossings = sum((a < 0) != (b < 0) for a,b in zip(samples,samples[1:]))
        self.assertGreater(crossings, 150)
        self.assertLess(crossings, 200)

    def test_real_combined_aac_and_mixed_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "tracks"
            folder.mkdir()
            for name, freq in (("01.m4a", 440), ("02.m4a", 880)):
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100", "-t", "2", "-c:a", "aac", str(folder / name)], check=True)
            sources = [(p, *cli.probe_audio("ffprobe", p)) for p in sorted(folder.iterdir())]
            cli.prepare_combined_aac_timing("ffprobe", sources)
            plan = cli.plan_encoding(sources, "match", "96k", combine=True, preserve_aac=True)
            self.assertFalse(plan.copy)
            self.assertIn("priming", plan.note)
            originals = {p:p.read_bytes() for p,_,_ in sources}
            expected_bytes = sum(len(self.decoded_pcm(p)) for p,_,_ in sources)
            output = root / "reencoded.m4b"
            self.assertEqual(cli.main(["combine", str(folder), "--author", "Test", "--output", str(output), "--preserve-aac", "--yes"]), 0)
            self.assertEqual(len(self.decoded_pcm(output)), expected_bytes)
            self.assertEqual(len(cli.ffprobe_output("ffprobe", output)["chapters"]), 2)
            self.assert_seek_second_tone(output)
            # The same timing correction also applies without the preservation option.
            default = root / "default.m4b"
            self.assertEqual(cli.main(["combine", str(folder), "--author", "Test", "--output", str(default), "--bitrate", "64k", "--yes"]), 0)
            self.assertEqual(len(self.decoded_pcm(default)), expected_bytes)
            # Force the large-selection staging path with two tiny fixtures.
            staged = root / "staged.m4b"
            with patch.object(cli, "MAX_DECODE_INPUTS", 1), patch.object(cli, "DECODE_BATCH_INPUTS", 1):
                self.assertEqual(cli.main(["combine", str(folder), "--author", "Test", "--output", str(staged), "--bitrate", "64k", "--yes"]), 0)
            self.assertEqual(len(self.decoded_pcm(staged)), expected_bytes)
            self.assert_seek_second_tone(staged)
            self.assertEqual({p:p.read_bytes() for p in originals}, originals)
            (folder / "02.m4a").unlink()
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=sample_rate=48000", "-t", "2", str(folder / "02.wav")], check=True)
            mixed = root / "mixed.m4b"
            self.assertEqual(cli.main(["combine", str(folder), "--author", "Test", "--output", str(mixed), "--preserve-aac", "--bitrate", "64k", "--yes"]), 0)
            self.assertEqual(len(self.decoded_pcm(mixed)), expected_bytes)
            self.assertEqual(len(cli.ffprobe_output("ffprobe", mixed)["chapters"]), 2)

    def test_real_contiguous_aac_combines_without_reencoding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tracks = root / "tracks"
            tracks.mkdir()
            # Raw ADTS has no per-track edit list. Remux to M4A to construct test
            # inputs with full, untrimmed, contiguous packets, not as a proposed
            # conversion workflow for actual user audio.
            for name, freq in (("01", 440), ("02", 880)):
                raw = root / (name + ".aac")
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100",
                                "-t", "2", "-c:a", "aac", "-f", "adts", str(raw)], check=True)
                subprocess.run(["ffmpeg", "-v", "error", "-i", str(raw), "-c:a", "copy", str(tracks / (name + ".m4a"))], check=True)
            cover = root / "cover.png"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=32x32", "-frames:v", "1", str(cover)], check=True)
            covered = root / "covered.m4a"
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(tracks / "01.m4a"), "-i", str(cover),
                            "-map", "0:a", "-map", "1:v", "-c", "copy", "-disposition:v:0", "attached_pic", str(covered)], check=True)
            covered.replace(tracks / "01.m4a")
            sources = [(p, *cli.probe_audio("ffprobe", p)) for p in sorted(tracks.iterdir())]
            cli.prepare_combined_aac_timing("ffprobe", sources)
            plan = cli.plan_encoding(sources, "match", "96k", combine=True, preserve_aac=True)
            self.assertTrue(plan.copy, plan.note)
            expected_ticks = sum(info["_aac_packet_timing"][0] for _,_,info in sources)
            output = root / "copied.m4b"
            self.assertEqual(cli.main(["combine", str(tracks), "--author", "Test", "--output", str(output), "--preserve-aac", "--yes"]), 0)
            expected_hashes = [h for p,_,_ in sources for h in self.packet_hashes(p)]
            self.assertEqual(self.packet_hashes(output), expected_hashes)
            self.assertEqual(cli.scan_contiguous_aac_packets("ffprobe", output, expected_ticks), (expected_ticks, 1024))
            self.assertEqual(len(self.decoded_pcm(output)), sum(len(self.decoded_pcm(p)) for p,_,_ in sources))
            boundary = sources[0][2]["_aac_packet_timing"][0] / 44100
            self.assert_seek_second_tone(output, boundary)
            info = cli.ffprobe_output("ffprobe", output)
            self.assertTrue(any(st.get("disposition", {}).get("attached_pic") for st in info["streams"]))
            self.assertAlmostEqual(float(info["chapters"][1]["start_time"]), boundary, delta=.001)

    def test_combiner_preserves_first_track_cover(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tracks = root / "tracks"
            tracks.mkdir()
            cover = root / "cover.png"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=32x32", "-frames:v", "1", str(cover)], check=True)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=sample_rate=44100", "-i", str(cover), "-t", "2",
                            "-map", "0:a", "-map", "1:v", "-c:a", "aac", "-c:v", "copy", "-disposition:v:0", "attached_pic", str(tracks / "01.m4a")], check=True)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=sample_rate=44100", "-t", "2", "-c:a", "aac", str(tracks / "02.m4a")], check=True)
            destination = root / "output.m4b"
            self.assertEqual(cli.main(["combine", str(tracks), "--author", "Test", "--output", str(destination), "--preserve-aac", "--yes"]), 0)
            info = cli.ffprobe_output("ffprobe", destination)
            self.assertTrue(any(st.get("disposition", {}).get("attached_pic") for st in info["streams"]))

    def test_real_fdk_profiles_and_vbr(self):
        if "libfdk_aac" not in cli.detect_aac_encoders("ffmpeg"):
            self.skipTest("Configured FFmpeg has no FDK AAC")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "stereo.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=sample_rate=44100", "-ac", "2", "-t", "3", str(source)], check=True)
            mapping = root / "map.csv"
            mapping.write_text("start,title\n00:00:00,Intro\n", encoding="utf-8")
            for profile in cli.AAC_PROFILES:
                self.assertEqual(cli.main(["add-chapters", str(source), "--chapter-map", str(mapping), "--output", str(root / (profile+".m4b")), "--encoder", "libfdk_aac", "--profile", profile, "--bitrate", "64k", "--yes"]), 0)
            self.assertEqual(cli.main(["add-chapters", str(source), "--chapter-map", str(mapping), "--output", str(root / "vbr.m4b"), "--encoder", "libfdk_aac", "--bitrate-mode", "vbr", "--quality", "3", "--yes"]), 0)

    def test_real_native_encoding_and_copy(self):
        if "aac" not in cli.detect_aac_encoders("ffmpeg"):
            self.skipTest("Native AAC unsupported")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.wav"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=color=pink:sample_rate=44100", "-t", "3", str(source)], check=True)
            original = source.read_bytes()
            mapping = root / "map.csv"
            mapping.write_text("start,title\n00:00:00,Intro\n00:00:01,Second\n", encoding="utf-8")
            encoded = root / "encoded.m4b"
            self.assertEqual(cli.main(["add-chapters", str(source), "--chapter-map", str(mapping), "--output", str(encoded), "--encoder", "aac", "--bitrate", "64k", "--yes"]), 0)
            self.assertEqual(source.read_bytes(), original)
            copied = root / "copied.m4b"
            self.assertEqual(cli.main(["add-chapters", str(encoded), "--chapter-map", str(mapping), "--output", str(copied), "--encoder", "libfdk_aac", "--bitrate", "128k", "--yes"]), 0)
            def audio_hash(path):
                return subprocess.check_output(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-map", "0:a:0", "-c", "copy", "-f", "hash", "-"], text=True)
            self.assertEqual(audio_hash(encoded), audio_hash(copied))
            info = cli.ffprobe_output("ffprobe", copied)
            self.assertEqual(len(info["chapters"]), 2)

            # The combiner must also use the selected target, not the old hard-coded default.
            tracks = root / "Tracks"
            tracks.mkdir()
            shutil.copyfile(source, tracks / "01.wav")
            shutil.copyfile(source, tracks / "02.wav")
            combined = root / "combined.m4b"
            self.assertEqual(cli.main(["combine", str(tracks), "--author", "Test", "--output", str(combined), "--encoder", "aac", "--bitrate", "128k", "--yes"]), 0)
            info = cli.ffprobe_output("ffprobe", combined)
            self.assertEqual(len(info["chapters"]), 2)
            self.assertEqual(next(stream["codec_name"] for stream in info["streams"] if stream["codec_type"] == "audio"), "aac")


if __name__ == "__main__":
    unittest.main()
