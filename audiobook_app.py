#!/usr/bin/env python3
"""Windows desktop interface for Audiobook Combiner and Metadata Fixer."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
import queue
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
import tkinter as tk
from urllib.parse import quote_plus

import audiobook_chapters as chapter_cli
import audiobook_research as chapter_research
import subtitle_extractor as subtitles


APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
TEMPLATE = RESOURCE_DIR / "templates" / "Chapter_Research_Notes.template.md"
APP_NAME = "Audiobook Combiner and Metadata Fixer"
APP_VERSION = "1.2.0"
ENCODER_SETUP_GUIDE = "FFmpeg_Installation_and_Advanced_Encoder_Setup.md"


def preferences_path() -> Path:
    root = Path(os.environ.get("APPDATA", Path.home() / ".config"))
    return root / "AudioBookCombiner" / "preferences.json"


def load_preferences() -> dict:
    path = preferences_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {
        "incoming_dir": str(APP_DIR / "Incoming"),
        "output_dir": str(APP_DIR / "Output"),
        "subtitle_extractions_dir": "",
        "ffmpeg": "ffmpeg",
        "ffprobe": "ffprobe",
        "aac_encoder": chapter_cli.DEFAULT_AAC_ENCODER,
        "aac_bitrate": chapter_cli.DEFAULT_AAC_BITRATE,
        "aac_bitrate_mode": chapter_cli.DEFAULT_BITRATE_MODE,
    }


def save_preferences(data: dict) -> None:
    path = preferences_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temporary.replace(path)


def fmt_time(ms: int) -> str:
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, milli = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{milli:03d}"


def existing_folder(value: str | Path | None) -> str:
    candidate = Path(value).expanduser() if value else Path.home()
    return str(candidate if candidate.is_dir() else Path.home())


def display_work_areas(window: tk.Misc) -> list[tuple[int, int, int, int]]:
    """Return connected display work areas, including displays left of the primary."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        areas = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE,
                                          wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                          wintypes.LPARAM)
        user32 = ctypes.windll.user32
        get_monitor_info = user32.GetMonitorInfoW
        get_monitor_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
        get_monitor_info.restype = wintypes.BOOL

        @callback_type
        def collect(monitor, dc, rect, data):
            info = MonitorInfo()
            info.cbSize = ctypes.sizeof(info)
            if get_monitor_info(monitor, ctypes.byref(info)):
                work = info.rcWork
                areas.append((work.left, work.top, work.right, work.bottom))
            return True

        if user32.EnumDisplayMonitors(None, None, collect, 0) and areas:
            return areas
    left, top = window.winfo_vrootx(), window.winfo_vrooty()
    return [(left, top, left + window.winfo_vrootwidth(), top + window.winfo_vrootheight())]


