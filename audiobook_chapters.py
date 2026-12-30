#!/usr/bin/env python3
"""Add embedded navigation chapters to an audio file and create an M4B.

Requires Python 3.10+ and FFmpeg/FFprobe on PATH. No third-party Python
packages are used so the command-line workflow works on Windows, macOS, and
Linux and can later be called by a graphical application.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import audiobook_research as chapter_research
import subtitle_extractor as subtitles


SUPPORTED_AUDIO_SUFFIXES = {
    ".aac", ".flac", ".m4a", ".m4b", ".mp3", ".ogg", ".opus", ".wav", ".wma"
}
TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "Chapter_Research_Notes.template.md"
AAC_ENCODERS = {"aac": "FFmpeg Native AAC", "libfdk_aac": "Fraunhofer FDK AAC"}
DEFAULT_AAC_ENCODER = "aac"
DEFAULT_AAC_BITRATE = "96k"  # remembered fixed/maximum value
BITRATE_MODES = {"match": "Match source bitrate", "fixed": "Fixed bitrate", "maximum": "Maximum bitrate"}
DEFAULT_BITRATE_MODE = "match"
AAC_BITRATE_PRESETS = (32, 48, 64, 80, 96, 128, 160, 192, 256, 320)


class ChapterToolError(Exception):
    """A message suitable for showing directly to a command-line user."""


@dataclass(frozen=True)
class Chapter:
    start_ms: int
    title: str


def run_capture(command: Sequence[str]) -> str:
    try:
        result = subprocess.run(
            list(command), check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace"
        )
    except FileNotFoundError as exc:
        raise ChapterToolError(f"Could not find '{command[0]}'. Install FFmpeg and FFprobe, or pass their paths.") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or f"Process exited with code {result.returncode}."
        raise ChapterToolError(f"Command failed: {command[0]}\n{detail}")
    return result.stdout.strip()


def run_ffmpeg(command: Sequence[str]) -> subprocess.CompletedProcess:
    """Run FFmpeg, optionally keeping its console hidden for desktop launches."""
    options = {"check": False}
    if os.name == "nt" and os.environ.get("AUDIOBOOK_HIDE_FFMPEG_CONSOLE") == "1":
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(list(command), **options)


def resolve_tool(value: str, label: str) -> str:
    path = Path(value).expanduser()
    if path.is_file():
        return str(path.resolve())
    found = shutil.which(value)
    if found:
        return found
    raise ChapterToolError(f"Could not find {label} '{value}'. Install FFmpeg and FFprobe or supply an executable path.")


def normalize_aac_bitrate(value: str) -> str:
    """Accept FFmpeg's bare bits/s or a number with a k suffix; return canonical form."""
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)([kK]?)", str(value).strip())
    if not match:
        raise ChapterToolError("Enter an AAC bitrate between 8 and 512 kbps (CLI example: 96k).")
    bits = float(match[1]) * (1000 if match[2] else 1)
    if not math.isfinite(bits) or not 8000 <= bits <= 512000 or not bits.is_integer():
        raise ChapterToolError("Enter an AAC bitrate between 8 and 512 kbps (CLI example: 96k).")
    return f"{int(bits) // 1000}k" if bits % 1000 == 0 else str(int(bits))


def bitrate_kbps(value: str) -> str:
    normalized = normalize_aac_bitrate(value)
    return normalized[:-1] if normalized.endswith("k") else f"{int(normalized) / 1000:g}"


def detect_aac_encoders(ffmpeg: str) -> set[str]:
    """Probe the selected executable, not a different FFmpeg on PATH."""
    executable = resolve_tool(ffmpeg, "FFmpeg")
    options = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "timeout": 8}
    if os.name == "nt":
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        result = subprocess.run([executable, "-hide_banner", "-encoders"], **options)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ChapterToolError(f"Could not check AAC encoders in '{executable}': {exc}") from exc
    if result.returncode != 0:
        raise ChapterToolError(f"Could not check AAC encoders in '{executable}': {result.stderr.strip() or result.returncode}")
    names = re.findall(r"^\s*A[A-Z.]{5}\s+(\S+)", result.stdout, re.MULTILINE)
    return set(names).intersection(AAC_ENCODERS)


def validate_aac_encoding(ffmpeg: str, encoder: str, bitrate: str) -> str:
    if encoder not in AAC_ENCODERS:
        raise ChapterToolError(f"Unsupported AAC encoder: {encoder}")
    bitrate = normalize_aac_bitrate(bitrate)
    if encoder not in detect_aac_encoders(ffmpeg):
        raise ChapterToolError(
            f"{AAC_ENCODERS[encoder]} ({encoder}) is not available in the configured FFmpeg. "
            "Select an available encoder or configure a compatible FFmpeg executable. No substitute encoder will be used."
        )
    return bitrate


def encoding_description(encoder: str, bitrate: str) -> str:
    return f"{AAC_ENCODERS.get(encoder, encoder)} ({encoder}) at {bitrate_kbps(bitrate)} kbps"


def bitrate_bits(value: str) -> int:
    normalized = normalize_aac_bitrate(value)
    return int(normalized[:-1]) * 1000 if normalized.endswith("k") else int(normalized)


def effective_bitrate_mode(args: argparse.Namespace) -> str:
    # Preserve the meaning of existing CLI commands using --bitrate alone.
    return getattr(args, "bitrate_mode", None) or ("fixed" if getattr(args, "bitrate", None) else DEFAULT_BITRATE_MODE)


def effective_bitrate_value(args: argparse.Namespace) -> str:
    return getattr(args, "bitrate", None) or DEFAULT_AAC_BITRATE


def source_audio_rates(info: dict) -> list[int | None]:
    """Audio stream bitrates only; don't confuse container overhead with audio."""
    streams = [stream for stream in info.get("streams", []) if stream.get("codec_type") == "audio"]
    rates = []
    for stream in streams:
        try:
            rate = int(stream.get("bit_rate", 0))
            rates.append(rate if rate > 0 else None)
        except (ValueError, TypeError):
            rates.append(None)
    return rates or [None]


def rate_label(rate: int | None) -> str:
    return f"{rate / 1000:,.3f}".rstrip("0").rstrip(".") + " kbps" if rate is not None else "Unknown"


def size_label(size: float) -> str:
    return f"{size / 1_000_000:,.1f} MB"


@dataclass(frozen=True)
class EncodingPlan:
    source_rates: tuple[int | None, ...]
    target_rates: tuple[int, ...]
    estimated_bytes: float
    copy: bool = False
    note: str = ""

    @property
    def source_label(self) -> str:
        return " / ".join(rate_label(rate) for rate in self.source_rates)

    @property
    def target_label(self) -> str:
        return "Unchanged (stream copy)" if self.copy else " / ".join(rate_label(rate) for rate in self.target_rates)

    def description(self) -> str:
        return f"Source: {self.source_label}; target: {self.target_label}; estimated output: {size_label(self.estimated_bytes)}" + (f" ({self.note})" if self.note else "")


