"""Local, loss-aware extraction of embedded text subtitles to SRT."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from threading import Event


VIDEO_SUFFIXES = (".mp4", ".mkv", ".m4v", ".mov", ".avi", ".ts", ".m2ts", ".webm")
TEXT_CODECS = {"subrip", "srt", "mov_text", "ass", "ssa", "webvtt", "text"}
BITMAP_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"}
LANGUAGES = dict(eng="English", spa="Spanish", fra="French", fre="French", deu="German", ger="German", ita="Italian", por="Portuguese", jpn="Japanese", zho="Chinese", chi="Chinese", kor="Korean", rus="Russian", ara="Arabic", hin="Hindi", nld="Dutch", dut="Dutch", pol="Polish", swe="Swedish", und="Unknown")


class SubtitleError(Exception):
    pass


@dataclass(frozen=True)
class Track:
    index: int
    codec: str
    language: str
    title: str
    flags: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        if self.title:
            return self.title
        base = LANGUAGES.get(self.language.lower(), self.language) if self.language else "Unknown"
        if "SDH" in self.flags:
            base += " SDH"
        if "Forced" in self.flags:
            base += " Forced"
        return base if base != "Unknown" else f"Subtitle {self.index}"

    @property
    def supported(self) -> bool:
        return self.codec in TEXT_CODECS

    @property
    def compatibility(self) -> str:
        if self.supported:
            return "SRT (styling may be lost)" if self.codec in {"ass", "ssa", "webvtt", "mov_text"} else "SRT"
        return "Requires OCR" if self.codec in BITMAP_CODECS else "Unsupported codec"


@dataclass(frozen=True)
class Extraction:
    track: Track
    path: Path


@dataclass(frozen=True)
class Result:
    extraction: Extraction
    status: str
    detail: str = ""


def probe_tracks(ffprobe: str, source: Path) -> list[Track]:
    if not source.is_file():
        raise SubtitleError(f"Video file does not exist: {source}")
    command = [ffprobe, "-v", "error", "-show_streams", "-of", "json", str(source.resolve())]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", creationflags=flags)
    if result.returncode:
        raise SubtitleError(result.stderr.strip() or "FFprobe could not inspect the file.")
    try:
        streams = json.loads(result.stdout)["streams"]
        if not any(s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic") for s in streams):
            raise SubtitleError("The selected file does not contain a video stream.")
        tracks = []
        for stream in streams:
            if stream.get("codec_type") != "subtitle":
                continue
            tags = {k.lower(): str(v).strip() for k, v in stream.get("tags", {}).items()}
            disposition = stream.get("disposition", {})
            labels = tuple(label for key, label in (("default", "Default"), ("forced", "Forced"), ("hearing_impaired", "SDH")) if disposition.get(key))
            handler = tags.get("handler_name", "")
            if handler.lower().replace(" ", "") in {"subtitlehandler", "texthandler", "text"}:
                handler = ""
            tracks.append(Track(int(stream["index"]), stream.get("codec_name", "unknown"), tags.get("language", "und"), tags.get("title") or handler, labels))
        return tracks
    except (ValueError, KeyError, TypeError) as exc:
        raise SubtitleError("FFprobe returned invalid stream information.") from exc


def safe_name(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", value).strip().rstrip(". ")
    if not value:
        return "Subtitle"
    if re.match(r"(?i)^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|$)", value):
        value = "_" + value
    return value


def plan_extractions(source: Path, folder: Path, tracks: list[Track], title: str | None = None) -> list[Extraction]:
    used: set[str] = set()
    plan = []
    for track in tracks:
        if not track.supported:
            raise SubtitleError(f"Stream {track.index}: {track.compatibility}")
        base = f"{safe_name(title.strip() if title and title.strip() else source.stem)}_{safe_name(track.name)}"
        # Leave space for suffixes, including on filesystems with 255-byte names.
        base = base.encode("utf-8")[:220].decode("utf-8", errors="ignore").rstrip(". ")
        name = base + ".srt"
        counter = 2
        while name.casefold() in used:
            name = f"{base}_{counter}.srt"
            counter += 1
        used.add(name.casefold())
        plan.append(Extraction(track, folder / name))
    return plan


def existing_output(path: Path) -> bool:
    return os.path.lexists(path) or any(p.name.casefold() == path.name.casefold() for p in path.parent.iterdir())


def validate_folder(folder: Path) -> None:
    if not folder.is_dir():
        raise SubtitleError(f"Subtitle Extractions folder does not exist: {folder}")
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".subtitle-write-test-"):
            pass
    except OSError as exc:
        raise SubtitleError(f"Cannot write to Subtitle Extractions folder: {folder}\n{exc}") from exc


def extract_one(ffmpeg: str, source: Path, item: Extraction, *, cancel: Event | None = None, show_console: bool | None = None) -> Result:
    if cancel and cancel.is_set():
        return Result(item, "Cancelled")
    try:
        if existing_output(item.path):
            return Result(item, "Skipped", "Output already exists; not overwritten.")
        with tempfile.TemporaryDirectory(prefix=".subtitle-", dir=item.path.parent) as temp:
            srt = Path(temp) / "track.srt"
            command = [ffmpeg, "-nostdin", "-v", "error", "-n", "-copyts", "-start_at_zero", "-i", str(source.resolve()), "-map", f"0:{item.track.index}", "-c:s", "srt", "-f", "srt", str(srt)]
            flags = 0
            if os.name == "nt" and show_console is not None:
                flags = getattr(subprocess, "CREATE_NEW_CONSOLE" if show_console else "CREATE_NO_WINDOW", 0)
            # A visible Windows console receives FFmpeg's diagnostic output.
            visible = os.name == "nt" and show_console is True
            with subprocess.Popen(command, stdout=None if visible else subprocess.DEVNULL, stderr=None if visible else subprocess.PIPE, creationflags=flags) as process:
                while True:
                    try:
                        _, error = process.communicate(timeout=0.2)
                        break
                    except subprocess.TimeoutExpired:
                        if cancel and cancel.is_set():
                            process.terminate()
                            try:
                                process.communicate(timeout=3)
                            except subprocess.TimeoutExpired:
                                process.kill()
                                process.communicate()
                            return Result(item, "Cancelled")
                if process.returncode:
                    raise SubtitleError((error or b"").decode("utf-8", errors="replace").strip() or f"FFmpeg exited with code {process.returncode}.")
            if cancel and cancel.is_set():
                return Result(item, "Cancelled")
            content = srt.read_text(encoding="utf-8-sig")
            if not re.search(r"(?m)^\d{2,}:\d{2}:\d{2},\d{3} --> \d{2,}:\d{2}:\d{2},\d{3}", content):
                raise SubtitleError("No valid timed subtitle cues were produced.")
            if existing_output(item.path):
                return Result(item, "Skipped", "Output already exists; not overwritten.")
            # Windows rename is atomic and refuses to replace an existing file.
            # Elsewhere exclusive creation also works on filesystems without hard links.
            if os.name == "nt":
                srt.rename(item.path)
            else:
                with item.path.open("xb") as dest:
                    try:
                        with srt.open("rb") as origin:
                            shutil.copyfileobj(origin, dest)
                        dest.flush()
                    except BaseException:
                        dest.close()
                        item.path.unlink(missing_ok=True)
                        raise
        return Result(item, "Successful")
    except FileExistsError:
        return Result(item, "Skipped", "Output already exists; not overwritten.")
    except (OSError, ValueError, SubtitleError, subprocess.SubprocessError) as exc:
        return Result(item, "Failed", str(exc))