def preferences_window_position(location, width: int, height: int,
                                areas: list[tuple[int, int, int, int]],
                                parent_center: tuple[int, int]) -> tuple[int, int]:
    """Restore a visible position or center on the main window's display."""
    if isinstance(location, dict):
        try:
            x, y = int(location["x"]), int(location["y"])
            if any(left <= x and top <= y and x + width <= right and y + height <= bottom
                   for left, top, right, bottom in areas):
                return x, y
        except (KeyError, TypeError, ValueError, OverflowError):
            pass
    px, py = parent_center
    left, top, right, bottom = min(areas, key=lambda area: (
        max(area[0] - px, 0, px - area[2]) ** 2 +
        max(area[1] - py, 0, py - area[3]) ** 2))
    return max(left, left + (right - left - width) // 2), max(top, top + (bottom - top - height) // 2)


class AdvancedEncodingControls:
    def __init__(self, frame, prefs, encoder, mode, row, *, disabled=False):
        self.encoder, self.mode, self.disabled = encoder, mode, disabled
        self.mode_box = next(w for w in frame.winfo_children() if isinstance(w, ttk.Combobox) and str(w.cget("textvariable")) == str(mode))
        self.fdk_profiles = set()
        self.profile = tk.StringVar(value=chapter_cli.AAC_PROFILES.get(prefs.get("aac_profile", "aac_low"), "AAC-LC"))
        self.native = tk.StringVar(value=str(prefs.get("aac_native_quality", 1)))
        self.fdk = tk.StringVar(value=str(prefs.get("aac_fdk_quality", 3)))
        self.preserve = tk.BooleanVar(value=prefs.get("preserve_aac", False))
        ttk.Label(frame, text="AAC profile:").grid(row=row, column=0, sticky="w")
        self.profile_box = ttk.Combobox(frame, textvariable=self.profile, values=list(chapter_cli.AAC_PROFILES.values()), width=15)
        self.profile_box.grid(row=row, column=1, sticky="w", pady=2)
        ttk.Label(frame, text="VBR quality (low to high):").grid(row=row+1, column=0, sticky="w")
        self.native_box = ttk.Combobox(frame, textvariable=self.native, values=chapter_cli.NATIVE_QUALITIES, width=12)
        self.fdk_box = ttk.Combobox(frame, textvariable=self.fdk, values=chapter_cli.FDK_QUALITIES, width=12)
        self.native_box.grid(row=row+1, column=1, sticky="w", pady=2)
        self.fdk_box.grid(row=row+1, column=1, sticky="w", pady=2)
        self.check = ttk.Checkbutton(frame, text="Preserve compatible original AAC audio without re-encoding.", variable=self.preserve)
        self.check.grid(row=row+2, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Label(frame, text="When enabled, compatible AAC is preserved wherever safe; the review explains any required re-encoding. If this option is not selected, the selected encoding settings will apply. Existing M4B chapter and metadata edits always stream-copy.", wraplength=710).grid(row=row+3, column=0, columnspan=4, sticky="w")
        for var in (encoder, mode, self.profile):
            var.trace_add("write", self.refresh)
        self.refresh()

    def refresh(self, *_):
        native = self.encoder.get() == "aac"
        if native and self.profile_key() != "aac_low":
            self.profile.set("AAC-LC")
        self.profile_box.configure(values=["AAC-LC"] if native else [label for key, label in chapter_cli.AAC_PROFILES.items() if key in self.fdk_profiles],
                                   state="disabled" if native or self.disabled else "readonly")
        self.mode_box.configure(values=[label for key, label in chapter_cli.BITRATE_MODES.items()
                                        if key != "vbr" or self.profile_key() == "aac_low"])

        active = not self.disabled and self.mode.get() == chapter_cli.BITRATE_MODES["vbr"]
        self.native_box.configure(state="readonly" if active and native else "disabled")
        self.fdk_box.configure(state="readonly" if active and not native and self.profile_key() == "aac_low" else "disabled")
        if native:
            self.fdk_box.grid_remove()
            self.native_box.grid()
        else:
            self.native_box.grid_remove()
            self.fdk_box.grid()
        self.check.configure(state="disabled" if self.disabled else "normal")

    def set_profiles(self, profiles):
        self.fdk_profiles = set(profiles)
        self.refresh()

    def profile_key(self):
        return next((key for key, label in chapter_cli.AAC_PROFILES.items() if label == self.profile.get()), "")

    def settings(self):
        return dict(encoder=self.encoder.get(), profile=self.profile_key(),
                    quality=(self.native if self.encoder.get() == "aac" else self.fdk).get(),
                    preserve_aac=self.preserve.get())

    def restore(self):
        self.profile.set("AAC-LC")
        self.native.set("1")
        self.fdk.set("3")
        self.preserve.set(False)


class AudioBookApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        # Do not display an undersized window before Tk has measured the home page.
        self.withdraw()
        self.title(APP_NAME)
        self._workflow_maxsize = self.maxsize()
        self._home_size: tuple[int, int] | None = None
        self.preferences = load_preferences()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.current_page: ttk.Frame | None = None
        self.wizard_step = 0
        self.book: dict = {}
        self.chapters: list[chapter_cli.Chapter] = []
        self.notes_path: Path | None = None
        self.process: subprocess.Popen | None = None
        self.process_log: Path | None = None
        self.log_offset = 0
        self._set_style()
        self._build_menu()
        self.show_home()
        self._restore_window_location()
        self.deiconify()

    def _set_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"))
        style.configure("Subtitle.TLabel", font=("Segoe UI", 10))
        style.configure("Section.TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        style.configure("Workflow.TButton", font=("Segoe UI", 12), padding=(14, 12))

    def _build_menu(self) -> None:
        menu = tk.Menu(self)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="Preferences…", command=self.show_preferences)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menu.add_cascade(label="File", menu=file_menu)

        workflow_menu = tk.Menu(menu, tearoff=False)
        workflow_menu.add_command(label="Combine audio files…", command=self.start_combiner_workflow)
        workflow_menu.add_command(label="Fix M4B metadata…", command=self.start_metadata_workflow)
        workflow_menu.add_command(label="Add chapter markers…", command=self.start_chapter_workflow)
        workflow_menu.add_command(label="Extract subtitles…", command=self.start_subtitle_workflow)
        menu.add_cascade(label="Workflows", menu=workflow_menu)

        help_menu = tk.Menu(menu, tearoff=False)
        help_menu.add_command(label="Windows quick start", command=self.open_windows_readme)
        help_menu.add_command(label="FFmpeg and optional encoder setup", command=self.open_encoder_setup_guide)
        help_menu.add_command(label="AI Disclosure", command=self.open_ai_disclosure)
        help_menu.add_command(label="Command-line help", command=self.show_cli_help)
        help_menu.add_command(label="About", command=lambda: messagebox.showinfo(APP_NAME, f"Version {APP_VERSION}\nAudiobook and subtitle tools with a cross-platform command-line workflow."))
        menu.add_cascade(label="Help", menu=help_menu)
        self.config(menu=menu)

    def _replace_page(self, title: str, subtitle: str = "", *, home: bool = False) -> ttk.Frame:
        if not home and self._home_size is not None:
            # The landing page is fixed-size, but workflow pages need room for
            # tables, subtitle previews and chapter maps. Restore their sizing.
            self.minsize(850, 620)
            self.maxsize(*self._workflow_maxsize)
            self.resizable(True, True)
            self.geometry("1040x740")
            self._home_size = None
        if self.current_page:
            self.current_page.destroy()
        page = ttk.Frame(self, padding=24)
        page.pack(fill="both", expand=True)
        ttk.Label(page, text=title, style="Title.TLabel").pack(anchor="w")
        if subtitle:
            ttk.Label(page, text=subtitle, style="Subtitle.TLabel", wraplength=930).pack(anchor="w", pady=(4, 18))
        self.current_page = page
        return page

    def show_home(self) -> None:
        page = self._replace_page("Media Tools", "Choose a workflow. Your media folders can be set in File > Preferences.", home=True)
        choices = ttk.Frame(page)
        choices.pack(fill="x", pady=(18, 12))
        for label, detail, action in [
            ("Combine audio files", "Combine an audiobook assembled from multiple tracks.", self.start_combiner_workflow),
            ("Fix M4B metadata", "Correct tags on an existing M4B without re-encoding its audio.", self.start_metadata_workflow),
            ("Add chapter markers", "Create a chaptered M4B from one audio file or a folder of audiobooks.", self.start_chapter_workflow),
            ("Extract subtitles", "Extract embedded subtitle tracks from a video file into individual SRT files.", self.start_subtitle_workflow),
        ]:
            box = ttk.LabelFrame(choices, text=label, style="Section.TLabelframe", padding=16)
            box.pack(fill="x", pady=8)
            ttk.Label(box, text=detail, wraplength=760).pack(side="left", fill="x", expand=True)
            ttk.Button(box, text="Open", style="Workflow.TButton", command=action).pack(side="right", padx=(16, 0))
        ttk.Label(page, text="The chapter workflow and command-line tool create a new output file and preserve the source.", wraplength=900).pack(anchor="w", pady=(16, 0))
        # Measure the complete layout using the current font, theme and DPI.
        # Setting a geometry before this measurement can leave the fourth card
        # clipped; using the mapped window's size during startup can likewise
        # return an obsolete minimum size.
        self.update_idletasks()
        width = max(850, page.winfo_reqwidth())
        height = page.winfo_reqheight()
        if self.state() == "zoomed":
            self.state("normal")
        self._home_size = (width, height)
        self.minsize(width, height)
        self.maxsize(width, height)
        self.geometry(f"{width}x{height}")
        self.resizable(False, False)

    def show_preferences(self) -> tk.Toplevel:
        dialog = tk.Toplevel(self)
        dialog.withdraw()
        dialog.title("Preferences")
        dialog.transient(self)
        dialog.resizable(True, False)
        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)

        values = {
            "Incoming books": tk.StringVar(value=self.preferences.get("incoming_dir", "")),
            "Output books": tk.StringVar(value=self.preferences.get("output_dir", "")),
            "Subtitle Extractions": tk.StringVar(value=os.path.normpath(self.preferences["subtitle_extractions_dir"]) if self.preferences.get("subtitle_extractions_dir") else ""),
            "FFmpeg executable": tk.StringVar(value=self.preferences.get("ffmpeg", "ffmpeg")),
            "FFprobe executable": tk.StringVar(value=self.preferences.get("ffprobe", "ffprobe")),
        }
        for row, (label, variable) in enumerate(values.items()):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=7)
            ttk.Entry(frame, textvariable=variable, width=66).grid(row=row, column=1, sticky="ew", pady=7)
            if row < 3:
                ttk.Button(frame, text="Browse…", command=lambda var=variable: self._choose_folder(var)).grid(row=row, column=2, padx=(8, 0), pady=7)
            else:
                ttk.Button(frame, text="Browse…", command=lambda var=variable: self._choose_executable(var)).grid(row=row, column=2, padx=(8, 0), pady=7)
        frame.columnconfigure(1, weight=1)

        encoding = ttk.LabelFrame(frame, text="Audio Encoding", padding=10)
        encoding.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        encoder_var = tk.StringVar(value=self.preferences.get("aac_encoder", chapter_cli.DEFAULT_AAC_ENCODER))
        saved_bitrate = self.preferences.get("aac_bitrate", chapter_cli.DEFAULT_AAC_BITRATE)
        try:
            saved_kbps = chapter_cli.bitrate_kbps(saved_bitrate)
        except chapter_cli.ChapterToolError:
            saved_kbps = str(saved_bitrate)
        bitrate_var = tk.StringVar(value=saved_kbps)
        ttk.Radiobutton(encoding, text="FFmpeg Native AAC (default)", value="aac", variable=encoder_var).grid(row=0, column=0, sticky="w")
        fdk_radio = ttk.Radiobutton(encoding, text="Fraunhofer FDK AAC (optional; requires compatible FFmpeg)", value="libfdk_aac", variable=encoder_var, state="disabled")
        fdk_radio.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        status = tk.StringVar(value="Checking configured FFmpeg for AAC encoders...")
        ttk.Label(encoding, textvariable=status, wraplength=610).grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 6))
        mode_var = tk.StringVar(value=chapter_cli.BITRATE_MODES.get(self.preferences.get("aac_bitrate_mode"), chapter_cli.BITRATE_MODES[chapter_cli.DEFAULT_BITRATE_MODE]))
        ttk.Label(encoding, text="Bitrate mode:").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Combobox(encoding, textvariable=mode_var, values=list(chapter_cli.BITRATE_MODES.values()), state="readonly", width=24).grid(row=3, column=1, sticky="w", pady=4)
        ttk.Label(encoding, text="Fixed / maximum bitrate (kbps):").grid(row=4, column=0, sticky="w", pady=4)
        bitrate_box = ttk.Combobox(encoding, textvariable=bitrate_var, values=chapter_cli.AAC_BITRATE_PRESETS, width=12)
        bitrate_box.grid(row=4, column=1, sticky="w", pady=4)
        advanced = AdvancedEncodingControls(encoding, self.preferences, encoder_var, mode_var, 6)
        estimate = tk.StringVar()
        ttk.Label(encoding, textvariable=estimate, wraplength=710).grid(row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))

        def update_encoding_estimate(*_args) -> None:
            match = mode_var.get() == chapter_cli.BITRATE_MODES["match"]
            vbr = mode_var.get() == chapter_cli.BITRATE_MODES["vbr"]
            bitrate_box.configure(state="disabled" if match or vbr else "normal")
            if vbr:
                estimate.set("Quality-based VBR: output size depends on the audio. FDK VBR is experimental and AAC-LC only.")
                return
            if match:
                estimate.set("Match source is the default. Review actual source/target rates and estimated size before conversion.")
                return
            try:
                bitrate = chapter_cli.normalize_aac_bitrate(bitrate_var.get().strip() + "k")
                size_mb = float(chapter_cli.bitrate_kbps(bitrate)) * 4.5
                estimate.set(f"{mode_var.get()}: {chapter_cli.bitrate_kbps(bitrate)} kbps; 10 hours at this target ≈ {size_mb:,.0f} MB. Range: 8–512 kbps.")
            except chapter_cli.ChapterToolError:
                estimate.set("Enter a valid bitrate (8–512 kbps).")

        mode_var.trace_add("write", update_encoding_estimate)
        bitrate_var.trace_add("write", update_encoding_estimate)
        update_encoding_estimate()

        def restore_encoding_defaults() -> None:
            encoder_var.set(chapter_cli.DEFAULT_AAC_ENCODER)
            mode_var.set(chapter_cli.BITRATE_MODES[chapter_cli.DEFAULT_BITRATE_MODE])
            bitrate_var.set(chapter_cli.bitrate_kbps(chapter_cli.DEFAULT_AAC_BITRATE))
            advanced.restore()

        ttk.Button(encoding, text="Restore Defaults", command=restore_encoding_defaults).grid(row=4, column=2, sticky="e", padx=(8, 0))
        ttk.Button(encoding, text="How to enable additional encoders",
                   command=lambda: self.open_encoder_setup_guide(dialog)).grid(row=1, column=2, sticky="e", padx=(8, 0), pady=(4, 0))
        encoding.columnconfigure(1, weight=1)
        encoder_results = queue.Queue()
        probe_generation = 0
        scheduled_probe = None
        poll_job = None

        def start_encoder_probe() -> None:
            nonlocal probe_generation, scheduled_probe
            scheduled_probe = None
            probe_generation += 1
            generation = probe_generation
            executable = values["FFmpeg executable"].get().strip() or "ffmpeg"
            status.set("Checking configured FFmpeg for AAC encoders...")
            fdk_radio.configure(state="disabled")

            def worker() -> None:
                try:
                    available = chapter_cli.detect_aac_encoders(executable)
                    profiles = chapter_cli.available_fdk_profiles(executable) if "libfdk_aac" in available else set()
                    encoder_results.put((generation, available, profiles, None))
                except chapter_cli.ChapterToolError as exc:
                    encoder_results.put((generation, set(), set(), str(exc)))

            threading.Thread(target=worker, daemon=True).start()

        def poll_encoder_probe() -> None:
            nonlocal poll_job
            while True:
                try:
                    generation, available, profiles, error = encoder_results.get_nowait()
                except queue.Empty:
                    break
                if generation != probe_generation:
                    continue
                advanced.set_profiles(profiles)
                fdk_radio.configure(state="normal" if profiles else "disabled")
                if error:
                    status.set("AAC encoders could not be checked. Verify the FFmpeg executable path.")
                else:
                    native = "available" if "aac" in available else "unavailable"
                    if profiles:
                        fdk = "available (optional)"
                    elif "libfdk_aac" in available:
                        fdk = "unavailable - no supported profiles detected (optional)"
                    else:
                        fdk = "unavailable (optional; no action needed unless you want FDK AAC)"
                    status.set(f"Native AAC: {native}. FDK AAC: {fdk}.")
            poll_job = dialog.after(100, poll_encoder_probe)

        def schedule_encoder_probe(*_args) -> None:
            nonlocal scheduled_probe, probe_generation
            probe_generation += 1  # Ignore results for the preceding executable.
            fdk_radio.configure(state="disabled")
            status.set("Checking configured FFmpeg for AAC encoders...")
            if scheduled_probe is not None:
                dialog.after_cancel(scheduled_probe)
            scheduled_probe = dialog.after(350, start_encoder_probe)

        ttk.Button(encoding, text="Check encoders", command=schedule_encoder_probe).grid(row=2, column=2, sticky="e", padx=(8, 0))
        values["FFmpeg executable"].trace_add("write", schedule_encoder_probe)
        schedule_encoder_probe()
        poll_job = dialog.after(100, poll_encoder_probe)

        def cancel_encoder_probes(event) -> None:
            if event.widget == dialog:
                for job in (scheduled_probe, poll_job):
                    if job is not None:
                        dialog.after_cancel(job)

        dialog.bind("<Destroy>", cancel_encoder_probes, add="+")

        remember_location = tk.BooleanVar(value=self.preferences.get("remember_window_location", True))
        ttk.Checkbutton(frame, text="Remember window location between sessions", variable=remember_location).grid(row=6, column=0, columnspan=3, sticky="w", pady=(10, 0))

        show_ffmpeg_console = tk.BooleanVar(value=self.preferences.get("show_ffmpeg_console", True))
        ttk.Checkbutton(frame, text="Display FFmpeg console window during processing", variable=show_ffmpeg_console).grid(row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))

        editor_status = "Open with chooser already used" if self.preferences.get("markdown_open_with_completed") else "Open with chooser appears the first time notes are opened"
        ttk.Label(frame, text="Markdown file editor: " + editor_status, wraplength=500).grid(row=8, column=0, columnspan=2, sticky="w", pady=(12, 0))
        ttk.Button(frame, text="Forget default file editor", command=self.forget_markdown_editor).grid(row=8, column=2, sticky="e", pady=(12, 0))
        ttk.Label(frame, text="Windows' Always choice may set the system-wide .md default. Forget resets this app's chooser state; it does not change Windows' file association.", wraplength=720).grid(row=9, column=0, columnspan=3, sticky="w", pady=(5, 0))

        actions = ttk.Frame(frame)
        actions.grid(row=10, column=0, columnspan=3, sticky="e", pady=(18, 0))
        def remember_dialog_position(updated: dict) -> None:
            if updated.get("remember_window_location", True):
                dialog.update_idletasks()
                updated["preferences_window_location"] = {"x": dialog.winfo_x(), "y": dialog.winfo_y()}

        def cancel() -> None:
            # Cancel discards preference edits, but remembers window placement
            # using the previously saved checkbox setting.
            if self.preferences.get("remember_window_location", True):
                updated = dict(self.preferences)
                remember_dialog_position(updated)
                try:
                    save_preferences(updated)
                    self.preferences = updated
                except OSError:
                    pass
            dialog.destroy()

        ttk.Button(actions, text="Cancel", command=cancel).pack(side="right", padx=(8, 0))
        dialog.protocol("WM_DELETE_WINDOW", cancel)

        def save() -> None:
            updated = dict(self.preferences)
            try:
                encoder = encoder_var.get()
                mode = next(key for key, label in chapter_cli.BITRATE_MODES.items() if label == mode_var.get())
                try:
                    bitrate = chapter_cli.normalize_aac_bitrate(bitrate_var.get().strip() + "k")
                except chapter_cli.ChapterToolError:
                    if mode not in ("match", "vbr"):
                        raise
                    bitrate = chapter_cli.DEFAULT_AAC_BITRATE
                settings = advanced.settings()
                chapter_cli.validate_options(encoder, settings["profile"], mode, settings["quality"])
                if encoder not in chapter_cli.AAC_ENCODERS:
                    raise chapter_cli.ChapterToolError("Select an AAC encoder.")
                if encoder == "libfdk_aac":
                    chapter_cli.validate_aac_encoding(values["FFmpeg executable"].get().strip() or "ffmpeg", encoder, bitrate)
                    if settings["profile"] not in advanced.fdk_profiles:
                        raise chapter_cli.ChapterToolError("Selected FDK AAC profile is not available in the configured FFmpeg build.")
            except chapter_cli.ChapterToolError as exc:
                messagebox.showerror("Audio Encoding", str(exc), parent=dialog)
                return
            subtitle_dir = values["Subtitle Extractions"].get().strip()
            if subtitle_dir:
                subtitle_dir = str(Path(subtitle_dir).expanduser().resolve())
                try:
                    subtitles.validate_folder(Path(subtitle_dir))
                except (subtitles.SubtitleError, OSError) as exc:
                    messagebox.showerror("Subtitle Extractions", str(exc), parent=dialog)
                    return
            updated.update({
                "incoming_dir": values["Incoming books"].get().strip(),
                "output_dir": values["Output books"].get().strip(),
                "subtitle_extractions_dir": subtitle_dir,
                "ffmpeg": values["FFmpeg executable"].get().strip() or "ffmpeg",
                "ffprobe": values["FFprobe executable"].get().strip() or "ffprobe",
                "aac_encoder": encoder,
                "aac_bitrate": bitrate,
                "aac_bitrate_mode": mode,
                "aac_profile": advanced.profile_key(),
                "aac_native_quality": advanced.native.get(),
                "aac_fdk_quality": advanced.fdk.get(),
                "preserve_aac": advanced.preserve.get(),
                "remember_window_location": remember_location.get(),
                "show_ffmpeg_console": show_ffmpeg_console.get(),
            })
            remember_dialog_position(updated)
            try:
                save_preferences(updated)
            except OSError as exc:
                messagebox.showerror("Preferences", f"Could not save preferences:\n{exc}", parent=dialog)
                return
            self.preferences = updated
            dialog.destroy()

        ttk.Button(actions, text="Save", command=save).pack(side="right")
        dialog.update_idletasks()
        width, height = max(860, frame.winfo_reqwidth()), frame.winfo_reqheight() + 35
        location = (self.preferences.get("preferences_window_location")
                    if self.preferences.get("remember_window_location", True) else None)
        x, y = preferences_window_position(location, width, height, display_work_areas(dialog),
                                          (self.winfo_rootx() + self.winfo_width() // 2,
                                           self.winfo_rooty() + self.winfo_height() // 2))
        # Explicit positive geometry anchors allow signed absolute coordinates
        # on monitors to the left of or above the primary display.
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        dialog.deiconify()
        dialog.grab_set()
        return dialog

    def _encoding_settings(self) -> tuple[str, str, str]:
        return (self.preferences.get("aac_encoder", chapter_cli.DEFAULT_AAC_ENCODER),
                self.preferences.get("aac_bitrate", chapter_cli.DEFAULT_AAC_BITRATE),
                self.preferences.get("aac_bitrate_mode", chapter_cli.DEFAULT_BITRATE_MODE))

    def _encoding_summary(self) -> str:
        encoder, bitrate, mode = self._encoding_settings()
        try:
            label = chapter_cli.BITRATE_MODES[mode]
            if mode == "vbr":
                label += f" (quality {self.preferences.get('aac_native_quality', 1) if encoder == 'aac' else self.preferences.get('aac_fdk_quality', 3)})"
            elif mode != "match":
                label += f" ({chapter_cli.bitrate_kbps(bitrate)} kbps)"
            return f"{chapter_cli.AAC_ENCODERS[encoder]} — {label}; adjustable at conversion review"
        except (chapter_cli.ChapterToolError, KeyError):
            return "Review audio encoding settings before conversion."

    def _review_encoding(self, paths: list[str | Path], parent, *, combine: bool = False) -> tuple[str, list[str]] | None:
        """An actual, editable conversion review shared by all audiobook workflows."""
        encoder, bitrate, mode = self._encoding_settings()
        try:
            ffprobe = chapter_cli.resolve_tool(self.preferences.get("ffprobe", "ffprobe"), "FFprobe")
            sources = []
            for path in map(Path, paths):
                duration, info = chapter_cli.probe_audio(ffprobe, path)
                sources.append((path, duration, info))
        except (OSError, chapter_cli.ChapterToolError) as exc:
            messagebox.showerror("Audio review", str(exc), parent=parent)
            return None
        groups = [sources] if combine else [[source] for source in sources]
        all_copy = not combine and all(path.suffix.lower() == ".m4b" for path, _, _ in sources)
        dialog = tk.Toplevel(parent)
        dialog.title("Review audio encoding")
        dialog.transient(parent)
        previous_grab = parent.grab_current()
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Review audio bitrate and estimated output size", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        fields = ttk.Frame(frame)
        fields.pack(fill="x", pady=(10, 8))
        mode_var = tk.StringVar(value=chapter_cli.BITRATE_MODES.get(mode, chapter_cli.BITRATE_MODES["match"]))
        try:
            saved_kbps = chapter_cli.bitrate_kbps(bitrate)
        except chapter_cli.ChapterToolError:
            saved_kbps = "96"
        bitrate_var = tk.StringVar(value=saved_kbps)
        ttk.Label(fields, text="Bitrate mode:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        mode_box = ttk.Combobox(fields, textvariable=mode_var, values=list(chapter_cli.BITRATE_MODES.values()), state="disabled" if all_copy else "readonly", width=26)
        mode_box.grid(row=0, column=1, sticky="w")
        ttk.Label(fields, text="Fixed / maximum (kbps):").grid(row=0, column=2, sticky="w", padx=(18, 8))
        bitrate_box = ttk.Combobox(fields, textvariable=bitrate_var, values=chapter_cli.AAC_BITRATE_PRESETS, width=10)
        bitrate_box.grid(row=0, column=3, sticky="w")
        encoder_var = tk.StringVar(value=encoder)
        available = list(chapter_cli.AAC_ENCODERS)
        if not all_copy:
            try:
                available = sorted(chapter_cli.detect_aac_encoders(self.preferences.get("ffmpeg", "ffmpeg")))
            except chapter_cli.ChapterToolError:
                available = []
        ttk.Label(fields, text="Encoder:").grid(row=1, column=0, sticky="w")
        encoder_box = ttk.Combobox(fields, textvariable=encoder_var, values=available, state="disabled" if all_copy else "readonly", width=18)
        encoder_box.grid(row=1, column=1, sticky="w")
        advanced = AdvancedEncodingControls(fields, self.preferences, encoder_var, mode_var, 2, disabled=all_copy)
        if "libfdk_aac" in available and not all_copy:
            try:
                advanced.set_profiles(chapter_cli.available_fdk_profiles(self.preferences.get("ffmpeg", "ffmpeg")))
            except chapter_cli.ChapterToolError:
                pass
        table_frame = ttk.Frame(frame)
        table_frame.pack(fill="both", expand=True)
        table = ttk.Treeview(table_frame, columns=("book", "source", "target", "size"), show="headings", height=min(10, max(2, len(groups))))
        for col, label, width in (("book", "Source / combined book", 250), ("source", "Source audio bitrate", 155), ("target", "Audio handling / target", 180), ("size", "Estimated output", 130)):
            table.heading(col, text=label)
            table.column(col, width=width, minwidth=70)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        status = tk.StringVar()
        ttk.Label(frame, textvariable=status, wraplength=740, justify="left").pack(anchor="w", pady=(8, 4))
        ttk.Label(frame, text="Estimates are audio payload size (decimal MB), before container/cover overhead; actual AAC rates vary. Maximum limits the requested AAC target, not the final file size. Stream copies use original file size as the estimate; VBR size is content-dependent.", wraplength=740).pack(anchor="w")
        footer = ttk.Frame(frame)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(footer, text="Cancel", command=dialog.destroy).pack(side="left")
        result = None
        plans = []
        selected_mode = "match"
        selected_rate = chapter_cli.DEFAULT_AAC_BITRATE

        def proceed():
            nonlocal result
            try:
                if any(not plan.copy for plan in plans):
                    import argparse
                    args = argparse.Namespace(bitrate_mode=selected_mode, bitrate=selected_rate, **advanced.settings())
                    if args.encoder == "libfdk_aac" and args.profile not in advanced.fdk_profiles:
                        raise chapter_cli.ChapterToolError("Selected FDK AAC profile is unavailable in the configured FFmpeg build.")
                    first_encode = next(plan for plan in plans if not plan.copy)
                    chapter_cli.encoding_args(args, self.preferences.get("ffmpeg", "ffmpeg"), first_encode, preflight=False)
            except chapter_cli.ChapterToolError as exc:
                messagebox.showerror("Audio Encoding", str(exc), parent=dialog)
                return
            settings = advanced.settings()
            encoder = settings["encoder"]
            copied = all(plan.copy for plan in plans)
            summary = "Stream copy; no re-encoding" if copied else f"{chapter_cli.AAC_ENCODERS[encoder]} / {chapter_cli.AAC_PROFILES[settings['profile']]} - {chapter_cli.BITRATE_MODES[selected_mode]}"
            if not copied and selected_mode == "vbr":
                summary += f" (quality {settings['quality']})"
            elif not copied and selected_mode != "match":
                summary += f" ({chapter_cli.bitrate_kbps(selected_rate)} kbps)"
            summary += "; estimated output " + total_size()
            if not copied and any(plan.copy for plan in plans):
                summary += "; compatible inputs stream-copied"
            if len(plans) == 1:
                summary += f"; {plans[0].source_label} to {plans[0].target_label}"
            flags = [] if all_copy else ["--encoder", encoder, "--bitrate-mode", selected_mode, "--bitrate", selected_rate, "--profile", settings["profile"]]
            if not all_copy and selected_mode == "vbr":
                flags += ["--quality", settings["quality"]]
            if not all_copy and settings["preserve_aac"]:
                flags += ["--preserve-aac"]
            result = summary, flags
            dialog.destroy()

        button = ttk.Button(footer, text="Continue", command=proceed)
        button.pack(side="right")

        def total_size():
            return "Content-dependent" if any(plan.estimated_bytes is None for plan in plans) else chapter_cli.size_label(sum(plan.estimated_bytes for plan in plans))

        timing_started = False
        timing_done = threading.Event()
        timing_cancel = threading.Event()
        timing_poll = None

        def poll_timing():
            nonlocal timing_poll
            timing_poll = None
            if timing_done.is_set():
                refresh()
            else:
                timing_poll = dialog.after(100, poll_timing)

        def stop_timing(event):
            if event.widget == dialog:
                timing_cancel.set()
                if timing_poll is not None:
                    dialog.after_cancel(timing_poll)

        dialog.bind("<Destroy>", stop_timing, add="+")

        def check_timing():
            try:
                chapter_cli.prepare_combined_aac_timing(ffprobe, sources, cancel=timing_cancel)
            finally:
                timing_done.set()

        def refresh(*_args):
            nonlocal plans, selected_mode, selected_rate, timing_started, timing_poll
            selected_mode = next(key for key, label in chapter_cli.BITRATE_MODES.items() if label == mode_var.get())
            bitrate_box.configure(state="disabled" if all_copy or selected_mode in ("match", "vbr") else "normal")
            table.delete(*table.get_children())
            plans = []
            errors, notes = [], []
            if (combine and advanced.preserve.get()
                    and chapter_cli.aac_copy_eligibility(sources, combine=True, require_packet_timing=False)[0]):
                if not timing_started:
                    timing_started = True
                    threading.Thread(target=check_timing, daemon=True).start()
                    timing_poll = dialog.after(100, poll_timing)
                if not timing_done.is_set():
                    status.set("Checking AAC packet timing for optional preservation...")
                    table.insert("", "end", values=(f"Combined ({len(sources)} tracks)", "-", "Checking timing", "-"))
                    button.configure(state="disabled")
                    return
            copy_only = all_copy or (advanced.preserve.get() and all(
                (not combine and group[0][0].suffix.lower() == ".m4b") or chapter_cli.aac_copy_eligibility(group, combine)[0]
                for group in groups))
            for group in groups:
                name = f"Combined ({len(group)} tracks)" if combine else group[0][0].name
                try:
                    selected_rate = chapter_cli.DEFAULT_AAC_BITRATE if selected_mode in ("match", "vbr") or copy_only else chapter_cli.normalize_aac_bitrate(bitrate_var.get().strip() + "k")
                    plan = chapter_cli.plan_encoding(group, selected_mode, selected_rate, combine=combine, **advanced.settings())
                    plans.append(plan)
                    table.insert("", "end", values=(name, plan.source_label, plan.target_label, plan.size_description))
                    if plan.note:
                        notes.append(f"{name}: {plan.note}")
                except chapter_cli.ChapterToolError as exc:
                    errors.append(str(exc))
                    table.insert("", "end", values=(name, " / ".join(chapter_cli.rate_label(rate) for rate in chapter_cli.source_audio_rates(group[0][2])), "Unavailable", "—"))
            button.configure(state="disabled" if errors else "normal")
            status.set("; ".join(dict.fromkeys(errors)) if errors else f"Estimated total: {total_size()}" + (" • " + "; ".join(dict.fromkeys(notes)) if notes else ""))

        mode_var.trace_add("write", refresh)
        bitrate_var.trace_add("write", refresh)
        for var in (encoder_var, advanced.profile, advanced.native, advanced.fdk, advanced.preserve):
            var.trace_add("write", refresh)
        refresh()
        dialog.update_idletasks()
        dialog.minsize(780, dialog.winfo_reqheight())
        dialog.geometry(f"{max(800, dialog.winfo_reqwidth())}x{dialog.winfo_reqheight()}")
        dialog.wait_window()
        if previous_grab and previous_grab.winfo_exists():
            previous_grab.grab_set()
        return result

    def _restore_window_location(self) -> None:
        self.update_idletasks()
        left, top = self.winfo_vrootx(), self.winfo_vrooty()
        right, bottom = left + self.winfo_vrootwidth(), top + self.winfo_vrootheight()
        # Startup occurs before the window is mapped. Use the measured home
        # dimensions, not the provisional dimensions returned by winfo_width.
        width, height = self._home_size or (self.winfo_width(), self.winfo_height())
        if not self.preferences.get("remember_window_location", True):
            self._center_window(left, top, right, bottom, width, height)
            return
        location = self.preferences.get("window_location")
        if not isinstance(location, dict):
            self._center_window(left, top, right, bottom, width, height)
            return
        try:
            x, y = int(location["x"]), int(location["y"])
            if x < left or y < top or x + width > right or y + height > bottom:
                self._center_window(left, top, right, bottom, width, height)
                return
            self.geometry(f"{width}x{height}{x:+d}{y:+d}")
        except (KeyError, TypeError, ValueError, tk.TclError):
            self._center_window(left, top, right, bottom, width, height)

    def _center_window(self, left: int, top: int, right: int, bottom: int, width: int, height: int) -> None:
        x = max(left, left + (right - left - width) // 2)
        y = max(top, top + (bottom - top - height) // 2)
        self.geometry(f"{width}x{height}{x:+d}{y:+d}")

    def _on_close(self) -> None:
        if self.preferences.get("remember_window_location", True):
            try:
                self.update_idletasks()
                self.preferences["window_location"] = {"x": self.winfo_x(), "y": self.winfo_y()}
                save_preferences(self.preferences)
            except (OSError, tk.TclError):
                pass
        self.destroy()

    @staticmethod
    def _choose_folder(variable: tk.StringVar) -> None:
        selected = filedialog.askdirectory(initialdir=existing_folder(variable.get()))
        if selected:
            variable.set(os.path.normpath(selected))

    @staticmethod
    def _choose_executable(variable: tk.StringVar) -> None:
        selected = filedialog.askopenfilename(initialdir=existing_folder(Path(variable.get()).parent if variable.get() else None), filetypes=[("Executable", "*.exe"), ("All files", "*.*")])
        if selected:
            variable.set(selected)

    def start_subtitle_workflow(self) -> None:
        self.subtitle_source = None
        self.subtitle_tracks = []
        self.subtitle_selected = set()
        self.subtitle_title = ""
        self._subtitle_source_page()

    def _subtitle_destination(self) -> Path | None:
        configured = self.preferences.get("subtitle_extractions_dir")
        try:
            if not configured:
                raise subtitles.SubtitleError("Set the Subtitle Extractions folder in Preferences first.")
            folder = Path(configured).expanduser().resolve()
            subtitles.validate_folder(folder)
            return folder
        except (subtitles.SubtitleError, OSError) as exc:
            if not messagebox.askyesno("Subtitle Extractions", f"{exc}\n\nOpen Preferences now?", parent=self):
                return None
            previous = self.preferences.get("subtitle_extractions_dir")
            self.wait_window(self.show_preferences())
            configured = self.preferences.get("subtitle_extractions_dir")
            if not configured:
                return None
            try:
                folder = Path(configured).expanduser().resolve()
                subtitles.validate_folder(folder)
                return folder
            except (subtitles.SubtitleError, OSError) as err:
                if configured != previous:
                    messagebox.showerror("Subtitle Extractions", str(err), parent=self)
                return None

    def _subtitle_source_page(self) -> None:
        page = self._replace_page("1 of 3 | Select a video file", "Choose one video containing embedded subtitle tracks.")
        source_var = tk.StringVar(value=str(self.subtitle_source or ""))
        row = ttk.Frame(page)
        row.pack(fill="x", pady=12)
        ttk.Entry(row, textvariable=source_var).pack(side="left", fill="x", expand=True)

        def browse() -> None:
            selected = filedialog.askopenfilename(parent=self, title="Select a video file", initialdir=existing_folder(self.preferences.get("last_video_dir")), filetypes=[("Video files", " ".join("*" + ext for ext in subtitles.VIDEO_SUFFIXES)), ("All files", "*.*")])
            if selected:
                source_var.set(os.path.normpath(selected))

        ttk.Button(row, text="Browse…", command=browse).pack(side="right", padx=(8, 0))

        def next_step() -> None:
            if not source_var.get().strip():
                messagebox.showwarning("Video file", "Choose a source video first.", parent=self)
                return
            source = Path(source_var.get().strip()).expanduser().resolve()
            folder = self._subtitle_destination()
            if folder is None:
                return
            try:
                ffprobe = chapter_cli.resolve_tool(self.preferences.get("ffprobe", "ffprobe"), "FFprobe")
                tracks = subtitles.probe_tracks(ffprobe, source)
            except (OSError, subtitles.SubtitleError, chapter_cli.ChapterToolError) as exc:
                messagebox.showerror("Video file", str(exc), parent=self)
                return
            if not tracks:
                messagebox.showinfo("No subtitles", "No embedded subtitle tracks were found. Choose another video.", parent=self)
                return
            if source != self.subtitle_source or tracks != self.subtitle_tracks:
                self.subtitle_title = source.stem
                self.subtitle_selected = set()
            self.subtitle_source, self.subtitle_tracks = source, tracks
            self.preferences["last_video_dir"] = str(source.parent)
            try:
                save_preferences(self.preferences)
            except OSError as exc:
                messagebox.showwarning("Preferences", f"Could not remember the video folder: {exc}", parent=self)
            self._subtitle_tracks_page()

        self._wizard_buttons(page, back=self.show_home, next_command=next_step, next_text="Next")

    def _subtitle_tracks_page(self) -> None:
        page = self._replace_page("2 of 3 | Select subtitle tracks", f"Source: {self.subtitle_source}")
        name = tk.StringVar(value=self.subtitle_title)
        ttk.Label(page, text="Movie or show name").pack(anchor="w")
        ttk.Entry(page, textvariable=name).pack(fill="x", pady=(2, 8))
        controls = ttk.Frame(page)
        controls.pack(fill="x")
        count = tk.StringVar()
        ttk.Label(controls, textvariable=count).pack(side="left")
        choices = {t.index: tk.BooleanVar(value=t.supported and t.index in self.subtitle_selected) for t in self.subtitle_tracks}
        table = ttk.Frame(page)
        table.pack(fill="both", expand=True, pady=6)
        canvas = tk.Canvas(table, height=180, highlightthickness=0)
        yscroll = ttk.Scrollbar(table, orient="vertical", command=canvas.yview)
        xscroll = ttk.Scrollbar(table, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        rows = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=rows, anchor="nw")
        rows.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
        for col, heading in enumerate(("Select", "Stream", "Track name", "Language", "Codec", "Flags", "Compatibility")):
            ttk.Label(rows, text=heading, font=("Segoe UI", 10, "bold")).grid(row=0, column=col, sticky="w", padx=5, pady=4)
        preview = tk.Text(page, height=4, wrap="none", state="disabled")

        def refresh(*_args) -> None:
            self.subtitle_title = name.get()
            self.subtitle_selected = {t.index for t in self.subtitle_tracks if t.supported and choices[t.index].get()}
            selected = [t for t in self.subtitle_tracks if t.index in self.subtitle_selected]
            count.set(f"{len(selected)} of {len(self.subtitle_tracks)} tracks selected")
            plan = subtitles.plan_extractions(self.subtitle_source, Path(self.preferences["subtitle_extractions_dir"]), selected, self.subtitle_title)
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            preview.insert("end", "\n".join(item.path.name for item in plan) or "No tracks selected.")
            preview.configure(state="disabled")

        for row, track in enumerate(self.subtitle_tracks, 1):
            check = ttk.Checkbutton(rows, variable=choices[track.index], command=refresh)
            check.grid(row=row, column=0, padx=5, pady=3)
            if not track.supported:
                check.state(["disabled"])
            for col, value in enumerate((str(track.index), track.name, track.language, track.codec, ", ".join(track.flags) or "—", track.compatibility), 1):
                ttk.Label(rows, text=value, wraplength=230 if col == 2 else 0).grid(row=row, column=col, sticky="w", padx=5, pady=3)

        def select_all(value: bool) -> None:
            for track in self.subtitle_tracks:
                choices[track.index].set(value and track.supported)
            refresh()

        ttk.Button(controls, text="Deselect all", command=lambda: select_all(False)).pack(side="right")
        ttk.Button(controls, text="Select all", command=lambda: select_all(True)).pack(side="right", padx=8)
        ttk.Label(page, text="Output filename preview").pack(anchor="w")
        preview.pack(fill="x", pady=(2, 0))
        name.trace_add("write", refresh)
        refresh()

        def review() -> None:
            if not self.subtitle_title.strip() or not self.subtitle_selected:
                messagebox.showwarning("Select subtitles", "Enter a movie/show name and select at least one compatible track.", parent=self)
                return
            self._subtitle_review_page()

        self._wizard_buttons(page, back=self._subtitle_source_page, next_command=review, next_text="Next")

    def _subtitle_review_page(self) -> None:
        folder = self._subtitle_destination()
        if folder is None:
            return
        selected = [t for t in self.subtitle_tracks if t.index in self.subtitle_selected]
        plan = subtitles.plan_extractions(self.subtitle_source, folder, selected, self.subtitle_title)
        page = self._replace_page("3 of 3 | Review and extract", f"Source: {self.subtitle_source}\nDestination: {folder}")
        ttk.Label(page, text=f"{len(plan)} selected tracks. Source video will remain unchanged.").pack(anchor="w", pady=6)
        listing = tk.Text(page, height=12, wrap="word")
        listing.pack(fill="both", expand=True)
        for item in plan:
            conflict = subtitles.existing_output(item.path)
            listing.insert("end", f"{item.path.name}\n  Stream {item.track.index} | {item.track.compatibility}" + (" | EXISTS — will be skipped" if conflict else "") + "\n\n")
        listing.configure(state="disabled")
        ttk.Label(page, text="Existing files will not be overwritten. Unsupported styling may be lost in SRT.", wraplength=850).pack(anchor="w", pady=8)

        def extract() -> None:
            configured = self.preferences.get("subtitle_extractions_dir")
            if not configured or Path(configured).expanduser().resolve() != folder:
                self._subtitle_review_page()
                return
            try:
                subtitles.validate_folder(folder)
                ffmpeg = chapter_cli.resolve_tool(self.preferences.get("ffmpeg", "ffmpeg"), "FFmpeg")
            except (OSError, subtitles.SubtitleError, chapter_cli.ChapterToolError) as exc:
                messagebox.showerror("Extract subtitles", str(exc), parent=self)
                return
            self._subtitle_processing(ffmpeg, folder, plan)

        self._wizard_buttons(page, back=self._subtitle_tracks_page, next_command=extract, next_text="Extract Subtitles")

    def _subtitle_processing(self, ffmpeg: str, folder: Path, plan: list[subtitles.Extraction]) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Extracting subtitles")
        dialog.transient(self)
        dialog.grab_set()
        dialog.geometry("650x160")
        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        status = tk.StringVar(value="Starting extraction…")
        ttk.Label(frame, textvariable=status, wraplength=600).pack(anchor="w")
        progress = ttk.Progressbar(frame, maximum=len(plan))
        progress.pack(fill="x", pady=12)
        stop = threading.Event()
        events = queue.Queue()
        source = self.subtitle_source
        show_console = self.preferences.get("show_ffmpeg_console", True)

        def cancel() -> None:
            stop.set()
            status.set("Cancelling…")
            cancel_button.state(["disabled"])

        cancel_button = ttk.Button(frame, text="Cancel", command=cancel)
        cancel_button.pack(anchor="e")
        dialog.protocol("WM_DELETE_WINDOW", cancel)

        def work() -> None:
            for item in plan:
                try:
                    result = subtitles.extract_one(ffmpeg, source, item, cancel=stop, show_console=show_console)
                except Exception as exc:
                    result = subtitles.Result(item, "Failed", str(exc))
                events.put(result)

        results = []

        def poll() -> None:
            while not events.empty():
                results.append(events.get_nowait())
            progress.configure(value=len(results))
            if len(results) == len(plan):
                dialog.destroy()
                self._subtitle_results(folder, results)
                return
            if not stop.is_set():
                status.set(f"Extracting track {len(results) + 1} of {len(plan)}: {plan[len(results)].path.name}")
            dialog.after(100, poll)

        threading.Thread(target=work, daemon=True).start()
        dialog.after(100, poll)

    def _subtitle_results(self, folder: Path, results: list[subtitles.Result]) -> None:
        page = self._replace_page("Subtitle extraction results", f"Destination: {folder}")
        counts = {status: sum(r.status == status for r in results) for status in ("Successful", "Failed", "Skipped", "Cancelled")}
        ttk.Label(page, text=f"Selected: {len(results)}  |  " + "  |  ".join(f"{key}: {value}" for key, value in counts.items())).pack(anchor="w", pady=8)
        listing = tk.Text(page, wrap="word")
        listing.pack(fill="both", expand=True)
        for result in results:
            listing.insert("end", f"{result.status}: {result.extraction.path.name}\n{result.detail}\n\n")
        listing.configure(state="disabled")
        buttons = ttk.Frame(page)
        buttons.pack(fill="x", pady=12)

        def open_folder() -> None:
            try:
                if os.name == "nt":
                    os.startfile(str(folder))
                else:
                    webbrowser.open(folder.as_uri())
            except OSError as exc:
                messagebox.showerror("Destination folder", str(exc), parent=self)

        ttk.Button(buttons, text="Return to Home", command=self.show_home).pack(side="left")
        ttk.Button(buttons, text="Open Destination Folder", command=open_folder).pack(side="right")
        ttk.Button(buttons, text="Extract Another Video", command=self.start_subtitle_workflow).pack(side="right", padx=8)

    def start_chapter_workflow(self) -> None:
        self.chapter_scope = tk.StringVar(value="single")
        page = self._replace_page(
            "Add chapter markers",
            "Choose one audiobook or process every supported audio file in a folder, including its subfolders.",
        )
        ttk.Radiobutton(page, text="One audio file", variable=self.chapter_scope, value="single").pack(anchor="w", pady=8)
        ttk.Radiobutton(page, text="Entire folder and subfolders", variable=self.chapter_scope, value="folder").pack(anchor="w", pady=8)
        self._wizard_buttons(page, back=self.show_home, next_command=self._choose_chapter_scope, next_text="Next")

    def _choose_chapter_scope(self) -> None:
        if self.chapter_scope.get() == "folder":
            self._start_batch_chapter_workflow()
            return
        self._start_single_chapter_workflow()

    def _start_single_chapter_workflow(self) -> None:
        self.book = {"audio": None, "duration": 0.0, "probe": {}, "output": ""}
        self.chapters = []
        self.notes_path = None
        self.wizard_step = 1
        self.show_chapter_step()

    def _start_batch_chapter_workflow(self) -> None:
        folder = filedialog.askdirectory(
            title="Select audiobook folder (subfolders are included)",
            initialdir=existing_folder(self.preferences.get("incoming_dir")),
        )
        if not folder:
            return
        root = Path(folder).resolve()
        output_root = Path(self.preferences.get("output_dir") or root / "Output").expanduser().resolve()
        try:
            files = chapter_cli.scan_chapter_inputs(root, output_root)
        except Exception as exc:
            messagebox.showerror("Audiobook folder", str(exc), parent=self)
            return
        if not files:
            messagebox.showwarning("Audiobook folder", "No supported audio files were found in this folder or its subfolders.", parent=self)
            return

        self.batch_root = root
        self.batch_output_root = output_root
        self.batch_method_used = None
        self.batch_fallback_offered = False
        try:
            ffprobe = chapter_cli.resolve_tool(self.preferences.get("ffprobe", "ffprobe"), "FFprobe")
        except Exception as exc:
            messagebox.showerror("Audiobook folder", str(exc), parent=self)
            return
        inspect_dialog = tk.Toplevel(self)
        inspect_dialog.title("Checking incoming audiobooks")
        inspect_dialog.transient(self)
        inspect_dialog.resizable(False, False)
        inspect_status = tk.StringVar(value="Checking files for existing chapter markers...")
        ttk.Label(inspect_dialog, textvariable=inspect_status, padding=18, wraplength=520).pack()
        inspect_dialog.geometry("560x110")
        inspect_dialog.grab_set()
        inspect_dialog.update_idletasks()
        self.batch_items = []
        for position, audio in enumerate(files, start=1):
            inspect_status.set(f"Checking for embedded chapters: {audio.name}\nFile {position} of {len(files)}")
            inspect_dialog.update_idletasks()
            rel = audio.relative_to(root)
            output = output_root / rel.parent / (audio.stem + ".chaptered.m4b")
            item = {
                "audio": audio,
                "output": output,
                "map_path": audio.with_name(audio.stem + ".chapters.csv"),
                "notes": audio.with_name(audio.stem + ".research-notes.md"),
                "include": False,
                "chapter_count": None,
                "duration": None,
                "status": "Could not inspect file",
            }
            try:
                duration, info = chapter_cli.probe_audio(ffprobe, audio)
                item["duration"] = duration
                item["probe"] = info
                item["tags"] = {str(key).lower(): str(value) for key, value in info.get("format", {}).get("tags", {}).items()}
                item["chapter_count"] = len(info.get("chapters", []))
                item["include"] = item["chapter_count"] == 0
                item["status"] = "No embedded chapters found" if item["include"] else "Existing chapters: review before creating a new copy"
            except Exception as exc:
                item["inspection_error"] = str(exc)
                item["status"] = f"Could not inspect: {exc}"
            self.batch_items.append(item)
        inspect_dialog.grab_release()
        inspect_dialog.destroy()

        dialog = tk.Toplevel(self)
        self.batch_dialog = dialog
        dialog.title("Add chapter markers to a folder")
        dialog.transient(self)
        dialog.geometry("950x690")
        dialog.minsize(840, 580)
        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)
        chaptered_count = sum(1 for item in self.batch_items if item["chapter_count"])
        ttk.Label(frame, text=f"Found {len(files)} supported audio file(s), including subfolders. {chaptered_count} already contain chapters.", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(frame, text=f"Source: {root}\nOutput: {output_root} (the source folder structure will be mirrored)\nFiles with existing chapters are set to Skip by default so you can review them first. Double-click the Process cell to include or skip a book.", wraplength=890).pack(anchor="w", pady=(5, 10))

        method_box = ttk.LabelFrame(frame, text="Chapter method", padding=10)
        method_box.pack(fill="x", pady=(0, 10))
        self.batch_method = tk.StringVar(value="internet")
        ttk.Radiobutton(method_box, text="Search online; review each edition", variable=self.batch_method, value="internet").grid(row=0, column=0, sticky="w", padx=(0, 18))
        ttk.Radiobutton(method_box, text="Generate periodic markers", variable=self.batch_method, value="interval").grid(row=0, column=1, sticky="w", padx=(0, 18))
        ttk.Radiobutton(method_box, text="Use a manual CSV for each book", variable=self.batch_method, value="manual").grid(row=0, column=2, sticky="w")
        ttk.Label(method_box, text="Shared interval (minutes):").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.batch_interval_var = tk.StringVar(value="15")
        ttk.Entry(method_box, textvariable=self.batch_interval_var, width=8).grid(row=1, column=1, sticky="w", pady=(8, 0))
        ttk.Button(method_box, text="Prepare selected method", command=self._prepare_batch_method).grid(row=1, column=2, sticky="e", pady=(8, 0))
        method_box.columnconfigure(2, weight=1)

        listing = ttk.Frame(frame)
        listing.pack(fill="both", expand=True)
        self.batch_tree = ttk.Treeview(listing, columns=("process", "audio", "chapters", "status", "output"), show="headings", selectmode="browse")
        self.batch_tree.heading("process", text="Process")
        self.batch_tree.heading("audio", text="Audiobook")
        self.batch_tree.heading("chapters", text="Input chapters")
        self.batch_tree.heading("status", text="Chapter map status")
        self.batch_tree.heading("output", text="Output M4B")
        self.batch_tree.column("process", width=75, anchor="center", stretch=False)
        self.batch_tree.column("audio", width=260)
        self.batch_tree.column("chapters", width=100, anchor="center", stretch=False)
        self.batch_tree.column("status", width=260)
        self.batch_tree.column("output", width=300)
        self.batch_tree.bind("<Double-1>", self._toggle_batch_include)
        scroll = ttk.Scrollbar(listing, orient="vertical", command=self.batch_tree.yview)
        self.batch_tree.configure(yscrollcommand=scroll.set)
        self.batch_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        for index, item in enumerate(self.batch_items):
            item["tree_id"] = str(index)
            self.batch_tree.insert("", "end", iid=str(index), values=("Include" if item["include"] else "Skip", str(item["audio"].relative_to(root)), item["chapter_count"] if item["chapter_count"] is not None else "Unknown", item["status"], str(item["output"])))

        footer = ttk.Frame(frame)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(footer, text="Open selected source", command=self._open_selected_batch_source).pack(side="left")
        ttk.Button(footer, text="Create/open notes for selected book", command=self._edit_selected_batch_notes).pack(side="left")
        ttk.Button(footer, text="Open map for selected book", command=self._open_selected_batch_map).pack(side="left")
        ttk.Button(footer, text="Create M4B files", command=self._process_batch).pack(side="right")
        ttk.Button(footer, text="Close", command=dialog.destroy).pack(side="right", padx=(0, 8))

    def _refresh_batch_item(self, index: int) -> None:
        if not hasattr(self, "batch_tree") or not self.batch_tree.winfo_exists():
            return
        item = self.batch_items[index]
        self.batch_tree.item(item["tree_id"], values=("Include" if item["include"] else "Skip", str(item["audio"].relative_to(self.batch_root)), item["chapter_count"] if item["chapter_count"] is not None else "Unknown", item["status"], str(item["output"])))

    def _toggle_batch_include(self, event) -> str | None:
        if self.batch_tree.identify_region(event.x, event.y) != "cell" or self.batch_tree.identify_column(event.x) != "#1":
            return None
        row = self.batch_tree.identify_row(event.y)
        if not row:
            return None
        index = int(row)
        self.batch_items[index]["include"] = not self.batch_items[index]["include"]
        self._refresh_batch_item(index)
        return "break"

    def _open_selected_batch_source(self) -> None:
        selection = self.batch_tree.selection()
        if not selection:
            messagebox.showinfo("Review incoming audiobook", "Select an audiobook row first.", parent=self.batch_dialog)
            return
        path = self.batch_items[int(selection[0])]["audio"]
        try:
            if sys.platform == "win32":
                os.startfile(str(path))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except OSError as exc:
            messagebox.showerror("Review incoming audiobook", str(exc), parent=self.batch_dialog)

    def _prepare_batch_method(self) -> None:
        method = self.batch_method.get()
        self.batch_method_used = method
        if method == "internet":
            self.batch_lookup_index = 0
            self._batch_lookup_next()
            return
        if method == "interval":
            try:
                interval = float(self.batch_interval_var.get())
                if interval <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Navigation interval", "Enter a number greater than zero.", parent=self.batch_dialog)
                return
            for index, item in enumerate(self.batch_items):
                if not item["include"]:
                    continue
                try:
                    duration = item.get("duration")
                    if duration is None:
                        raise chapter_cli.ChapterToolError("FFprobe could not inspect this file.")
                    chapters = chapter_cli.generate_interval_chapters(duration, interval)
                    map_path = chapter_cli.next_available_map(item["audio"], "interval-chapters")
                    chapter_cli.write_chapter_map(map_path, chapters)
                    item.update(map_path=map_path, chapters=chapters, status=f"Ready: {len(chapters)} periodic markers")
                except Exception as exc:
                    item["status"] = f"Could not prepare: {exc}"
                self._refresh_batch_item(index)
            return
        for index, item in enumerate(self.batch_items):
            if not item["include"]:
                continue
            map_path = item["map_path"]
            if not map_path.exists():
                try:
                    map_path.write_text("start,title\n", encoding="utf-8", newline="")
                    item["status"] = "CSV created; edit before processing"
                except OSError as exc:
                    item["status"] = f"Could not create CSV: {exc}"
            else:
                item["status"] = "Existing CSV; review before processing"
            self._refresh_batch_item(index)
        messagebox.showinfo(
            "Manual chapter maps",
            "A separate <audiobook>.chapters.csv is available beside each book. Select a row and use Open map for selected book to edit that map. After editing the maps, click Create M4B files.",
            parent=self.batch_dialog,
        )

    def _open_selected_batch_map(self) -> None:
        selection = self.batch_tree.selection()
        if not selection:
            messagebox.showinfo("Chapter map", "Select an audiobook row first.", parent=self.batch_dialog)
            return
        item = self.batch_items[int(selection[0])]
        path = item.get("map_path")
        if not path or not Path(path).exists():
            messagebox.showinfo("Chapter map", "Prepare the selected method first to create its CSV map.", parent=self.batch_dialog)
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(path))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except OSError as exc:
            messagebox.showerror("Chapter map", str(exc), parent=self.batch_dialog)

    def _edit_selected_batch_notes(self) -> None:
        selection = self.batch_tree.selection()
        if not selection:
            messagebox.showinfo("Edition research notes", "Select an audiobook row first.", parent=self.batch_dialog)
            return
        item = self.batch_items[int(selection[0])]
        path = item["notes"]
        if not path.exists():
            if not TEMPLATE.is_file():
                messagebox.showerror("Edition research notes", f"The research-notes template could not be found:\n{TEMPLATE}", parent=self.batch_dialog)
                return
            try:
                text = TEMPLATE.read_text(encoding="utf-8")
                duration, info = chapter_cli.probe_audio(
                    chapter_cli.resolve_tool(self.preferences.get("ffprobe", "ffprobe"), "FFprobe"), item["audio"]
                )
                tags = {str(key).lower(): str(value) for key, value in info.get("format", {}).get("tags", {}).items()}
                replacements = {
                    "- File name:\n": f"- File name: {item['audio'].name}\n",
                    "- File format:\n": f"- File format: {item['audio'].suffix.lstrip('.').upper()}\n",
                    "- Duration:\n": f"- Duration: {chapter_cli.format_time(round(duration * 1000))}\n",
                    "- Embedded title:\n": f"- Embedded title: {tags.get('title', '')}\n",
                    "- Embedded author/artist:\n": f"- Embedded author/artist: {tags.get('artist', '')}\n",
                    "- Embedded narrator/album artist:\n": f"- Embedded narrator/album artist: {tags.get('narrator', tags.get('album_artist', ''))}\n",
                }
                for old, new in replacements.items():
                    text = text.replace(old, new)
                path.write_text(text, encoding="utf-8")
            except Exception as exc:
                messagebox.showerror("Edition research notes", f"Could not prepare the notes file:\n{exc}", parent=self.batch_dialog)
                return
        item["status"] = "Research notes ready; review edition before matching"
        self._refresh_batch_item(int(selection[0]))
        try:
            self._open_markdown_file(path)
        except OSError as exc:
            messagebox.showerror("Edition research notes", f"The notes file is ready, but could not be opened:\n{exc}", parent=self.batch_dialog)

    def _batch_lookup_next(self) -> None:
        while self.batch_lookup_index < len(self.batch_items) and not self.batch_items[self.batch_lookup_index]["include"]:
            self.batch_lookup_index += 1
        if self.batch_lookup_index >= len(self.batch_items):
            messagebox.showinfo("Online chapter search", "Online lookup is complete. Review the batch map statuses, then create the M4B files.", parent=self.batch_dialog)
            return
        index = self.batch_lookup_index
        item = self.batch_items[index]
        item["status"] = "Searching online catalog..."
        self._refresh_batch_item(index)
        self.batch_dialog.update_idletasks()

        def worker() -> None:
            try:
                duration = item.get("duration")
                tags = item.get("tags", {})
                if duration is None:
                    raise chapter_cli.ChapterToolError(item.get("inspection_error", "FFprobe could not inspect this file."))
                notes = item["notes"] if item["notes"].is_file() else None
                candidates = chapter_research.search_candidates(
                    title=tags.get("title", item["audio"].stem),
                    author=tags.get("artist", ""),
                    narrator=tags.get("narrator", tags.get("album_artist", "")),
                    runtime_seconds=duration,
                    language=tags.get("language", ""),
                    notes_path=notes,
                )
                result = (candidates, None)
            except Exception as exc:
                result = ([], str(exc))
            self.after(0, lambda: self._finish_batch_lookup(index, result[0], result[1]))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_batch_lookup(self, index: int, candidates: list, error: str | None) -> None:
        item = self.batch_items[index]
        if error:
            item["status"] = "Search error; skipped"
            item["error"] = error
            item["online_result"] = "failed"
            item["online_failure_reason"] = error
            self._refresh_batch_item(index)
            messagebox.showwarning("Online chapter search", f"{item['audio'].name}\n\n{error}\n\nThis book will be skipped in this batch.", parent=self.batch_dialog)
            self.batch_lookup_index += 1
            self._batch_lookup_next()
            return
        if not candidates:
            item["status"] = "No online match; skipped"
            item["online_result"] = "failed"
            item["online_failure_reason"] = "No matching recording was found in the online catalog."
            self._refresh_batch_item(index)
            self.batch_lookup_index += 1
            self._batch_lookup_next()
            return
        lines = [f"Choose the recording for:\n{item['audio'].name}\n"]
        lines.extend(f"{n}. {candidate.summary}" for n, candidate in enumerate(candidates[:10], start=1))
        choice = simpledialog.askinteger(
            "Review online edition match",
            "\n".join(lines) + "\n\nEnter a number, or Cancel to skip this book:",
            minvalue=1,
            maxvalue=min(10, len(candidates)),
            parent=self.batch_dialog,
        )
        if choice is None:
            item["status"] = "Skipped by user"
            item["online_result"] = "user_skipped"
            self._refresh_batch_item(index)
            self.batch_lookup_index += 1
            self._batch_lookup_next()
            return
        candidate = candidates[choice - 1]
        if not messagebox.askyesno(
            "Confirm exact recording",
            f"{item['audio'].name}\n\n{candidate.summary}\n\nSource:\n{candidate.source_url}\n\nUse this recording's chapter timings?",
            parent=self.batch_dialog,
        ):
            item["status"] = "Skipped by user"
            item["online_result"] = "user_skipped"
            self._refresh_batch_item(index)
            self.batch_lookup_index += 1
            self._batch_lookup_next()
            return
        item["status"] = "Loading chapter list..."
        self._refresh_batch_item(index)
        self.batch_dialog.update_idletasks()

        def worker() -> None:
            try:
                chapters = [chapter_cli.Chapter(start, title) for start, title in chapter_research.fetch_chapters(candidate)]
                duration_ms = int(round(item["duration"] * 1000))
                if any(chapter.start_ms >= duration_ms for chapter in chapters):
                    raise chapter_research.ResearchError("Catalog chapter times exceed this audio file's duration.")
                result = (chapters, None)
            except Exception as exc:
                result = ([], str(exc))
            self.after(0, lambda: self._finish_batch_chapters(index, candidate, result[0], result[1]))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_batch_chapters(self, index: int, candidate, chapters: list, error: str | None) -> None:
        item = self.batch_items[index]
        if error:
            item["status"] = "Invalid/empty chapter list; skipped"
            item["error"] = error
            item["online_result"] = "failed"
            item["online_failure_reason"] = error
            self._refresh_batch_item(index)
            messagebox.showwarning("Online chapter list", f"{item['audio'].name}\n\n{error}", parent=self.batch_dialog)
        else:
            try:
                map_path = chapter_cli.next_available_map(item["audio"], "online-chapters")
                chapter_cli.write_chapter_map(map_path, chapters)
                item.update(map_path=map_path, chapters=chapters, source=candidate.source_url, online_result="success", status=f"Ready: {len(chapters)} online markers")
                self._refresh_batch_item(index)
            except Exception as exc:
                item["status"] = f"Could not save map: {exc}"
                item["online_result"] = "failed"
                item["online_failure_reason"] = str(exc)
                self._refresh_batch_item(index)
        self.batch_lookup_index += 1
        self._batch_lookup_next()

    def _process_batch(self) -> None:
        ready = []
        errors = []
        ffprobe = chapter_cli.resolve_tool(self.preferences.get("ffprobe", "ffprobe"), "FFprobe")
        for index, item in enumerate(self.batch_items):
            if not item["include"]:
                continue
            map_path = item.get("map_path")
            if not map_path or not Path(map_path).is_file():
                continue
            try:
                duration = item.get("duration")
                if duration is None:
                    duration, _ = chapter_cli.probe_audio(ffprobe, item["audio"])
                chapter_cli.read_chapter_map(Path(map_path), duration)
                if item["output"].exists():
                    item["status"] = "Skipped: output already exists"
                    self._refresh_batch_item(index)
                    continue
                ready.append({
                    "audio": str(item["audio"]),
                    "chapter_map": str(map_path),
                    "output": str(item["output"]),
                    "notes": str(item["notes"]) if item["notes"].is_file() else None,
                })
                item["status"] = "Ready to create"
                self._refresh_batch_item(index)
            except Exception as exc:
                item["status"] = f"Map needs correction: {exc}"
                self._refresh_batch_item(index)
                errors.append(f"{item['audio'].name}: {exc}")
        if errors:
            messagebox.showwarning("Review chapter maps", "Some maps need changes before processing:\n\n" + "\n".join(errors[:10]), parent=self.batch_dialog)
            return
        if not ready:
            if self.batch_method_used == "internet" and any(item.get("online_result") == "failed" and item["include"] and not item["output"].exists() for item in self.batch_items):
                self._offer_periodic_fallback(0)
            else:
                messagebox.showinfo("Batch chapter markers", "No books are ready to create. Prepare a method and review the CSV maps.", parent=self.batch_dialog)
            return
        ready_audio = {Path(job["audio"]) for job in ready}
        already_chaptered = [item for item in self.batch_items if item["audio"] in ready_audio and item.get("chapter_count")]
        if already_chaptered:
            names = "\n".join(f"- {item['audio'].name}: {item['chapter_count']} existing chapters" for item in already_chaptered[:8])
            suffix = "\n…and more." if len(already_chaptered) > 8 else ""
            if not messagebox.askyesno(
                "Review existing chapters",
                f"You included {len(already_chaptered)} book(s) that already contain embedded chapters. Review each incoming file in a player to see whether its chapters meet your needs before creating another chaptered copy. Use Open selected source to review them.\n\n{names}{suffix}\n\nContinue with the selected books?",
                parent=self.batch_dialog,
            ):
                return
        encoding = self._review_encoding([job["audio"] for job in ready], self.batch_dialog)
        if encoding is None:
            return
        encoding_summary, encoding_flags = encoding
        if not messagebox.askyesno(
            "Create chaptered audiobooks",
            f"Create and verify {len(ready)} new M4B file(s) under:\n\n{self.batch_output_root}\n\nAudio handling: {encoding_summary}\n\nOriginal files will remain unchanged. Existing outputs are skipped.",
            parent=self.batch_dialog,
        ):
            return
        manifest = Path(tempfile.gettempdir()) / f"audiobook-batch-{os.getpid()}-{time.time_ns()}.json"
        try:
            manifest.write_text(json.dumps(ready, indent=2), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Batch processing", f"Could not prepare the batch:\n{exc}", parent=self.batch_dialog)
            return
        command = self._worker_command([
            "batch-run-manifest", str(manifest),
            "--ffmpeg", self.preferences.get("ffmpeg", "ffmpeg"),
            "--ffprobe", self.preferences.get("ffprobe", "ffprobe"),
            *encoding_flags,
        ])
        self.batch_run_items = ready
        self._show_progress(command, self.batch_output_root, manifest, on_complete=self._batch_processing_finished)

    def _batch_processing_finished(self, return_code: int) -> None:
        for job in getattr(self, "batch_run_items", []):
            audio = Path(job["audio"])
            index = next((i for i, item in enumerate(self.batch_items) if item["audio"] == audio), None)
            if index is not None and Path(job["output"]).exists():
                self.batch_items[index]["status"] = "Created and verified"
                self._refresh_batch_item(index)
        self._offer_periodic_fallback(return_code)

    def _offer_periodic_fallback(self, return_code: int) -> None:
        if self.batch_fallback_offered or self.batch_method_used != "internet":
            return
        self.batch_fallback_offered = True
        failed = [
            item for item in self.batch_items
            if item.get("online_result") == "failed" and item["include"] and not item["output"].exists()
        ]
        if not failed:
            return
        names = "\n".join(f"- {item['audio'].name}" for item in failed[:8])
        suffix = "\n…and more." if len(failed) > 8 else ""
        parent = self.batch_dialog if hasattr(self, "batch_dialog") and self.batch_dialog.winfo_exists() else self
        if not messagebox.askyesno(
            "Try periodic markers for missed books?",
            f"Online chapter timings could not be prepared for {len(failed)} selected book(s). After the current file-creation run is complete, you can create periodic navigation markers for any of these books.\n\n{names}{suffix}\n\nWould you like to choose the books and marker interval now?",
            parent=parent,
        ):
            return
        self._show_periodic_fallback_dialog(failed, parent)

    def _show_periodic_fallback_dialog(self, items: list[dict], parent) -> None:
        self.periodic_fallback_items = items
        dialog = tk.Toplevel(self)
        self.periodic_fallback_dialog = dialog
        dialog.title("Periodic-marker fallback")
        dialog.transient(parent)
        dialog.geometry("780x520")
        dialog.minsize(680, 420)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Select books for periodic navigation markers", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        ttk.Label(frame, text="These books did not receive an online chapter map. Choose which ones should receive evenly spaced markers; successful online maps and books you skipped are not included.", wraplength=730).pack(anchor="w", pady=(5, 12))
        interval_row = ttk.Frame(frame)
        interval_row.pack(fill="x", pady=(0, 10))
        ttk.Label(interval_row, text="Marker interval (minutes):").pack(side="left")
        self.periodic_fallback_interval = tk.StringVar(value=self.batch_interval_var.get() if hasattr(self, "batch_interval_var") else "15")
        ttk.Entry(interval_row, textvariable=self.periodic_fallback_interval, width=8).pack(side="left", padx=(8, 0))
        ttk.Label(interval_row, text="The same interval applies to each selected book.").pack(side="left", padx=(10, 0))
        listing = ttk.Frame(frame)
        listing.pack(fill="both", expand=True)
        self.periodic_fallback_tree = ttk.Treeview(listing, columns=("process", "audio", "reason"), show="headings", selectmode="browse")
        self.periodic_fallback_tree.heading("process", text="Process")
        self.periodic_fallback_tree.heading("audio", text="Audiobook")
        self.periodic_fallback_tree.heading("reason", text="Online lookup result")
        self.periodic_fallback_tree.column("process", width=75, anchor="center", stretch=False)
        self.periodic_fallback_tree.column("audio", width=300)
        self.periodic_fallback_tree.column("reason", width=340)
        self.periodic_fallback_tree.bind("<Double-1>", self._toggle_periodic_fallback_item)
        scroll = ttk.Scrollbar(listing, orient="vertical", command=self.periodic_fallback_tree.yview)
        self.periodic_fallback_tree.configure(yscrollcommand=scroll.set)
        self.periodic_fallback_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        for index, item in enumerate(items):
            item["fallback_selected"] = True
            self.periodic_fallback_tree.insert("", "end", iid=str(index), values=("Include", str(item["audio"].relative_to(self.batch_root)), item.get("online_failure_reason", "Online chapter map was not available")))
        footer = ttk.Frame(frame)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(footer, text="Cancel", command=dialog.destroy).pack(side="right", padx=(0, 8))
        ttk.Button(footer, text="Create periodic-marker M4Bs", command=self._create_periodic_fallback).pack(side="right")

    def _toggle_periodic_fallback_item(self, event) -> str | None:
        if self.periodic_fallback_tree.identify_region(event.x, event.y) != "cell" or self.periodic_fallback_tree.identify_column(event.x) != "#1":
            return None
        row = self.periodic_fallback_tree.identify_row(event.y)
        if not row:
            return None
        index = int(row)
        item = self.periodic_fallback_items[index]
        item["fallback_selected"] = not item["fallback_selected"]
        self.periodic_fallback_tree.set(row, "process", "Include" if item["fallback_selected"] else "Skip")
        return "break"

    def _create_periodic_fallback(self) -> None:
        try:
            interval = float(self.periodic_fallback_interval.get())
            if interval <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Marker interval", "Enter an interval greater than zero minutes.", parent=self.periodic_fallback_dialog)
            return
        ready = []
        errors = []
        for item in self.periodic_fallback_items:
            if not item.get("fallback_selected"):
                continue
            if item["output"].exists():
                item["status"] = "Skipped: output already exists"
                errors.append(f"{item['audio'].name}: output already exists")
                continue
            try:
                duration = item.get("duration")
                if duration is None:
                    raise chapter_cli.ChapterToolError(item.get("inspection_error", "Could not read the audio duration."))
                chapters = chapter_cli.generate_interval_chapters(duration, interval)
                map_path = chapter_cli.next_available_map(item["audio"], "interval-chapters")
                chapter_cli.write_chapter_map(map_path, chapters)
                item.update(map_path=map_path, chapters=chapters, status=f"Ready: {len(chapters)} periodic fallback markers")
                self._refresh_batch_item(self.batch_items.index(item))
                ready.append({
                    "audio": str(item["audio"]),
                    "chapter_map": str(map_path),
                    "output": str(item["output"]),
                    "notes": str(item["notes"]) if item["notes"].is_file() else None,
                })
            except Exception as exc:
                item["status"] = f"Periodic markers failed: {exc}"
                errors.append(f"{item['audio'].name}: {exc}")
                self._refresh_batch_item(self.batch_items.index(item))
        if not ready:
            messagebox.showinfo("Periodic-marker fallback", "No selected books are ready for periodic-marker creation." + ("\n\n" + "\n".join(errors[:8]) if errors else ""), parent=self.periodic_fallback_dialog)
            return
        encoding = self._review_encoding([job["audio"] for job in ready], self.periodic_fallback_dialog)
        if encoding is None:
            return
        encoding_summary, encoding_flags = encoding
        if not messagebox.askyesno(
            "Create periodic-marker audiobooks",
            f"Create {len(ready)} new M4B file(s) with a marker every {interval:g} minute(s)?\n\nOutput folder: {self.batch_output_root}\n\nAudio handling: {encoding_summary}\n\nOriginal audio files will remain unchanged.",
            parent=self.periodic_fallback_dialog,
        ):
            return
        manifest = Path(tempfile.gettempdir()) / f"audiobook-batch-fallback-{os.getpid()}-{time.time_ns()}.json"
        try:
            manifest.write_text(json.dumps(ready, indent=2), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Periodic-marker fallback", f"Could not prepare the batch:\n{exc}", parent=self.periodic_fallback_dialog)
            return
        self.periodic_run_items = ready
        command = self._worker_command([
            "batch-run-manifest", str(manifest),
            "--ffmpeg", self.preferences.get("ffmpeg", "ffmpeg"),
            "--ffprobe", self.preferences.get("ffprobe", "ffprobe"),
            *encoding_flags,
        ])
        self.periodic_fallback_dialog.destroy()
        self._show_progress(command, self.batch_output_root, manifest, on_complete=self._periodic_fallback_finished)

    def _periodic_fallback_finished(self, return_code: int) -> None:
        for job in getattr(self, "periodic_run_items", []):
            if Path(job["output"]).exists():
                audio = Path(job["audio"])
                index = next((i for i, item in enumerate(self.batch_items) if item["audio"] == audio), None)
                if index is not None:
                    self.batch_items[index]["status"] = "Created with periodic fallback markers"
                    self._refresh_batch_item(index)

    def show_chapter_step(self) -> None:
        headings = {
            1: ("1 of 4 · Choose audio", "Select one supported audiobook file. The source will remain unchanged."),
            2: ("2 of 4 · Edition details and research", "Create or select optional notes to help identify the exact audiobook edition."),
            3: ("3 of 4 · Chapter plan", "Import researched chapter starts or create evenly spaced navigation markers."),
            4: ("4 of 4 · Review and create", "Check the input, marker plan, output location, and audio handling."),
        }
        title, subtitle = headings[self.wizard_step]
        page = self._replace_page(title, subtitle)
        if self.wizard_step == 1:
            self._chapter_input_page(page)
        elif self.wizard_step == 2:
            self._research_page(page)
        elif self.wizard_step == 3:
            self._chapter_map_page(page)
        else:
            self._review_page(page)

    def _chapter_input_page(self, page: ttk.Frame) -> None:
        path_row = ttk.Frame(page)
        path_row.pack(fill="x", pady=(0, 14))
        self.audio_var = tk.StringVar(value=str(self.book.get("audio") or ""))
        ttk.Label(path_row, text="Audio file").pack(side="left", padx=(0, 10))
        ttk.Entry(path_row, textvariable=self.audio_var).pack(side="left", fill="x", expand=True)
        ttk.Button(path_row, text="Browse…", command=self._browse_audio).pack(side="left", padx=(8, 0))

        self.audio_info = ttk.LabelFrame(page, text="File information", padding=14)
        self.audio_info.pack(fill="x", pady=(0, 12))
        self.audio_info_text = tk.StringVar(value="Choose an audio file to inspect its duration and embedded tags.")
        ttk.Label(self.audio_info, textvariable=self.audio_info_text, justify="left", wraplength=900).pack(anchor="w")
        ttk.Button(self.audio_info, text="Open source in default player", command=self._open_single_source).pack(anchor="w", pady=(6, 0))

        self.output_var = tk.StringVar(value=self.book.get("output", ""))
        out = ttk.Frame(page)
        out.pack(fill="x", pady=(8, 0))
        ttk.Label(out, text="Output M4B").pack(side="left", padx=(0, 10))
        ttk.Entry(out, textvariable=self.output_var).pack(side="left", fill="x", expand=True)
        ttk.Button(out, text="Browse…", command=self._browse_output).pack(side="left", padx=(8, 0))
        self._wizard_buttons(page, back=self.show_home, next_command=self._validate_input, next_text="Next")
        if self.audio_var.get():
            self._inspect_audio(Path(self.audio_var.get()))

    def _browse_audio(self) -> None:
        initial = existing_folder(self.preferences.get("incoming_dir"))
        selected = filedialog.askopenfilename(initialdir=initial, filetypes=[("Supported audio", "*.m4b *.m4a *.mp3 *.wav *.flac *.aac *.ogg *.opus *.wma"), ("All files", "*.*")])
        if selected:
            self.audio_var.set(selected)
            self._inspect_audio(Path(selected))

    def _inspect_audio(self, path: Path) -> None:
        try:
            ffprobe = chapter_cli.resolve_tool(self.preferences.get("ffprobe", "ffprobe"), "FFprobe")
            duration, info = chapter_cli.probe_audio(ffprobe, path)
        except Exception as exc:
            self.book.update({"audio": None, "duration": 0.0, "probe": {}})
            self.audio_info_text.set(f"Could not inspect this file: {exc}")
            return
        tags = {str(k).lower(): str(v) for k, v in info.get("format", {}).get("tags", {}).items()}
        chapter_count = len(info.get("chapters", []))
        resolved_path = path.resolve()
        reviewed_same_file = self.book.get("audio") == resolved_path and self.book.get("chapter_review_acknowledged", False)
        self.book.update({"audio": resolved_path, "duration": duration, "probe": info, "tags": tags, "input_chapter_count": chapter_count, "chapter_review_acknowledged": reviewed_same_file})
        size = path.stat().st_size / (1024 * 1024)
        audio_streams = sum(1 for stream in info.get("streams", []) if stream.get("codec_type") == "audio")
        self.audio_info_text.set(
            f"Name: {path.name}\nFormat: {path.suffix.lstrip('.').upper()}  ·  Duration: {chapter_cli.format_time(round(duration * 1000))}\n"
            f"Source audio bitrate: {' / '.join(chapter_cli.rate_label(rate) for rate in chapter_cli.source_audio_rates(info))}\n"
            f"Size: {size:,.1f} MB  ·  Audio streams: {audio_streams}\n"
            f"Title: {tags.get('title', '(not embedded)')}  ·  Author/artist: {tags.get('artist', '(not embedded)')}  ·  Narrator/album artist: {tags.get('album_artist', '(not embedded)')}"
        )
        self.audio_info_text.set(self.audio_info_text.get() + f"\nEmbedded chapters: {chapter_count}" + (" - review the incoming file before creating another chaptered copy." if chapter_count else ""))
        current_output = self.output_var.get().strip()
        previous_auto_output = self.book.get("auto_output", "")
        if not current_output or (previous_auto_output and current_output == previous_auto_output):
            output_dir = Path(self.preferences.get("output_dir") or path.parent)
            generated = str(output_dir / (path.stem + ".chaptered.m4b"))
            self.output_var.set(generated)
            self.book["auto_output"] = generated

    def _browse_output(self) -> None:
        current = self.output_var.get()
        if current:
            initial, filename = str(Path(current).parent), Path(current).name
        else:
            initial, filename = self.preferences.get("output_dir") or str(Path.home()), "Chaptered.m4b"
        selected = filedialog.asksaveasfilename(initialdir=existing_folder(initial), initialfile=filename, defaultextension=".m4b", filetypes=[("M4B audiobook", "*.m4b")])
        if selected:
            self.output_var.set(selected)
            self.book["auto_output"] = ""

    def _open_single_source(self) -> None:
        audio = self.book.get("audio")
        if not audio or not Path(audio).is_file():
            messagebox.showinfo("Review incoming audiobook", "Choose a valid audio file first.", parent=self)
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(audio))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(audio)])
            else:
                subprocess.Popen(["xdg-open", str(audio)])
        except OSError as exc:
            messagebox.showerror("Review incoming audiobook", str(exc), parent=self)

    def _validate_input(self) -> None:
        path_text = self.audio_var.get().strip()
        if not path_text:
            messagebox.showwarning("Choose audio", "Select an audio file first.", parent=self)
            return
        candidate = Path(path_text).expanduser()
        current_audio = self.book.get("audio")
        if not current_audio or candidate.resolve() != current_audio:
            self._inspect_audio(candidate)
        if not self.book.get("audio"):
            messagebox.showerror("Choose audio", self.audio_info_text.get(), parent=self)
            return
        output = self.output_var.get().strip()
        if not output.lower().endswith(".m4b"):
            messagebox.showwarning("Output file", "The output filename must end in .m4b.", parent=self)
            return
        self.book["output"] = output
        if Path(output).exists():
            messagebox.showwarning("Output file exists", "Choose a new output filename. Existing files are never overwritten.", parent=self)
            return
        chapter_count = self.book.get("input_chapter_count", 0)
        if chapter_count and not self.book.get("chapter_review_acknowledged"):
            if not messagebox.askyesno(
                "Incoming file already has chapters",
                f"FFprobe found {chapter_count} embedded chapter(s) in this file. Review the incoming audiobook in a player to see whether its existing chapters meet your needs before creating another chaptered copy.\n\nContinue to the chapter workflow anyway?",
                parent=self,
            ):
                return
            self.book["chapter_review_acknowledged"] = True
        self.wizard_step = 2
        self.show_chapter_step()

    def _research_page(self, page: ttk.Frame) -> None:
        audio: Path = self.book["audio"]
        notes_default = audio.with_name(audio.stem + ".research-notes.md")
        self.notes_var = tk.StringVar(value=str(self.notes_path or (notes_default if notes_default.exists() else "")))
        ttk.Label(page, text="Edition notes file (optional)").pack(anchor="w")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(5, 12))
        ttk.Entry(row, textvariable=self.notes_var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse…", command=self._browse_notes).pack(side="left", padx=(8, 0))

        actions = ttk.Frame(page)
        actions.pack(fill="x", pady=(0, 12))
        ttk.Button(actions, text="Create and open research notes…", command=self._create_and_open_notes).pack(side="left")
        ttk.Button(actions, text="Open selected notes", command=self._open_notes).pack(side="left", padx=8)
        ttk.Button(actions, text="Search online catalog for chapters", command=self._search_online_single).pack(side="left")

        details = ttk.LabelFrame(page, text="Detected edition details", padding=14)
        details.pack(fill="both", expand=True)
        tags = self.book.get("tags", {})
        fields = [
            ("File name", audio.name),
            ("Title", tags.get("title", audio.stem)),
            ("Author", tags.get("artist", "")),
            ("Narrator", tags.get("album_artist", "")),
            ("Publisher / recording year", tags.get("date", "")),
            ("Duration", chapter_cli.format_time(round(self.book["duration"] * 1000))),
        ]
        for i, (label, value) in enumerate(fields):
            ttk.Label(details, text=label + ":", width=23).grid(row=i, column=0, sticky="nw", pady=4)
            ttk.Label(details, text=value or "(not available in file metadata)", wraplength=730).grid(row=i, column=1, sticky="nw", pady=4)
        details.columnconfigure(1, weight=1)

        chapter_help = ttk.LabelFrame(page, text="Using chapter information from the web", padding=10)
        chapter_help.pack(fill="x", pady=(10, 0))
        ttk.Label(
            chapter_help,
            text=(
                "Search the online chapter catalog to find recording-specific times. Review the edition and chapter list "
                "before using them. To research another source, create and edit a chapter-map CSV, then import it on the "
                "next page. Periodic markers remain available there as well."
            ),
            wraplength=850,
            justify="left",
        ).pack(anchor="w")
        ttk.Button(
            chapter_help,
            text="Create and open chapter map CSV",
            command=self._create_and_open_chapter_map,
        ).pack(anchor="w", pady=(8, 0))

        self._wizard_buttons(page, back=self._back_to_input, next_command=self._continue_research, next_text="Next")

    def _back_to_input(self) -> None:
        self.wizard_step = 1
        self.show_chapter_step()

    def _browse_notes(self) -> None:
        selected = filedialog.askopenfilename(initialdir=existing_folder(self.book["audio"].parent), filetypes=[("Markdown", "*.md"), ("All files", "*.*")])
        if selected:
            self.notes_var.set(selected)
            self.notes_path = Path(selected)

    def _create_and_open_notes(self) -> None:
        audio: Path = self.book["audio"]
        destination = Path(self.notes_var.get()).expanduser() if self.notes_var.get().strip() else audio.with_name(audio.stem + ".research-notes.md")
        if destination.exists():
            if not messagebox.askyesno("Research notes exist", f"Open the existing notes file?\n\n{destination}", parent=self):
                return
        else:
            if not TEMPLATE.is_file():
                messagebox.showerror("Template missing", f"The research-notes template could not be found:\n{TEMPLATE}", parent=self)
                return
            try:
                text = TEMPLATE.read_text(encoding="utf-8")
                tags = self.book.get("tags", {})
                replacements = {
                    "- File name:\n": f"- File name: {audio.name}\n",
                    "- File format:\n": f"- File format: {audio.suffix.lstrip('.').upper()}\n",
                    "- Duration:\n": f"- Duration: {chapter_cli.format_time(round(self.book['duration'] * 1000))}\n",
                    "- Embedded title:\n": f"- Embedded title: {tags.get('title', '')}\n",
                    "- Embedded author/artist:\n": f"- Embedded author/artist: {tags.get('artist', '')}\n",
                    "- Embedded narrator/album artist:\n": f"- Embedded narrator/album artist: {tags.get('album_artist', '')}\n",
                }
                for old, new in replacements.items():
                    text = text.replace(old, new)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(text, encoding="utf-8")
            except OSError as exc:
                messagebox.showerror("Research notes", f"Could not create the notes file:\n{exc}", parent=self)
                return
        self.notes_var.set(str(destination))
        self.notes_path = destination
        try:
            self._open_markdown_file(destination)
        except (OSError, chapter_research.ResearchError) as exc:
            messagebox.showerror("Open research notes", f"The notes file was created, but could not be opened:\n{exc}", parent=self)

    def _open_notes(self) -> None:
        path = Path(self.notes_var.get()).expanduser() if self.notes_var.get().strip() else None
        if path is None or not path.is_file():
            messagebox.showinfo("Research notes", "Create notes from the template or browse to an existing Markdown file.", parent=self)
            return
        self.notes_path = path
        try:
            self._open_markdown_file(path)
        except (OSError, chapter_research.ResearchError) as exc:
            messagebox.showerror("Open research notes", str(exc), parent=self)

    def _open_markdown_file(self, path: Path) -> None:
        if sys.platform == "win32":
            chooser_pending = not self.preferences.get("markdown_open_with_completed", False)
            os.startfile(str(path), "openas" if chooser_pending else "open")
            if chooser_pending:
                updated = dict(self.preferences)
                updated["markdown_open_with_completed"] = True
                save_preferences(updated)
                self.preferences = updated
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])

    def forget_markdown_editor(self) -> None:
        updated = dict(self.preferences)
        updated["markdown_open_with_completed"] = False
        try:
            save_preferences(updated)
        except OSError as exc:
            messagebox.showerror("Preferences", f"Could not reset the Markdown editor choice:\n{exc}", parent=self)
            return
        self.preferences = updated
        messagebox.showinfo(
            "Markdown editor",
            "The next time either research-notes button opens a file, Windows will show the Open with chooser again.",
            parent=self,
        )

    def _search_web(self) -> None:
        tags = self.book.get("tags", {})
        terms = list(dict.fromkeys(
            term.strip()
            for term in (tags.get("title", self.book["audio"].stem), tags.get("artist", ""), tags.get("album_artist", ""))
            if term and term.strip()
        ))
        query = " ".join(terms).strip() + " audiobook chapter times"
        webbrowser.open("https://www.google.com/search?q=" + quote_plus(query))

    def _search_online_single(self) -> None:
        audio: Path = self.book["audio"]
        tags = self.book.get("tags", {})
        notes = Path(self.notes_var.get()).expanduser() if self.notes_var.get().strip() else None
        status = tk.Toplevel(self)
        status.title("Searching online chapter catalog")
        status.transient(self)
        status.resizable(False, False)
        ttk.Label(status, text=f"Searching for chapter timings for:\n{audio.name}", padding=18).pack()
        status.geometry("440x120")
        status.grab_set()

        def worker() -> None:
            try:
                candidates = chapter_research.search_candidates(
                    title=tags.get("title", audio.stem),
                    author=tags.get("artist", ""),
                    narrator=tags.get("narrator", tags.get("album_artist", "")),
                    runtime_seconds=self.book["duration"],
                    language=tags.get("language", ""),
                    notes_path=notes,
                )
                result: tuple[list, str | None] = (candidates, None)
            except Exception as exc:
                result = ([], str(exc))
            self.after(0, lambda: self._finish_online_single(status, result[0], result[1]))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_online_single(self, status: tk.Toplevel, candidates: list, error: str | None) -> None:
        if not status.winfo_exists():
            return
        status.grab_release()
        status.destroy()
        if error:
            messagebox.showerror("Online chapter search", error, parent=self)
            return
        if not candidates:
            messagebox.showinfo(
                "No chapter match found",
                "The online chapter catalog did not find a recording match. You can still import a manual CSV or generate periodic markers.",
                parent=self,
            )
            return
        lines = ["Choose the catalog recording that matches this audiobook. Review the narrator, publisher, year, and runtime.\n"]
        for index, candidate in enumerate(candidates[:10], start=1):
            lines.append(f"{index}. {candidate.summary}")
        choice = simpledialog.askinteger(
            "Choose matching recording",
            "\n".join(lines) + "\n\nEnter the matching number, or Cancel to keep researching manually:",
            minvalue=1,
            maxvalue=min(10, len(candidates)),
            parent=self,
        )
        if choice is None:
            return
        candidate = candidates[choice - 1]
        if not messagebox.askyesno(
            "Use this recording's chapters?",
            f"{candidate.summary}\n\nChapter source:\n{candidate.source_url}\n\nUse these chapter times?",
            parent=self,
        ):
            return
        fetch_status = tk.Toplevel(self)
        fetch_status.title("Loading chapter list")
        fetch_status.transient(self)
        ttk.Label(fetch_status, text="Loading and checking the selected recording's chapter starts...", padding=18).pack()
        fetch_status.geometry("500x100")
        fetch_status.grab_set()

        def worker() -> None:
            try:
                chapters = chapter_research.fetch_chapters(candidate)
                result: tuple[list, str | None] = (chapters, None)
            except Exception as exc:
                result = ([], str(exc))
            self.after(0, lambda: self._finish_online_chapters(fetch_status, candidate, result[0], result[1]))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_online_chapters(self, status: tk.Toplevel, candidate, chapters: list, error: str | None) -> None:
        if status.winfo_exists():
            status.grab_release()
            status.destroy()
        if error:
            messagebox.showerror("Online chapter list", error, parent=self)
            return
        duration_ms = int(round(self.book["duration"] * 1000))
        if any(start_ms >= duration_ms for start_ms, _ in chapters):
            messagebox.showwarning(
                "Recording length differs",
                "At least one catalog chapter starts beyond this file's duration. Choose a different edition or use a manual map/periodic markers.",
                parent=self,
            )
            return
        audio: Path = self.book["audio"]
        destination = self._available_chapter_map_path(audio, "online-chapters")
        try:
            with destination.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["start", "title"])
                for start_ms, title in chapters:
                    writer.writerow([fmt_time(start_ms), title])
        except OSError as exc:
            messagebox.showerror("Online chapter map", f"Could not save the downloaded chapter map:\n{exc}", parent=self)
            return
        try:
            self.chapters = [chapter_cli.Chapter(start_ms, title) for start_ms, title in chapters]
            self.book["map_path"] = destination.resolve()
            self.book["chapter_source"] = candidate.source_url
            self.book["map_status_text"] = f"Downloaded {len(chapters)} chapter starts to {destination.name}; review them on the next page."
            if hasattr(self, "map_status"):
                self.map_status.set(self.book["map_status_text"])
            messagebox.showinfo(
                "Chapter map ready",
                f"Created a CSV with {len(chapters)} chapter starts.\n\n{destination}\n\nThe next page will show the list for review.",
                parent=self,
            )
        except tk.TclError as exc:
            messagebox.showerror("Online chapter map", str(exc), parent=self)

    @staticmethod
    def _available_chapter_map_path(audio: Path, suffix: str) -> Path:
        base = audio.with_name(f"{audio.stem}.{suffix}")
        candidate = base.with_suffix(".csv")
        index = 2
        while candidate.exists():
            candidate = audio.with_name(f"{audio.stem}.{suffix}-{index}.csv")
            index += 1
        return candidate

    def _create_and_open_chapter_map(self) -> None:
        audio: Path = self.book["audio"]
        destination = audio.with_name(audio.stem + ".chapters.csv")
        if destination.exists():
            if not messagebox.askyesno(
                "Chapter map exists",
                f"Open the existing chapter map?\n\n{destination}",
                parent=self,
            ):
                return
        else:
            try:
                with destination.open("w", encoding="utf-8", newline="") as handle:
                    csv.writer(handle).writerow(["start", "title"])
            except OSError as exc:
                messagebox.showerror("Chapter map", f"Could not create the chapter map:\n{exc}", parent=self)
                return
        self.book["map_path"] = destination.resolve()
        try:
            if sys.platform == "win32":
                os.startfile(str(destination))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(destination)])
            else:
                subprocess.Popen(["xdg-open", str(destination)])
        except OSError as exc:
            messagebox.showerror("Open chapter map", f"The chapter map was created, but could not be opened:\n{exc}", parent=self)

    def _continue_research(self) -> None:
        candidate = self.notes_var.get().strip()
        if candidate:
            path = Path(candidate).expanduser()
            if not path.is_file():
                messagebox.showwarning("Research notes", "The selected notes file does not exist. Create it, choose another file, or clear the field to continue without notes.", parent=self)
                return
            self.notes_path = path.resolve()
        else:
            self.notes_path = None
        self.wizard_step = 3
        self.show_chapter_step()

    def _chapter_map_page(self, page: ttk.Frame) -> None:
        actions = ttk.Frame(page)
        actions.pack(fill="x", pady=(0, 10))
        ttk.Button(actions, text="Import chapter map…", command=self._import_map).pack(side="left")
        ttk.Button(actions, text="Generate evenly spaced markers…", command=self._generate_intervals).pack(side="left", padx=8)
        ttk.Button(actions, text="Save chapter map…", command=self._save_map).pack(side="left")
        ttk.Button(actions, text="Add chapter…", command=self._add_chapter).pack(side="left")
        ttk.Button(actions, text="Edit selected…", command=self._edit_chapter).pack(side="left", padx=8)
        ttk.Button(actions, text="Remove selected", command=self._remove_chapter).pack(side="left")

        container = ttk.Frame(page)
        container.pack(fill="both", expand=True)
        columns = ("number", "start", "title")
        self.chapter_tree = ttk.Treeview(container, columns=columns, show="headings", selectmode="extended", height=15)
        self.chapter_tree.heading("number", text="#")
        self.chapter_tree.heading("start", text="Start time")
        self.chapter_tree.heading("title", text="Chapter title")
        self.chapter_tree.column("number", width=60, anchor="center", stretch=False)
        self.chapter_tree.column("start", width=170, stretch=False)
        self.chapter_tree.column("title", width=650)
        scroll = ttk.Scrollbar(container, orient="vertical", command=self.chapter_tree.yview)
        self.chapter_tree.configure(yscrollcommand=scroll.set)
        self.chapter_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self._refresh_chapter_tree()
        default_status = f"{len(self.chapters)} markers loaded" if self.chapters else "Import your completed start,title CSV, or generate evenly spaced markers."
        self.map_status = tk.StringVar(value=self.book.get("map_status_text", default_status))
        ttk.Label(page, textvariable=self.map_status).pack(anchor="w", pady=(8, 0))
        self._wizard_buttons(page, back=self._continue_research_back, next_command=self._validate_chapter_plan, next_text="Next")

    def _continue_research_back(self) -> None:
        self.wizard_step = 2
        self.show_chapter_step()

    def _refresh_chapter_tree(self) -> None:
        if not hasattr(self, "chapter_tree") or not self.chapter_tree.winfo_exists():
            return
        for row in self.chapter_tree.get_children():
            self.chapter_tree.delete(row)
        for i, chapter in enumerate(self.chapters, start=1):
            self.chapter_tree.insert("", "end", iid=str(i - 1), values=(i, fmt_time(chapter.start_ms), chapter.title))

    def _import_map(self) -> None:
        initial = str(self.book["audio"].parent)
        selected = filedialog.askopenfilename(initialdir=existing_folder(initial), filetypes=[("Chapter map CSV", "*.csv"), ("All files", "*.*")])
        if not selected:
            return
        try:
            self.chapters = chapter_cli.read_chapter_map(Path(selected), self.book["duration"])
            self.book["map_path"] = Path(selected).resolve()
            self.map_status.set(f"Imported {len(self.chapters)} markers from {Path(selected).name}")
            self._refresh_chapter_tree()
        except Exception as exc:
            messagebox.showerror("Chapter map", str(exc), parent=self)

    def _generate_intervals(self) -> None:
        interval = simpledialog.askfloat("Navigation interval", "Create a marker every how many minutes?", initialvalue=15.0, minvalue=0.1, parent=self)
        if interval is None:
            return
        interval_ms = round(interval * 60_000)
        duration_ms = round(self.book["duration"] * 1000)
        self.chapters = [chapter_cli.Chapter(0, "Beginning")]
        index, start = 1, interval_ms
        while start < duration_ms:
            self.chapters.append(chapter_cli.Chapter(start, f"Navigation point {index:03d}"))
            index += 1
            start += interval_ms
        self.book.pop("map_path", None)
        self.map_status.set(f"Generated {len(self.chapters)} markers at {interval:g}-minute intervals. Review the list before continuing.")
        self._refresh_chapter_tree()

    def _save_map(self) -> None:
        audio: Path = self.book["audio"]
        selected = filedialog.asksaveasfilename(
            initialdir=existing_folder(audio.parent), initialfile=audio.stem + ".chapters.csv",
            defaultextension=".csv", filetypes=[("Chapter map CSV", "*.csv")]
        )
        if not selected:
            return
        destination = Path(selected)
        if destination.exists() and not messagebox.askyesno("Replace chapter map", f"Replace this map?\n\n{destination}", parent=self):
            return
        try:
            with destination.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["start", "title"])
                for chapter in self.chapters:
                    writer.writerow([fmt_time(chapter.start_ms), chapter.title])
            self.book["map_path"] = destination.resolve()
            self.map_status.set(f"Saved {len(self.chapters)} markers to {destination.name}")
        except OSError as exc:
            messagebox.showerror("Save chapter map", str(exc), parent=self)

    def _add_chapter(self) -> None:
        start = simpledialog.askstring("Add chapter", "Start time (HH:MM:SS.mmm):", parent=self)
        if start is None:
            return
        title = simpledialog.askstring("Add chapter", "Chapter title:", parent=self)
        if title is None:
            return
        try:
            chapter = chapter_cli.Chapter(chapter_cli.parse_time(start, 0), title.strip())
            if not chapter.title:
                raise ValueError("Chapter title cannot be blank.")
            self.chapters.append(chapter)
            self.chapters.sort(key=lambda item: item.start_ms)
            self.book.pop("map_path", None)
            self._refresh_chapter_tree()
            self.map_status.set(f"{len(self.chapters)} markers")
        except Exception as exc:
            messagebox.showerror("Add chapter", str(exc), parent=self)

    def _edit_chapter(self) -> None:
        selected = self.chapter_tree.selection()
        if len(selected) != 1:
            messagebox.showinfo("Edit chapter", "Select one chapter to edit.", parent=self)
            return
        index = int(selected[0])
        chapter = self.chapters[index]
        start = simpledialog.askstring("Edit chapter", "Start time:", initialvalue=fmt_time(chapter.start_ms), parent=self)
        if start is None:
            return
        title = simpledialog.askstring("Edit chapter", "Chapter title:", initialvalue=chapter.title, parent=self)
        if title is None:
            return
        try:
            self.chapters[index] = chapter_cli.Chapter(chapter_cli.parse_time(start, 0), title.strip())
            if not self.chapters[index].title:
                raise ValueError("Chapter title cannot be blank.")
            self.chapters.sort(key=lambda item: item.start_ms)
            self.book.pop("map_path", None)
            self._refresh_chapter_tree()
        except Exception as exc:
            messagebox.showerror("Edit chapter", str(exc), parent=self)

    def _remove_chapter(self) -> None:
        selected = sorted((int(i) for i in self.chapter_tree.selection()), reverse=True)
        if not selected:
            messagebox.showinfo("Remove chapter", "Select one or more chapters to remove.", parent=self)
            return
        for index in selected:
            del self.chapters[index]
        self.book.pop("map_path", None)
        self._refresh_chapter_tree()
        self.map_status.set(f"{len(self.chapters)} markers")

    def _validate_chapter_plan(self) -> None:
        if not self.chapters:
            messagebox.showwarning("Chapter plan", "Add or import at least one chapter marker.", parent=self)
            return
        duration_ms = round(self.book["duration"] * 1000)
        if self.chapters[0].start_ms != 0:
            messagebox.showwarning("Chapter plan", "The first chapter must start at 00:00:00.000.", parent=self)
            return
        for i, chapter in enumerate(self.chapters):
            if chapter.start_ms < 0 or chapter.start_ms >= duration_ms:
                messagebox.showwarning("Chapter plan", f"Chapter {i + 1} starts outside the audio duration.", parent=self)
                return
            if i and chapter.start_ms <= self.chapters[i - 1].start_ms:
                messagebox.showwarning("Chapter plan", "Chapter start times must be strictly increasing.", parent=self)
                return
            if not chapter.title.strip():
                messagebox.showwarning("Chapter plan", f"Chapter {i + 1} needs a title.", parent=self)
                return
        self.wizard_step = 4
        self.show_chapter_step()

    def _review_page(self, page: ttk.Frame) -> None:
        audio: Path = self.book["audio"]
        output = Path(self.book["output"])
        is_m4b = audio.suffix.lower() == ".m4b"
        summary = ttk.LabelFrame(page, text="Ready to create", padding=16)
        summary.pack(fill="x", pady=(0, 12))
        items = [
            ("Input", str(audio)),
            ("Duration", chapter_cli.format_time(round(self.book["duration"] * 1000))),
            ("Chapter markers", str(len(self.chapters))),
            ("Output", str(output)),
            ("Source audio bitrate", " / ".join(chapter_cli.rate_label(rate) for rate in chapter_cli.source_audio_rates(self.book["probe"]))),
            ("Audio handling", "Stream copy; no re-encoding" if is_m4b else self._encoding_summary()),
            ("Research notes", str(self.notes_path) if self.notes_path else "None"),
        ]
        for row, (label, value) in enumerate(items):
            ttk.Label(summary, text=label + ":", width=20).grid(row=row, column=0, sticky="nw", pady=4)
            ttk.Label(summary, text=value, wraplength=800).grid(row=row, column=1, sticky="nw", pady=4)
        summary.columnconfigure(1, weight=1)

        preview = ttk.LabelFrame(page, text="Chapter preview", padding=12)
        preview.pack(fill="both", expand=True)
        text = tk.Text(preview, height=10, wrap="none", state="normal")
        text.pack(fill="both", expand=True)
        for index, chapter in enumerate(self.chapters, start=1):
            text.insert("end", f"{index:>3}.  {fmt_time(chapter.start_ms)}  {chapter.title}\n")
        text.configure(state="disabled")
        self._wizard_buttons(page, back=self._back_to_map, next_command=self._start_processing, next_text="Review audio & create")

    def _back_to_map(self) -> None:
        self.wizard_step = 3
        self.show_chapter_step()

    def _wizard_buttons(self, page: ttk.Frame, back, next_command, next_text: str) -> None:
        bar = ttk.Frame(page)
        bar.pack(fill="x", pady=(18, 0))
        ttk.Button(bar, text="Cancel", command=self.show_home).pack(side="left")
        navigation = ttk.Frame(bar)
        navigation.pack(side="right")
        ttk.Button(navigation, text="Back", command=back).pack(side="left", padx=(0, 8))
        ttk.Button(navigation, text=next_text, command=next_command).pack(side="left")

    def _start_processing(self) -> None:
        output = Path(self.book["output"]).expanduser()
        if output.exists():
            messagebox.showerror("Output exists", "Choose a new output filename. The app will not overwrite an existing file.", parent=self)
            return
        encoding = self._review_encoding([self.book["audio"]], self)
        if encoding is None:
            return
        encoding_summary, encoding_flags = encoding
        if not messagebox.askyesno("Create chaptered M4B", f"Create this new file?\n\n{output}\n\nAudio handling: {encoding_summary}\n\nThe source audiobook will remain unchanged.", parent=self):
            return
        try:
            temp_map = Path(tempfile.gettempdir()) / f"audiobook-map-{os.getpid()}-{time.time_ns()}.csv"
            with temp_map.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["start", "title"])
                for chapter in self.chapters:
                    writer.writerow([fmt_time(chapter.start_ms), chapter.title])
        except OSError as exc:
            messagebox.showerror("Chapter map", f"Could not prepare the chapter map:\n{exc}", parent=self)
            return

        command = self._worker_command([
            "add-chapters", str(self.book["audio"]), "--chapter-map", str(temp_map),
            "--output", str(output), "--ffmpeg", self.preferences.get("ffmpeg", "ffmpeg"),
            "--ffprobe", self.preferences.get("ffprobe", "ffprobe"), *encoding_flags, "--yes"
        ])
        if self.notes_path:
            command.extend(["--notes", str(self.notes_path)])
        self._show_progress(command, output, temp_map)

    @staticmethod
    def _worker_command(arguments: list[str]) -> list[str]:
        if getattr(sys, "frozen", False):
            return [sys.executable, "--cli-worker", *arguments]
        return [sys.executable, str(Path(__file__).resolve()), "--cli-worker", *arguments]

    def _show_progress(self, command: list[str], output: Path, cleanup_path: Path | None = None, on_complete=None) -> None:
        if "fix-metadata" in command:
            success_message = "Metadata updated and verified"
        elif "batch-run-manifest" in command:
            success_message = "Batch finished; per-book results are in the log"
        else:
            success_message = "Created and verified"
        dialog = tk.Toplevel(self)
        dialog.title("Creating chaptered M4B")
        dialog.transient(self)
        dialog.geometry("760x420")
        dialog.protocol("WM_DELETE_WINDOW", lambda: None)
        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        status_text = tk.StringVar(value="Starting media processing...")
        ttk.Label(frame, textvariable=status_text, font=("Segoe UI", 12, "bold")).pack(anchor="w")
        progress = ttk.Progressbar(frame, mode="indeterminate")
        progress.pack(fill="x", pady=(8, 0))
        progress.start(12)
        log = tk.Text(frame, state="disabled", wrap="word")
        log.pack(fill="both", expand=True, pady=12)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        cancel = ttk.Button(buttons, text="Cancel", command=lambda: self._cancel_worker(dialog, cleanup_path))
        cancel.pack(side="right")
        self._active_worker_cancelled = False
        self.process_log = Path(tempfile.gettempdir()) / f"audiobook-app-{os.getpid()}-{time.time_ns()}.log"
        self.log_offset = 0
        try:
            log_handle = None
            log_handle = self.process_log.open("wb")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            worker_env = os.environ.copy()
            if self.preferences.get("show_ffmpeg_console", True):
                worker_env.pop("AUDIOBOOK_HIDE_FFMPEG_CONSOLE", None)
            else:
                worker_env["AUDIOBOOK_HIDE_FFMPEG_CONSOLE"] = "1"
            self.process = subprocess.Popen(command, stdout=log_handle, stderr=subprocess.STDOUT, creationflags=flags, env=worker_env)
            log_handle.close()
        except OSError as exc:
            progress.stop()
            if log_handle:
                log_handle.close()
            if cleanup_path:
                cleanup_path.unlink(missing_ok=True)
            dialog.destroy()
            messagebox.showerror("Could not start", str(exc), parent=self)
            return

        started_at = time.monotonic()

        def poll() -> None:
            if self.process_log and self.process_log.exists():
                try:
                    with self.process_log.open("r", encoding="utf-8", errors="replace") as stream:
                        stream.seek(self.log_offset)
                        added = stream.read()
                        self.log_offset = stream.tell()
                    if added:
                        log.configure(state="normal")
                        log.insert("end", added)
                        log.see("end")
                        log.configure(state="disabled")
                except OSError:
                    pass
            if self.process and self.process.poll() is None:
                elapsed = max(0, int(time.monotonic() - started_at))
                hours, remainder = divmod(elapsed, 3600)
                minutes, seconds = divmod(remainder, 60)
                status_text.set(
                    f"FFmpeg is still working. Elapsed time: {hours:02d}:{minutes:02d}:{seconds:02d}. "
                    "Long audiobooks may take several minutes."
                )
                dialog.after(500, poll)
                return
            return_code = self.process.returncode if self.process else 1
            progress.stop()
            progress.pack_forget()
            if cleanup_path:
                cleanup_path.unlink(missing_ok=True)
            def close_progress() -> None:
                if dialog.winfo_exists():
                    dialog.destroy()
                if on_complete and not self._active_worker_cancelled:
                    self.after_idle(lambda: on_complete(return_code))

            cancel.configure(text="Close", command=close_progress)
            dialog.protocol("WM_DELETE_WINDOW", close_progress)
            if return_code == 0:
                status_text.set("Processing complete. The output has been verified.")
                ttk.Label(buttons, text=f"{success_message}: {output}").pack(side="left")
                dialog.title("Audiobook created")
            else:
                status_text.set("Processing finished with an error. See the log below.")
                ttk.Label(buttons, text=f"Processing ended with code {return_code}.").pack(side="left")
                dialog.title("Processing stopped")

        dialog.after(300, poll)

    def _cancel_worker(self, dialog: tk.Toplevel, cleanup_path: Path | None = None) -> None:
        if self.process and self.process.poll() is None:
            self._active_worker_cancelled = True
            self.process.terminate()
        dialog.title("Cancelling…")

    def start_combiner_workflow(self) -> None:
        selected = filedialog.askdirectory(title="Select one audiobook source folder", initialdir=existing_folder(self.preferences.get("incoming_dir")))
        if not selected:
            return
        folder = Path(selected).resolve()
        try:
            files = chapter_cli.scan_audio_files(folder)
            inferred = chapter_cli.infer_folder_metadata(folder)
        except Exception as exc:
            messagebox.showerror("Audiobook folder", str(exc), parent=self)
            return
        if len(files) < 2:
            messagebox.showwarning("Audiobook folder", "Select a folder containing at least two supported audio files.", parent=self)
            return

        dialog = tk.Toplevel(self)
        dialog.title("Combine audio files")
        dialog.transient(self)
        dialog.grab_set()
        dialog.geometry("850x650")
        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Review the source order and audiobook details", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        ttk.Label(frame, text=f"Source folder: {folder}", wraplength=800).pack(anchor="w", pady=(5, 12))

        table_frame = ttk.Frame(frame)
        table_frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(table_frame, columns=("number", "file"), show="headings", height=13)
        tree.heading("number", text="#")
        tree.heading("file", text="Audio files in combination order")
        tree.column("number", width=50, anchor="center", stretch=False)
        tree.column("file", width=740)
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        for index, source in enumerate(files, start=1):
            tree.insert("", "end", values=(index, str(source.relative_to(folder))))
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        fields = ttk.Frame(frame)
        fields.pack(fill="x", pady=(14, 4))
        variables = {
            "Title": tk.StringVar(value=inferred["title"]),
            "Author": tk.StringVar(value=inferred["author"]),
            "Year": tk.StringVar(value=inferred["year"]),
        }
        for row, (label, variable) in enumerate(variables.items()):
            ttk.Label(fields, text=label, width=12).grid(row=row, column=0, sticky="w", pady=3)
            ttk.Entry(fields, textvariable=variable, width=70).grid(row=row, column=1, sticky="ew", pady=3)
        fields.columnconfigure(1, weight=1)
        default_name = ((inferred["year"] + " - ") if inferred["year"] else "") + inferred["title"] + ".m4b"
        output_folder = Path(self.preferences.get("output_dir") or folder.parent)
        output_var = tk.StringVar(value=str(output_folder / default_name))
        output_row = ttk.Frame(frame)
        output_row.pack(fill="x", pady=(8, 0))
        ttk.Label(output_row, text="Output M4B", width=12).pack(side="left")
        ttk.Entry(output_row, textvariable=output_var).pack(side="left", fill="x", expand=True)
        ttk.Button(output_row, text="Browse…", command=lambda: self._choose_output_for(output_var, default_name)).pack(side="left", padx=(8, 0))
        ttk.Label(frame, text=f"Audio handling: {self._encoding_summary()}", wraplength=780).pack(anchor="w", pady=(8, 0))
        footer = ttk.Frame(frame)
        footer.pack(fill="x", pady=(16, 0))
        ttk.Button(footer, text="Cancel", command=dialog.destroy).pack(side="left")

        def combine() -> None:
            title, author, year = (variables[k].get().strip() for k in ("Title", "Author", "Year"))
            output = Path(output_var.get()).expanduser().resolve()
            if not title or not author:
                messagebox.showwarning("Audiobook details", "Title and author are required.", parent=dialog)
                return
            if output.exists():
                messagebox.showwarning("Output exists", "Choose a new output filename. Existing files are never overwritten.", parent=dialog)
                return
            encoding = self._review_encoding(files, dialog, combine=True)
            if encoding is None:
                return
            encoding_summary, encoding_flags = encoding
            if not messagebox.askyesno("Combine audiobook", f"Combine {len(files)} files into:\n\n{output}\n\nAudio handling: {encoding_summary}\n\nThe source files will remain unchanged.", parent=dialog):
                return
            command = ["combine", str(folder), "--title", title, "--author", author, "--output", str(output),
                       "--ffmpeg", self.preferences.get("ffmpeg", "ffmpeg"), "--ffprobe", self.preferences.get("ffprobe", "ffprobe"), *encoding_flags, "--yes"]
            if year:
                command.extend(["--year", year])
            dialog.destroy()
            self._show_progress(self._worker_command(command), output)

        ttk.Button(footer, text="Review audio & combine", command=combine).pack(side="right")

    def start_metadata_workflow(self) -> None:
        selected = filedialog.askopenfilename(title="Select an M4B file", initialdir=existing_folder(self.preferences.get("incoming_dir")), filetypes=[("M4B audiobook", "*.m4b"), ("All files", "*.*")])
        if not selected:
            return
        audio = Path(selected).resolve()
        try:
            ffprobe = chapter_cli.resolve_tool(self.preferences.get("ffprobe", "ffprobe"), "FFprobe")
            info = chapter_cli.ffprobe_output(ffprobe, audio)
            duration = float(info["format"]["duration"])
            inferred = chapter_cli.infer_file_metadata(audio)
        except Exception as exc:
            messagebox.showerror("M4B metadata", f"Could not inspect this file:\n{exc}", parent=self)
            return
        dialog = tk.Toplevel(self)
        dialog.title("Fix M4B metadata")
        dialog.transient(self)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Review and correct the audiobook tags", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        ttk.Label(frame, text=f"File: {audio}\nDuration: {chapter_cli.format_time(round(duration * 1000))}  ·  Existing chapters: {len(info.get('chapters', []))}\nThe original will be backed up before replacement.", wraplength=700).pack(anchor="w", pady=(8, 16))
        variables = {
            "Title": tk.StringVar(value=inferred["title"]),
            "Author": tk.StringVar(value=inferred["author"]),
            "Year": tk.StringVar(value=inferred["year"]),
        }
        fields = ttk.Frame(frame)
        fields.pack(fill="x")
        for row, (label, variable) in enumerate(variables.items()):
            ttk.Label(fields, text=label, width=14).grid(row=row, column=0, sticky="w", pady=5)
            ttk.Entry(fields, textvariable=variable, width=65).grid(row=row, column=1, sticky="ew", pady=5)
        fields.columnconfigure(1, weight=1)
        backup = audio.with_name(audio.stem + ".before-metadata-fix.bak.m4b")
        ttk.Label(frame, text=f"Backup: {backup}", wraplength=700).pack(anchor="w", pady=(12, 0))
        footer = ttk.Frame(frame)
        footer.pack(fill="x", pady=(18, 0))
        ttk.Button(footer, text="Cancel", command=dialog.destroy).pack(side="left")

        def fix() -> None:
            title, author, year = (variables[k].get().strip() for k in ("Title", "Author", "Year"))
            if not title or not author:
                messagebox.showwarning("Audiobook details", "Title and author are required.", parent=dialog)
                return
            if backup.exists():
                messagebox.showwarning("Backup exists", f"Rename or move the existing backup before continuing:\n\n{backup}", parent=dialog)
                return
            if not messagebox.askyesno("Fix metadata", f"Update tags for this M4B?\n\n{audio}\n\nThe original will be kept at:\n{backup}", parent=dialog):
                return
            command = ["fix-metadata", str(audio), "--title", title, "--author", author,
                       "--ffmpeg", self.preferences.get("ffmpeg", "ffmpeg"), "--ffprobe", self.preferences.get("ffprobe", "ffprobe"), "--yes"]
            if year:
                command.extend(["--year", year])
            dialog.destroy()
            self._show_progress(self._worker_command(command), audio)

        ttk.Button(footer, text="Fix metadata", command=fix).pack(side="right")

    def _choose_output_for(self, variable: tk.StringVar, filename: str) -> None:
        selected = filedialog.asksaveasfilename(initialdir=existing_folder(self.preferences.get("output_dir")), initialfile=filename, defaultextension=".m4b", filetypes=[("M4B audiobook", "*.m4b")])
        if selected:
            variable.set(selected)

    def open_encoder_setup_guide(self, parent=None) -> None:
        """Open the packaged guide locally; no network or codec installation is needed."""
        parent = parent if parent is not None else self
        path = APP_DIR / ENCODER_SETUP_GUIDE
        if not path.is_file():
            messagebox.showerror("Encoder setup guide",
                                 f"{ENCODER_SETUP_GUIDE} is missing. Re-extract the complete application package.",
                                 parent=parent)
            return
        try:
            if os.name == "nt":
                try:
                    os.startfile(str(path))
                except OSError:
                    # A plain-text viewer works even without a Markdown association.
                    subprocess.Popen(["notepad.exe", str(path)])
            elif not webbrowser.open(path.as_uri()):
                raise OSError("No document viewer is available.")
        except OSError as exc:
            messagebox.showerror("Encoder setup guide", f"Could not open {path}: {exc}", parent=parent)

    def open_windows_readme(self) -> None:
        path = APP_DIR / "README-Windows.md"
        if path.is_file():
            if os.name == "nt":
                os.startfile(str(path))
            else:
                webbrowser.open(path.as_uri())
        else:
            messagebox.showinfo("Windows quick start", "README-Windows.md will be included with the Windows package.", parent=self)

    def open_ai_disclosure(self) -> None:
        path = APP_DIR / "AI_Disclosure.md"
        if path.is_file():
            if os.name == "nt":
                os.startfile(str(path))
            else:
                webbrowser.open(path.as_uri())
        else:
            messagebox.showinfo("AI Disclosure", "AI_Disclosure.md will be included with the Windows package.", parent=self)

    def show_cli_help(self) -> None:
        messagebox.showinfo("Command-line help", "Run audiobook_chapters.py --help from a command prompt.\n\nThe command-line tool is cross-platform and accepts --incoming-dir and --output-dir options.", parent=self)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--cli-worker":
        return chapter_cli.main(sys.argv[2:])
    try:
        app = AudioBookApp()
        app.mainloop()
        return 0
    except tk.TclError as exc:
        print(f"Could not start the desktop interface: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