def plan_encoding(sources: Sequence[tuple[Path, float, dict]], mode: str, bitrate: str, *, combine: bool = False) -> EncodingPlan:
    if not sources:
        raise ChapterToolError("No audio sources selected.")
    duration = sum(d for _, d, _ in sources)
    if not combine and sources[0][0].suffix.lower() == ".m4b":
        path, _, info = sources[0]
        return EncodingPlan(tuple(source_audio_rates(info)), (), path.stat().st_size, True, "container and chapter size may change")
    if mode not in BITRATE_MODES:
        raise ChapterToolError("Choose a valid bitrate mode.")
    limit = bitrate_bits(bitrate) if mode != "match" else None
    if combine:
        # The combiner maps only the first audio stream; weight each track by duration.
        rates = [(source_audio_rates(info)[0], d) for _, d, info in sources]
        source_rates = (round(sum(rate * d for rate, d in rates) / duration) if all(rate is not None for rate, _ in rates) else None,)
    else:
        source_rates = tuple(source_audio_rates(sources[0][2]))
    targets = []
    notes = []
    for source_rate in source_rates:
        if mode == "fixed":
            target = limit
        elif source_rate is None:
            raise ChapterToolError("FFprobe did not report an audio stream bitrate. Choose Fixed bitrate instead.")
        elif mode == "maximum":
            target = min(source_rate, limit)
            if target < 8000:
                raise ChapterToolError("Source bitrate is below the supported 8 kbps minimum. Choose Fixed bitrate instead.")
        else:
            target = max(8000, min(source_rate, 512000))
            if target != source_rate:
                notes.append("source outside supported 8–512 kbps range; target limited")
        targets.append(target)
    if combine and len(sources) > 1:
        notes.append("duration-weighted source average")
    return EncodingPlan(source_rates, tuple(targets), duration * sum(targets) / 8, note="; ".join(dict.fromkeys(notes)))


def encoding_args(args: argparse.Namespace, ffmpeg: str, plan: EncodingPlan) -> list[str]:
    encoder = getattr(args, "encoder", DEFAULT_AAC_ENCODER)
    first = validate_aac_encoding(ffmpeg, encoder, str(plan.target_rates[0]))
    print(f"Audio handling: {AAC_ENCODERS[encoder]}; {plan.description()}")
    if len(plan.target_rates) == 1:
        return ["-c:a", encoder, "-b:a", first]
    return ["-c:a", encoder, *[flag for i, rate in enumerate(plan.target_rates) for flag in (f"-b:a:{i}", normalize_aac_bitrate(str(rate)))]]


def review_batch_encoding(args: argparse.Namespace, ffmpeg: str, items: list[dict]) -> None:
    ffprobe = resolve_tool(args.ffprobe, "FFprobe")
    encoder = getattr(args, "encoder", DEFAULT_AAC_ENCODER)
    validated = False
    for item in items:
        path = Path(item["audio"])
        duration, info = probe_audio(ffprobe, path)
        plan = plan_encoding([(path, duration, info)], effective_bitrate_mode(args), effective_bitrate_value(args))
        if not plan.copy and not validated:
            validate_aac_encoding(ffmpeg, encoder, str(plan.target_rates[0]))
            validated = True
        print(f"Audio handling: {path.name}: {plan.description()}")


def resolve_book_path(value: str, incoming_dir: str | None) -> Path:
    """Resolve a book-related path, using Incoming as the base for relative paths."""
    supplied = Path(value).expanduser()
    if supplied.is_absolute():
        return supplied.resolve()
    if incoming_dir:
        base = Path(incoming_dir).expanduser().resolve()
        if not base.is_dir():
            raise ChapterToolError(f"Incoming books folder does not exist or is not a folder: {base}")
        based_path = (base / supplied).resolve()
        if based_path.exists():
            return based_path
    current_path = supplied.resolve()
    if current_path.exists():
        return current_path
    if incoming_dir:
        return (Path(incoming_dir).expanduser().resolve() / supplied).resolve()
    return current_path


def probe_audio(ffprobe: str, audio_path: Path) -> tuple[float, dict]:
    if not audio_path.is_file():
        raise ChapterToolError(f"Audio file does not exist: {audio_path}")
    if audio_path.suffix.lower() not in SUPPORTED_AUDIO_SUFFIXES:
        allowed = ", ".join(sorted(SUPPORTED_AUDIO_SUFFIXES))
        raise ChapterToolError(f"Unsupported file extension '{audio_path.suffix}'. Supported: {allowed}")

    raw = run_capture([
        ffprobe, "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json", str(audio_path)
    ])
    try:
        info = json.loads(raw)
        duration = float(info["format"]["duration"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ChapterToolError("FFprobe could not read a valid duration from the selected audio file.") from exc
    if not math.isfinite(duration) or duration <= 0:
        raise ChapterToolError("FFprobe reported an invalid audio duration.")
    if not any(stream.get("codec_type") == "audio" for stream in info.get("streams", [])):
        raise ChapterToolError("The selected file contains no audio stream.")
    return duration, info


def parse_time(value: str, row_number: int) -> int:
    """Parse HH:MM:SS[.mmm], MM:SS[.mmm], or seconds into milliseconds."""
    text = value.strip()
    if not text:
        raise ChapterToolError(f"Chapter map row {row_number}: start time is blank.")
    try:
        parts = text.split(":")
        if len(parts) == 1:
            seconds = float(parts[0])
        elif len(parts) in (2, 3):
            whole = [int(part) for part in parts[:-1]]
            last = float(parts[-1])
            if last < 0 or last >= 60 or any(part < 0 for part in whole):
                raise ValueError
            if len(parts) == 3 and whole[1] >= 60:
                raise ValueError
            if len(parts) == 2:
                seconds = whole[0] * 60 + last
            else:
                seconds = whole[0] * 3600 + whole[1] * 60 + last
        else:
            raise ValueError
    except ValueError as exc:
        raise ChapterToolError(
            f"Chapter map row {row_number}: '{text}' is not a valid timestamp. Use HH:MM:SS[.mmm]."
        ) from exc
    if not math.isfinite(seconds) or seconds < 0:
        raise ChapterToolError(f"Chapter map row {row_number}: start time must be zero or greater.")
    return int(round(seconds * 1000))


def read_chapter_map(path: Path, duration: float) -> list[Chapter]:
    if not path.is_file():
        raise ChapterToolError(f"Chapter map does not exist: {path}")
    chapters: list[Chapter] = []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or not {"start", "title"}.issubset({name.strip().lower() for name in reader.fieldnames}):
                raise ChapterToolError("Chapter map must be a CSV file with 'start' and 'title' columns.")
            start_column = next(name for name in reader.fieldnames if name.strip().lower() == "start")
            title_column = next(name for name in reader.fieldnames if name.strip().lower() == "title")
            for row_number, row in enumerate(reader, start=2):
                start_ms = parse_time(row.get(start_column, ""), row_number)
                title = (row.get(title_column) or "").strip()
                if not title:
                    raise ChapterToolError(f"Chapter map row {row_number}: title is blank.")
                if "\n" in title or "\r" in title:
                    raise ChapterToolError(f"Chapter map row {row_number}: titles must fit on one line.")
                chapters.append(Chapter(start_ms, title))
    except UnicodeDecodeError as exc:
        raise ChapterToolError("Chapter map must be UTF-8 encoded.") from exc
    except OSError as exc:
        raise ChapterToolError(f"Could not read chapter map: {exc}") from exc

    if not chapters:
        raise ChapterToolError("Chapter map contains no chapter rows.")
    if chapters[0].start_ms != 0:
        raise ChapterToolError("The first chapter must start at 00:00:00.")
    duration_ms = int(round(duration * 1000))
    previous = -1
    for index, chapter in enumerate(chapters, start=1):
        if chapter.start_ms <= previous:
            raise ChapterToolError(f"Chapter {index} starts at the same time as, or before, the preceding chapter.")
        if chapter.start_ms >= duration_ms:
            raise ChapterToolError(f"Chapter {index} starts at or beyond the audio duration.")
        previous = chapter.start_ms
    return chapters


def make_interval_map(output_path: Path, duration: float, interval_minutes: float) -> int:
    if not math.isfinite(interval_minutes) or interval_minutes <= 0:
        raise ChapterToolError("The interval must be greater than zero minutes.")
    interval_ms = int(round(interval_minutes * 60_000))
    if interval_ms < 1:
        raise ChapterToolError("The interval is too small; choose at least 0.001 minutes.")
    duration_ms = int(round(duration * 1000))
    rows = [(0, "Beginning")]
    start = interval_ms
    number = 1
    while start < duration_ms:
        rows.append((start, f"Navigation point {number:03d}"))
        number += 1
        start += interval_ms
    if output_path.exists():
        raise ChapterToolError(f"Refusing to overwrite existing chapter map: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["start", "title"])
            for start_ms, title in rows:
                writer.writerow([format_time(start_ms), title])
    except OSError as exc:
        raise ChapterToolError(f"Could not write chapter map: {exc}") from exc
    return len(rows)


def generate_interval_chapters(duration: float, interval_minutes: float) -> list[Chapter]:
    if not math.isfinite(interval_minutes) or interval_minutes <= 0:
        raise ChapterToolError("The interval must be greater than zero minutes.")
    interval_ms = int(round(interval_minutes * 60_000))
    if interval_ms < 1:
        raise ChapterToolError("The interval is too small; choose at least 0.001 minutes.")
    duration_ms = int(round(duration * 1000))
    chapters = [Chapter(0, "Beginning")]
    number, start = 1, interval_ms
    while start < duration_ms:
        chapters.append(Chapter(start, f"Navigation point {number:03d}"))
        number += 1
        start += interval_ms
    return chapters


def write_chapter_map(path: Path, chapters: Sequence[Chapter], *, replace: bool = False) -> None:
    if path.exists() and not replace:
        raise ChapterToolError(f"Refusing to overwrite existing chapter map: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["start", "title"])
            for chapter in chapters:
                writer.writerow([format_time(chapter.start_ms), chapter.title])
    except OSError as exc:
        raise ChapterToolError(f"Could not write chapter map: {exc}") from exc


def next_available_map(audio: Path, suffix: str) -> Path:
    candidate = audio.with_name(f"{audio.stem}.{suffix}.csv")
    index = 2
    while candidate.exists():
        candidate = audio.with_name(f"{audio.stem}.{suffix}-{index}.csv")
        index += 1
    return candidate


def scan_chapter_inputs(folder: Path, output_dir: Path | None = None) -> list[Path]:
    """Find supported audiobook files recursively, excluding output and prior products."""
    if not folder.is_dir():
        raise ChapterToolError(f"Audiobook folder does not exist: {folder}")
    output_root = output_dir.resolve() if output_dir else None
    files: list[Path] = []
    for path in folder.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_AUDIO_SUFFIXES:
            continue
        if path.name.lower().endswith(".chaptered.m4b"):
            continue
        if output_root:
            try:
                path.resolve().relative_to(output_root)
                continue
            except ValueError:
                pass
        files.append(path)
    return sorted(files, key=lambda path: natural_key(str(path.relative_to(folder))))


def format_time(milliseconds: int) -> str:
    hours, rem = divmod(milliseconds, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{ms:03d}"


def escape_ffmetadata(value: str) -> str:
    return value.replace("\\", "\\\\").replace("=", "\\=").replace(";", "\\;").replace("#", "\\#").replace("\n", "\\\n")


def write_ffmetadata(path: Path, chapters: list[Chapter], duration: float, tags: dict) -> None:
    duration_ms = int(round(duration * 1000))
    lines = [";FFMETADATA1"]
    for key in ("title", "artist", "album", "album_artist", "date", "genre"):
        value = tags.get(key)
        if value:
            lines.append(f"{key}={escape_ffmetadata(str(value))}")
    for index, chapter in enumerate(chapters):
        end_ms = chapters[index + 1].start_ms if index + 1 < len(chapters) else duration_ms
        lines.extend([
            "[CHAPTER]", "TIMEBASE=1/1000", f"START={chapter.start_ms}", f"END={end_ms}",
            f"title={escape_ffmetadata(chapter.title)}"
        ])
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


def ffprobe_output(ffprobe: str, path: Path) -> dict:
    raw = run_capture([ffprobe, "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json", str(path)])
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ChapterToolError("FFprobe returned invalid verification data for the output file.") from exc


def verify_output(ffprobe: str, output: Path, expected: list[Chapter]) -> None:
    info = ffprobe_output(ffprobe, output)
    if not any(stream.get("codec_type") == "audio" for stream in info.get("streams", [])):
        raise ChapterToolError("Output verification failed: no audio stream was found.")
    actual = info.get("chapters", [])
    if len(actual) != len(expected):
        raise ChapterToolError(f"Output verification failed: expected {len(expected)} chapters, found {len(actual)}.")
    try:
        actual = sorted(actual, key=lambda chapter: float(chapter["start_time"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise ChapterToolError("Output verification failed: a chapter has invalid times.") from exc
    for index, (want, got) in enumerate(zip(expected, actual), start=1):
        actual_title = got.get("tags", {}).get("title")
        if actual_title != want.title:
            actual_sample = "; ".join(
                f"{chapter.get('start_time', '?')}s={chapter.get('tags', {}).get('title', '?')}"
                for chapter in actual[:5]
            )
            raise ChapterToolError(
                f"Output verification failed: chapter {index} title mismatch; "
                f"expected {want.title!r}, found {actual_title!r}. "
                f"First output chapters by start time: {actual_sample}."
            )
        try:
            start = float(got["start_time"])
            end = float(got["end_time"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ChapterToolError(f"Output verification failed: chapter {index} has invalid times.") from exc
        if abs(start - want.start_ms / 1000) > 0.1 or end <= start:
            expected_start = want.start_ms / 1000
            raise ChapterToolError(
                f"Output verification failed: chapter {index} has invalid boundaries; "
                f"expected start {expected_start:.3f}s, found {start:.6f}s to {end:.6f}s."
            )


def natural_key(value: str) -> str:
    return re.sub(r"\d+", lambda match: match.group(0).zfill(14), value.casefold())


def scan_audio_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        raise ChapterToolError(f"Audiobook folder does not exist: {folder}")
    files = [path for path in folder.rglob("*") if path.is_file() and path.suffix.lower() in SUPPORTED_AUDIO_SUFFIXES - {".m4b"}]
    return sorted(files, key=lambda path: natural_key(str(path.relative_to(folder))))


def infer_folder_metadata(folder: Path) -> dict[str, str]:
    leaf = folder.name
    year = ""
    if re.match(r"^\s*(\d{4})\s*[-_]*\s*", leaf):
        year = re.match(r"^\s*(\d{4})\s*[-_]*\s*", leaf).group(1)
    title = re.sub(r"^\s*\d{4}\s*[-_]*\s*", "", leaf)
    while re.search(r"\s*\([^()]*\)\s*$", title):
        title = re.sub(r"\s*\([^()]*\)\s*$", "", title).strip()
    title = title.strip().strip("-_ ")
    parent = folder.parent.name
    generic = {"audio books", "audiobooks", "audio book", "audiobook", "books", "book", "media", "library", "dlna_media"}
    return {"title": title or leaf, "year": year, "author": "" if parent.casefold() in generic else parent}


def escape_concat_path(path: Path) -> str:
    normalized = str(path.resolve()).replace("\\", "/")
    return "'" + normalized.replace("'", "'\\''") + "'"


def combine_audio(args: argparse.Namespace) -> None:
    folder = Path(args.folder).expanduser().resolve()
    ffmpeg = resolve_tool(args.ffmpeg, "FFmpeg")
    ffprobe = resolve_tool(args.ffprobe, "FFprobe")
    files = scan_audio_files(folder)
    if len(files) < 2:
        raise ChapterToolError("The selected folder must contain at least two supported audio files.")
    inferred = infer_folder_metadata(folder)
    title = (args.title or inferred["title"]).strip()
    author = (args.author or inferred["author"]).strip()
    year = (args.year or inferred["year"]).strip()
    if not title:
        raise ChapterToolError("A book title is required.")
    if not author:
        raise ChapterToolError("An author is required; provide one with --author.")
    output = Path(args.output).expanduser() if args.output else folder.parent / ((f"{year} - " if year else "") + title + ".m4b")
    output = output.resolve()
    if output.exists():
        raise ChapterToolError(f"Refusing to overwrite existing output: {output}")

    duration_ms = 0
    chapters: list[Chapter] = []
    with tempfile.TemporaryDirectory(prefix="audiobook-combine-") as work_dir:
        work = Path(work_dir)
        concat_path = work / "inputs.ffconcat"
        metadata_path = work / "chapters.ffmeta"
        concat_lines = ["ffconcat version 1.0"]
        probed = []
        for index, source in enumerate(files, start=1):
            concat_lines.append("file " + escape_concat_path(source))
            duration, info = probe_audio(ffprobe, source)
            probed.append((source, duration, info))
            chapters.append(Chapter(duration_ms, source.stem))
            duration_ms += int(round(duration * 1000))
        plan = plan_encoding(probed, effective_bitrate_mode(args), effective_bitrate_value(args), combine=True)
        audio_options = encoding_args(args, ffmpeg, plan)
        concat_path.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
        tags = {"title": title, "artist": author, "album_artist": author, "album": title, "genre": "Audiobook", "media_type": "2"}
        if year:
            tags["date"] = year
        write_ffmetadata(metadata_path, chapters, duration_ms / 1000, tags)
        print(f"Files to combine: {len(files)}")
        for index, source in enumerate(files, start=1):
            print(f"  {index:>3}. {source.relative_to(folder)}")
        print(f"Title: {title}\nAuthor: {author}\nOutput: {output}")
        if not args.yes and input("Type COMBINE to create the M4B: ").strip() != "COMBINE":
            print("Cancelled; no output was created.")
            return
        output.parent.mkdir(parents=True, exist_ok=True)
        command = [
            ffmpeg, "-hide_banner", "-nostdin", "-n", "-f", "concat", "-safe", "0", "-i", str(concat_path),
            "-f", "ffmetadata", "-i", str(metadata_path), "-map", "0:a:0", "-map_metadata", "1",
            "-map_chapters", "1", "-vn", *audio_options,
            "-movie_timescale", "1000",
            "-brand", "isom", "-movflags", "+faststart", str(output)
        ]
        result = run_ffmpeg(command)
        if result.returncode != 0 or not output.is_file():
            if output.exists():
                output.unlink()
            raise ChapterToolError(f"FFmpeg failed with exit code {result.returncode}; the source files were left untouched.")
    try:
        verify_output(ffprobe, output, chapters)
    except Exception:
        if output.exists():
            output.unlink()
        raise
    print(f"Created and verified: {output}")


def infer_file_metadata(audio: Path) -> dict[str, str]:
    base = audio.stem
    year_match = re.match(r"^\s*(\d{4})\s*[-_]*\s*", base)
    year = year_match.group(1) if year_match else ""
    title = re.sub(r"^\s*\d{4}\s*[-_]*\s*", "", base)
    while re.search(r"\s*\([^()]*\)\s*$", title):
        title = re.sub(r"\s*\([^()]*\)\s*$", "", title).strip()
    return {"title": title.strip().strip("-_ ") or base, "author": audio.parent.name, "year": year}


def fix_metadata(args: argparse.Namespace) -> None:
    target = Path(args.audio).expanduser().resolve()
    if not target.is_file() or target.suffix.lower() != ".m4b":
        raise ChapterToolError("Select an existing .m4b file.")
    ffmpeg = resolve_tool(args.ffmpeg, "FFmpeg")
    ffprobe = resolve_tool(args.ffprobe, "FFprobe")
    original = ffprobe_output(ffprobe, target)
    inferred = infer_file_metadata(target)
    title = (args.title or inferred["title"]).strip()
    author = (args.author or inferred["author"]).strip()
    year = (args.year or inferred["year"]).strip()
    if not title or not author:
        raise ChapterToolError("Book title and author are required.")
    backup = target.with_name(target.stem + ".before-metadata-fix.bak.m4b")
    if backup.exists():
        raise ChapterToolError(f"Backup file already exists: {backup}")
    print(f"File: {target}\nTitle: {title}\nAuthor: {author}\nBackup: {backup}")
    if not args.yes and input("Type FIX to write this metadata: ").strip() != "FIX":
        print("Cancelled; no file was changed.")
        return
    fd, temporary_name = tempfile.mkstemp(prefix=target.stem + ".metadatafix-", suffix=".m4b", dir=target.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    temporary.unlink()
    command = [
        ffmpeg, "-hide_banner", "-nostdin", "-n", "-i", str(target), "-map", "0:a:0", "-map", "0:v?",
        "-map_metadata", "0", "-map_chapters", "0", "-c", "copy",
        "-metadata", f"title={title}", "-metadata", f"artist={author}", "-metadata", f"album_artist={author}",
        "-metadata", f"album={title}", "-metadata", "genre=Audiobook", "-metadata", "media_type=2",
        "-brand", "isom"
    ]
    if year:
        command.extend(["-metadata", f"date={year}"])
    command.extend(["-movflags", "+faststart", str(temporary)])
    try:
        result = run_ffmpeg(command)
        if result.returncode != 0 or not temporary.is_file():
            raise ChapterToolError(f"FFmpeg failed with exit code {result.returncode}; the original M4B is untouched.")
        corrected = ffprobe_output(ffprobe, temporary)
        original_audio = sum(1 for stream in original.get("streams", []) if stream.get("codec_type") == "audio")
        corrected_audio = sum(1 for stream in corrected.get("streams", []) if stream.get("codec_type") == "audio")
        if corrected_audio < 1 or corrected_audio != original_audio:
            raise ChapterToolError("Verification failed: the audio stream count changed. The original M4B is untouched.")
        if len(corrected.get("chapters", [])) != len(original.get("chapters", [])):
            raise ChapterToolError("Verification failed: chapter count changed. The original M4B is untouched.")
        shutil.move(str(target), str(backup))
        try:
            os.replace(temporary, target)
        except OSError:
            shutil.move(str(backup), str(target))
            raise
    finally:
        if temporary.exists():
            temporary.unlink()
    print(f"Metadata updated: {target}\nBackup: {backup}\nChapters preserved: {len(corrected.get('chapters', []))}")


def add_chapters(args: argparse.Namespace) -> None:
    audio = resolve_book_path(args.audio, args.incoming_dir)
    ffmpeg = resolve_tool(args.ffmpeg, "FFmpeg")
    ffprobe = resolve_tool(args.ffprobe, "FFprobe")
    duration, source_info = probe_audio(ffprobe, audio)
    chapter_map = resolve_book_path(args.chapter_map, args.incoming_dir)
    chapters = read_chapter_map(chapter_map, duration)
    plan = plan_encoding([(audio, duration, source_info)], effective_bitrate_mode(args), effective_bitrate_value(args))
    audio_options = [] if plan.copy else encoding_args(args, ffmpeg, plan)

    if args.output:
        output = Path(args.output).expanduser()
    elif args.output_dir:
        output = Path(args.output_dir).expanduser() / (audio.stem + ".chaptered.m4b")
    else:
        output = audio.with_name(audio.stem + ".chaptered.m4b")
    output = output.resolve()
    notes = resolve_book_path(args.notes, args.incoming_dir) if args.notes else None
    if notes and not notes.is_file():
        raise ChapterToolError(f"Research notes file does not exist: {notes}")
    notes_copy = output.with_suffix(".research-notes.md") if notes else None
    if output.exists():
        raise ChapterToolError(f"Refusing to overwrite existing output: {output}")
    if notes_copy and notes_copy.exists():
        raise ChapterToolError(f"Refusing to overwrite existing research-notes copy: {notes_copy}")

    source_tags = source_info.get("format", {}).get("tags", {})
    tags = {str(key).lower(): value for key, value in source_tags.items()}
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="audiobook-chapters-") as work_dir:
        metadata_path = Path(work_dir) / "chapters.ffmeta"
        write_ffmetadata(metadata_path, chapters, duration, tags)
        command = [
            ffmpeg, "-hide_banner", "-nostdin", "-n", "-i", str(audio),
            "-f", "ffmetadata", "-i", str(metadata_path),
            "-map", "0:a?", "-map", "0:v?", "-map_metadata", "0", "-map_chapters", "1"
        ]
        if audio.suffix.lower() == ".m4b":
            command.extend(["-c", "copy"])
            print(f"Audio handling: stream copy (no re-encoding); {plan.description()}")
        else:
            command.extend([*audio_options, "-c:v", "copy"])
        video_streams = [stream for stream in source_info.get("streams", []) if stream.get("codec_type") == "video"]
        if video_streams and all(stream.get("disposition", {}).get("attached_pic") for stream in video_streams):
            command.extend(["-disposition:v:0", "attached_pic"])
        command.extend(["-movie_timescale", "1000", "-brand", "isom", "-movflags", "+faststart", str(output)])

        print(f"Input: {audio}")
        print(f"Duration: {format_time(int(round(duration * 1000)))}")
        print(f"Chapters: {len(chapters)}")
        for index, chapter in enumerate(chapters, start=1):
            print(f"  {index:>3}. {format_time(chapter.start_ms)}  {chapter.title}")
        print(f"Output: {output}")
        if notes:
            print(f"Research notes copy: {notes_copy}")
        if not args.yes:
            existing_chapters = source_info.get("chapters", [])
            if existing_chapters:
                print(f"WARNING: The incoming audio already contains {len(existing_chapters)} chapter(s). Review it in a player to see whether they meet your needs before making another chaptered copy.")
                if input("Type REVIEWED after reviewing the incoming file, or press Enter to cancel: ").strip() != "REVIEWED":
                    print("Cancelled; no output was created.")
                    return
            answer = input("Type CREATE to create this new M4B: ").strip()
            if answer != "CREATE":
                print("Cancelled; no output was created.")
                return

        result = run_ffmpeg(command)
        if result.returncode != 0 or not output.is_file():
            if output.exists():
                output.unlink()
            raise ChapterToolError(f"FFmpeg failed with exit code {result.returncode}; the source file was left untouched.")

    try:
        verify_output(ffprobe, output, chapters)
    except Exception:
        if output.exists():
            output.unlink()
        raise
    if notes and notes_copy:
        shutil.copy2(notes, notes_copy)
    print(f"Created and verified: {output}")
    if notes_copy:
        print(f"Saved research notes: {notes_copy}")


def init_notes(args: argparse.Namespace) -> None:
    destination = resolve_book_path(args.output, args.incoming_dir)
    if destination.exists() and not args.force:
        raise ChapterToolError(f"Refusing to overwrite existing file: {destination} (use --force to replace it)")
    if not TEMPLATE_PATH.is_file():
        raise ChapterToolError(f"Research-notes template is missing: {TEMPLATE_PATH}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TEMPLATE_PATH, destination)
    print(f"Created research notes from the project template: {destination.resolve()}")


def make_map(args: argparse.Namespace) -> None:
    audio = resolve_book_path(args.audio, args.incoming_dir)
    ffprobe = resolve_tool(args.ffprobe, "FFprobe")
    duration, _ = probe_audio(ffprobe, audio)
    destination = resolve_book_path(args.output, args.incoming_dir) if args.output else audio.with_name(audio.stem + ".chapters.csv")
    count = make_interval_map(destination, duration, args.interval_minutes)
    print(f"Created {count} chapter starts in {destination.resolve()}")
    print("Review or edit the CSV before running add-chapters.")


def batch_run_manifest(args: argparse.Namespace) -> None:
    manifest = Path(args.manifest).expanduser().resolve()
    try:
        items = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ChapterToolError(f"Could not read batch manifest: {exc}") from exc
    if not isinstance(items, list) or not items:
        raise ChapterToolError("The batch manifest contains no audiobook jobs.")
    succeeded = failed = 0
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            failed += 1
            print(f"[{index}/{len(items)}] ERROR: Invalid batch entry.")
            continue
        print(f"\n[{index}/{len(items)}] {item.get('audio', '(unknown audio)')}")
        job = argparse.Namespace(
            audio=item.get("audio", ""),
            chapter_map=item.get("chapter_map", ""),
            notes=item.get("notes"),
            output=item.get("output", ""),
            incoming_dir=None,
            output_dir=None,
            bitrate=args.bitrate, bitrate_mode=getattr(args, "bitrate_mode", None),
            encoder=getattr(args, "encoder", DEFAULT_AAC_ENCODER),
            ffmpeg=args.ffmpeg,
            ffprobe=args.ffprobe,
            yes=True,
        )
        try:
            add_chapters(job)
            succeeded += 1
        except (ChapterToolError, OSError, subprocess.SubprocessError) as exc:
            failed += 1
            print(f"ERROR: {exc}", file=sys.stderr)
    print(f"\nBatch complete: {succeeded} created and verified; {failed} failed.")
    if failed:
        raise ChapterToolError("One or more audiobooks failed. See the per-book results above.")


def choose_online_candidate(candidates: list[chapter_research.ChapterCandidate]) -> chapter_research.ChapterCandidate | None:
    if not candidates:
        return None
    print("Online recording matches:")
    for index, candidate in enumerate(candidates, start=1):
        print(f"  {index}. {candidate.summary}")
        print(f"     {candidate.source_url}")
    while True:
        answer = input("Enter the matching number, or press Enter to skip this book: ").strip()
        if not answer:
            return None
        if answer.isdigit() and 1 <= int(answer) <= len(candidates):
            candidate = candidates[int(answer) - 1]
            confirm = input(f"Use chapters from this exact recording? Type USE to confirm\n{candidate.summary}\n").strip()
            return candidate if confirm == "USE" else None
        print(f"Enter a number from 1 to {len(candidates)}, or press Enter to skip.")


def run_periodic_fallback(
    args: argparse.Namespace,
    failures: list[dict],
    folder: Path,
    output_dir: Path,
    ffmpeg: str,
    ffprobe: str,
) -> None:
    if not failures:
        return
    print(f"\nOnline chapter lookup did not prepare maps for {len(failures)} selected book(s).")
    for index, item in enumerate(failures, start=1):
        print(f"  {index}. {item['audio'].relative_to(folder)} — {item['reason']}")
    if input("Try periodic navigation markers for some of these books? [y/N]: ").strip().casefold() not in {"y", "yes"}:
        print("Periodic-marker fallback skipped.")
        return
    selection = input("Enter file numbers separated by commas, ALL for every listed book, or press Enter for all: ").strip()
    if not selection or selection.upper() == "ALL":
        selected = set(range(1, len(failures) + 1))
    else:
        try:
            selected = {int(part.strip()) for part in selection.split(",")}
            if any(index < 1 or index > len(failures) for index in selected):
                raise ValueError
        except ValueError as exc:
            raise ChapterToolError(f"Enter numbers from 1 to {len(failures)}, ALL, or press Enter.") from exc
    if not selected:
        print("No books selected for periodic markers.")
        return
    interval_text = input(f"Marker interval in minutes [{args.interval_minutes:g}]: ").strip()
    try:
        interval = float(interval_text) if interval_text else args.interval_minutes
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError
    except ValueError as exc:
        raise ChapterToolError("The periodic-marker interval must be a number greater than zero.") from exc

    prepared: list[dict[str, str | None]] = []
    for index, item in enumerate(failures, start=1):
        if index not in selected:
            continue
        audio = item["audio"]
        output = output_dir / audio.relative_to(folder).parent / (audio.stem + ".chaptered.m4b")
        if output.exists():
            print(f"Skipping {audio.name}; output already exists: {output}")
            continue
        try:
            chapters = generate_interval_chapters(item["duration"], interval)
            map_path = next_available_map(audio, "interval-chapters")
            write_chapter_map(map_path, chapters)
            prepared.append({
                "audio": str(audio),
                "chapter_map": str(map_path),
                "output": str(output),
                "notes": str(audio.with_name(audio.stem + ".research-notes.md")) if audio.with_name(audio.stem + ".research-notes.md").is_file() else None,
            })
            print(f"Prepared {len(chapters)} periodic markers for {audio.name} using {map_path.name}.")
        except (ChapterToolError, OSError) as exc:
            print(f"Could not prepare periodic markers for {audio.name}: {exc}", file=sys.stderr)
    if not prepared:
        print("No books were ready for periodic-marker creation.")
        return
    print(f"Ready to create {len(prepared)} periodic-marker M4B file(s).")
    review_batch_encoding(args, ffmpeg, prepared)
    if not args.yes and input("Type CREATE to begin the fallback batch: ").strip() != "CREATE":
        print("Cancelled; no fallback M4B files were created.")
        return
    manifest = Path(tempfile.gettempdir()) / f"audiobook-periodic-fallback-{os.getpid()}-{time.time_ns()}.json"
    try:
        manifest.write_text(json.dumps(prepared, indent=2), encoding="utf-8")
        worker_args = argparse.Namespace(manifest=str(manifest), bitrate=args.bitrate, bitrate_mode=getattr(args, "bitrate_mode", None), encoder=getattr(args, "encoder", DEFAULT_AAC_ENCODER), ffmpeg=ffmpeg, ffprobe=ffprobe)
        batch_run_manifest(worker_args)
    except ChapterToolError as exc:
        print(f"Periodic fallback batch ended with errors: {exc}", file=sys.stderr)
    finally:
        manifest.unlink(missing_ok=True)


def batch_add_chapters(args: argparse.Namespace) -> None:
    folder = Path(args.folder).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else folder / "Output"
    files = scan_chapter_inputs(folder, output_dir)
    if not files:
        raise ChapterToolError(f"No supported audiobook files were found under {folder}.")
    ffprobe = resolve_tool(args.ffprobe, "FFprobe")
    ffmpeg = resolve_tool(args.ffmpeg, "FFmpeg")
    inspected: list[tuple[Path, int]] = []
    print(f"Found {len(files)} audiobook files. Checking each for existing chapters...")
    for index, audio in enumerate(files, start=1):
        try:
            _, info = probe_audio(ffprobe, audio)
            count = len(info.get("chapters", []))
            inspected.append((audio, count))
            label = f"{count} existing chapter(s)" if count else "no embedded chapters"
            print(f"  {index}. {audio.relative_to(folder)} — {label}")
        except ChapterToolError as exc:
            inspected.append((audio, -1))
            print(f"  {index}. {audio.relative_to(folder)} — inspection failed: {exc}")
    default_selection = {index for index, (_, count) in enumerate(inspected, start=1) if count == 0}
    print("Files with existing chapters or inspection errors are excluded by default. Review them before including.")
    selection = input("Enter file numbers separated by commas, ALL to include every file, or press Enter for unchaptered files only: ").strip()
    if selection.upper() == "ALL":
        selected_indices = set(range(1, len(files) + 1))
    elif selection:
        try:
            selected_indices = {int(part.strip()) for part in selection.split(",")}
            if any(index < 1 or index > len(files) for index in selected_indices):
                raise ValueError
        except ValueError as exc:
            raise ChapterToolError(f"Enter numbers from 1 to {len(files)}, ALL, or press Enter.") from exc
    else:
        selected_indices = default_selection
    if not selected_indices:
        print("No audiobooks selected; no output files were created.")
        return
    files = [audio for index, (audio, _) in enumerate(inspected, start=1) if index in selected_indices]
    prepared: list[dict[str, str | None]] = []
    periodic_fallback: list[dict] = []
    skipped = 0
    print(f"Selected {len(files)} audiobook file(s), including subfolders.")
    print(f"Chapter method: {args.mode}")
    for index, audio in enumerate(files, start=1):
        print(f"\nPreparing [{index}/{len(files)}]: {audio}")
        output = output_dir / audio.relative_to(folder).parent / (audio.stem + ".chaptered.m4b")
        if output.exists():
            print(f"Skipping; output already exists: {output}")
            skipped += 1
            continue
        duration: float | None = None
        try:
            duration, info = probe_audio(ffprobe, audio)
            if args.mode == "interval":
                chapters = generate_interval_chapters(duration, args.interval_minutes)
                map_path = next_available_map(audio, "interval-chapters")
                write_chapter_map(map_path, chapters)
            elif args.mode == "manual":
                map_path = audio.with_name(audio.stem + ".chapters.csv")
                if not map_path.is_file():
                    print(f"Skipping; create or edit this chapter map first: {map_path}")
                    skipped += 1
                    continue
                chapters = read_chapter_map(map_path, duration)
            else:
                tags = {str(key).lower(): str(value) for key, value in info.get("format", {}).get("tags", {}).items()}
                notes = audio.with_name(audio.stem + ".research-notes.md")
                candidates = chapter_research.search_candidates(
                    title=tags.get("title", audio.stem),
                    author=tags.get("artist", ""),
                    narrator=tags.get("narrator", tags.get("album_artist", "")),
                    runtime_seconds=duration,
                    language=tags.get("language", ""),
                    notes_path=notes if notes.is_file() else None,
                )
                if not candidates:
                    periodic_fallback.append({"audio": audio, "duration": duration, "reason": "No matching recording was found in the online catalog."})
                    print("No online recording match; eligible for periodic-marker fallback.")
                    skipped += 1
                    continue
                candidate = choose_online_candidate(candidates)
                if candidate is None:
                    print("Skipping; no recording was selected.")
                    skipped += 1
                    continue
                online_chapters = chapter_research.fetch_chapters(candidate)
                chapters = [Chapter(start, title) for start, title in online_chapters]
                if any(chapter.start_ms >= int(round(duration * 1000)) for chapter in chapters):
                    print("Skipping; catalog chapter starts extend beyond this audio file.")
                    skipped += 1
                    continue
                map_path = next_available_map(audio, "online-chapters")
                write_chapter_map(map_path, chapters)
                print(f"Chapter source: {candidate.source_url}")
            read_chapter_map(map_path, duration)
            prepared.append({
                "audio": str(audio),
                "chapter_map": str(map_path),
                "output": str(output),
                "notes": str(audio.with_name(audio.stem + ".research-notes.md")) if audio.with_name(audio.stem + ".research-notes.md").is_file() else None,
            })
            print(f"Prepared {len(chapters) if args.mode != 'manual' else 'manual'} chapter markers using {map_path.name}.")
        except (ChapterToolError, chapter_research.ResearchError, OSError) as exc:
            print(f"Skipping after preparation error: {exc}", file=sys.stderr)
            skipped += 1
            if args.mode == "internet" and duration is not None:
                periodic_fallback.append({"audio": audio, "duration": duration, "reason": str(exc)})
    if not prepared:
        if args.mode == "internet" and periodic_fallback:
            run_periodic_fallback(args, periodic_fallback, folder, output_dir, ffmpeg, ffprobe)
            return
        raise ChapterToolError(f"No audiobooks were ready to process; {skipped} skipped.")
    print(f"\nReady to create {len(prepared)} M4B file(s); {skipped} skipped.")
    review_batch_encoding(args, ffmpeg, prepared)
    for item in prepared:
        print(f"  {item['audio']} -> {item['output']}")
    if not args.yes and input("Type CREATE to begin the batch: ").strip() != "CREATE":
        print("Cancelled; no M4B files were created.")
        return
    manifest = Path(tempfile.gettempdir()) / f"audiobook-batch-{os.getpid()}-{time.time_ns()}.json"
    try:
        manifest.write_text(json.dumps(prepared, indent=2), encoding="utf-8")
        worker_args = argparse.Namespace(manifest=str(manifest), bitrate=args.bitrate, bitrate_mode=getattr(args, "bitrate_mode", None), encoder=getattr(args, "encoder", DEFAULT_AAC_ENCODER), ffmpeg=ffmpeg, ffprobe=ffprobe)
        try:
            batch_run_manifest(worker_args)
        except ChapterToolError as exc:
            print(f"Primary batch ended with errors: {exc}", file=sys.stderr)
    finally:
        manifest.unlink(missing_ok=True)
    if args.mode == "internet" and periodic_fallback:
        run_periodic_fallback(args, periodic_fallback, folder, output_dir, ffmpeg, ffprobe)


def list_subtitles(args) -> None:
    tracks = subtitles.probe_tracks(resolve_tool(args.ffprobe, "FFprobe"), Path(args.video))
    if not tracks:
        print("No embedded subtitle tracks found.")
    for track in tracks:
        print(f"Stream {track.index}: {track.name} | {track.language} | {track.codec} | {', '.join(track.flags) or '-'} | {track.compatibility}")


def extract_subtitles(args) -> None:
    source = Path(args.video).expanduser().resolve()
    folder = Path(args.output_dir).expanduser().resolve()
    tracks = subtitles.probe_tracks(resolve_tool(args.ffprobe, "FFprobe"), source)
    selected = [t for t in tracks if t.supported] if args.all else [t for t in tracks if t.index in args.streams]
    if not args.all and set(args.streams) != {t.index for t in selected}:
        raise subtitles.SubtitleError("One or more requested absolute stream indexes are not subtitle tracks.")
    if not selected:
        raise subtitles.SubtitleError("No compatible subtitle tracks selected.")
    subtitles.validate_folder(folder)
    ffmpeg = resolve_tool(args.ffmpeg, "FFmpeg")
    plan = subtitles.plan_extractions(source, folder, selected, args.title)
    failures = 0
    for item in plan:
        result = subtitles.extract_one(ffmpeg, source, item)
        print(f"{result.status}: {item.path}{' - ' + result.detail if result.detail else ''}")
        failures += result.status != "Successful"
    if failures:
        raise subtitles.SubtitleError(f"{failures} of {len(plan)} requested tracks were not extracted.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audiobook combining, metadata, chapters, and video subtitle tools for Windows, macOS, and Linux.",
        epilog="Chapter map CSV columns: start,title. Times may be HH:MM:SS.mmm, MM:SS.mmm, or seconds."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    listing = subparsers.add_parser("list-subtitles", help="List embedded video subtitle tracks and absolute stream indexes.")
    listing.add_argument("video", help="Source video file")
    listing.add_argument("--ffprobe", default="ffprobe")
    listing.set_defaults(func=list_subtitles)

    extraction = subparsers.add_parser("extract-subtitles", help="Extract selected text subtitle tracks as SRT without overwriting.")
    extraction.add_argument("video", help="Source video file")
    extraction.add_argument("--output-dir", required=True, help="Existing destination folder")
    selection = extraction.add_mutually_exclusive_group(required=True)
    selection.add_argument("--streams", nargs="+", type=int, help="Absolute stream indexes from list-subtitles")
    selection.add_argument("--all", action="store_true", help="Extract all compatible text subtitle tracks")
    extraction.add_argument("--title", help="Movie or show name (default: video filename stem)")
    extraction.add_argument("--ffmpeg", default="ffmpeg")
    extraction.add_argument("--ffprobe", default="ffprobe")
    extraction.set_defaults(func=extract_subtitles)

    notes = subparsers.add_parser("init-notes", help="Copy the edition-research Markdown template for a book.")
    notes.add_argument("output", help="Destination .md path for the per-book research notes")
    notes.add_argument("--incoming-dir", help="Base folder for a relative notes path")
    notes.add_argument("--force", action="store_true", help="Replace the destination file if it already exists")
    notes.set_defaults(func=init_notes)

    make = subparsers.add_parser("make-map", help="Generate evenly spaced navigation markers in a CSV map.")
    make.add_argument("audio", help="Input audio file")
    make.add_argument("--interval-minutes", type=float, required=True, help="Spacing between navigation markers")
    make.add_argument("--output", help="CSV destination (default: beside audio as <name>.chapters.csv)")
    make.add_argument("--incoming-dir", help="Base folder for relative audio paths")
    make.add_argument("--ffprobe", default="ffprobe", help="FFprobe executable or path (default: ffprobe on PATH)")
    make.set_defaults(func=make_map)

    batch = subparsers.add_parser(
        "batch-add-chapters",
        help="Recursively create chaptered M4Bs using online research, periodic markers, or per-book CSV maps.",
    )
    batch.add_argument("folder", help="Folder to scan, including all subfolders")
    batch.add_argument("--mode", required=True, choices=("internet", "interval", "manual"), help="Chapter source for the batch")
    batch.add_argument("--interval-minutes", type=float, default=15.0, help="Shared navigation-marker interval for --mode interval (default: 15)")
    batch.add_argument("--output-dir", help="Output folder (default: <folder>/Output); relative subfolders are mirrored")
    batch.add_argument("--bitrate", help="Fixed target or maximum AAC bitrate (e.g. 96k); alone selects fixed mode")
    batch.add_argument("--bitrate-mode", choices=BITRATE_MODES, help="Default: match source; fixed or maximum use --bitrate (96k if omitted)")
    batch.add_argument("--encoder", choices=AAC_ENCODERS, default=DEFAULT_AAC_ENCODER, help="AAC encoder for non-M4B input (default: aac)")
    batch.add_argument("--ffmpeg", default="ffmpeg", help="FFmpeg executable or path")
    batch.add_argument("--ffprobe", default="ffprobe", help="FFprobe executable or path")
    batch.add_argument("--yes", action="store_true", help="Skip the final CREATE confirmation")
    batch.set_defaults(func=batch_add_chapters)

    manifest = subparsers.add_parser("batch-run-manifest", help=argparse.SUPPRESS)
    manifest.add_argument("manifest", help="Internal JSON batch manifest")
    manifest.add_argument("--bitrate", help="Fixed target or maximum AAC bitrate (e.g. 96k); alone selects fixed mode")
    manifest.add_argument("--bitrate-mode", choices=BITRATE_MODES, help="Default: match source; fixed or maximum use --bitrate (96k if omitted)")
    manifest.add_argument("--encoder", choices=AAC_ENCODERS, default=DEFAULT_AAC_ENCODER)
    manifest.add_argument("--ffmpeg", default="ffmpeg")
    manifest.add_argument("--ffprobe", default="ffprobe")
    manifest.set_defaults(func=batch_run_manifest)

    add = subparsers.add_parser("add-chapters", help="Create a new chaptered M4B from an audio file and CSV map.")
    add.add_argument("audio", help="Input audio file")
    add.add_argument("--chapter-map", required=True, help="CSV file containing start,title columns")
    add.add_argument("--notes", help="Optional per-book Markdown edition-research notes to keep beside output")
    add.add_argument("--output", help="Output M4B (overrides --output-dir; default is beside input)")
    add.add_argument("--incoming-dir", help="Base folder for relative audio, chapter-map, and notes paths")
    add.add_argument("--output-dir", help="Default folder for the completed M4B (overridden by --output)")
    add.add_argument("--bitrate", help="Fixed target or maximum AAC bitrate (e.g. 96k); alone selects fixed mode")
    add.add_argument("--bitrate-mode", choices=BITRATE_MODES, help="Default: match source; fixed or maximum use --bitrate (96k if omitted)")
    add.add_argument("--encoder", choices=AAC_ENCODERS, default=DEFAULT_AAC_ENCODER, help="AAC encoder for non-M4B input (default: aac)")
    add.add_argument("--ffmpeg", default="ffmpeg", help="FFmpeg executable or path (default: ffmpeg on PATH)")
    add.add_argument("--ffprobe", default="ffprobe", help="FFprobe executable or path (default: ffprobe on PATH)")
    add.add_argument("--yes", action="store_true", help="Skip the final CREATE confirmation")
    add.set_defaults(func=add_chapters)

    combine = subparsers.add_parser("combine", help="Combine multiple audio files into a single chaptered M4B.")
    combine.add_argument("folder", help="Audiobook source folder; supported audio is found recursively")
    combine.add_argument("--title", help="Book title (default: inferred from folder name)")
    combine.add_argument("--author", help="Author (default: inferred from parent folder)")
    combine.add_argument("--year", help="Publication year (default: inferred from folder name)")
    combine.add_argument("--output", help="Output M4B (default: parent folder, named from year and title)")
    combine.add_argument("--bitrate", help="Fixed target or maximum AAC bitrate (e.g. 96k); alone selects fixed mode")
    combine.add_argument("--bitrate-mode", choices=BITRATE_MODES, help="Default: match source; fixed or maximum use --bitrate (96k if omitted)")
    combine.add_argument("--encoder", choices=AAC_ENCODERS, default=DEFAULT_AAC_ENCODER, help="AAC encoder (default: aac)")
    combine.add_argument("--ffmpeg", default="ffmpeg", help="FFmpeg executable or path")
    combine.add_argument("--ffprobe", default="ffprobe", help="FFprobe executable or path")
    combine.add_argument("--yes", action="store_true", help="Skip the final COMBINE confirmation")
    combine.set_defaults(func=combine_audio)

    fixer = subparsers.add_parser("fix-metadata", help="Correct tags in an M4B while preserving audio and chapters.")
    fixer.add_argument("audio", help="Existing M4B file")
    fixer.add_argument("--title", help="Book title (default: inferred from filename)")
    fixer.add_argument("--author", help="Author (default: inferred from parent folder)")
    fixer.add_argument("--year", help="Publication year (default: inferred from filename)")
    fixer.add_argument("--ffmpeg", default="ffmpeg", help="FFmpeg executable or path")
    fixer.add_argument("--ffprobe", default="ffprobe", help="FFprobe executable or path")
    fixer.add_argument("--yes", action="store_true", help="Skip the final FIX confirmation")
    fixer.set_defaults(func=fix_metadata)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
        return 0
    except (ChapterToolError, chapter_research.ResearchError, subtitles.SubtitleError, OSError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
