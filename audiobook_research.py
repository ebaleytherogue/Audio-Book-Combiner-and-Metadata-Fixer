"""Online audiobook-edition lookup and chapter-map retrieval.

The public AudioSilo Meta catalog supplies recording-specific chapter starts.
All network access is read-only and uses the Python standard library.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path


API_ROOT = "https://meta.audiosilo.app/api/v1"
SITE_ROOT = "https://meta.audiosilo.app"
USER_AGENT = "AudioBookCombiner/1.0 (chapter research)"


class ResearchError(Exception):
    """A clear message suitable for the GUI or command line."""


@dataclass(frozen=True)
class ChapterCandidate:
    work_id: str
    recording_id: str
    title: str
    authors: str
    narrators: str
    publisher: str
    release_date: str
    runtime_minutes: int | None
    chapter_count: int
    score: int
    reasons: str

    @property
    def source_url(self) -> str:
        return f"{SITE_ROOT}/works/{self.work_id}/recordings/{self.recording_id}/chapters"

    @property
    def summary(self) -> str:
        details = [self.title]
        if self.authors:
            details.append("by " + self.authors)
        if self.narrators:
            details.append("narrated by " + self.narrators)
        if self.publisher:
            details.append(self.publisher)
        if self.release_date:
            details.append(self.release_date)
        if self.runtime_minutes:
            hours, minutes = divmod(self.runtime_minutes, 60)
            details.append(f"{hours}h {minutes:02d}m")
        details.append(f"{self.chapter_count} chapters")
        details.append(f"match score {self.score}/100")
        return " | ".join(details)


def _get_json(url: str, timeout: float = 20.0) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read(8_000_000)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            body = exc.read(2048).decode("utf-8", "replace")
            detail = json.loads(body).get("error", "")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            pass
        if exc.code == 429:
            raise ResearchError("The online chapter catalog is busy. Wait a little and search again.") from exc
        if exc.code == 503:
            raise ResearchError("The online chapter catalog is temporarily unavailable. Try again shortly.") from exc
        raise ResearchError(f"The online chapter catalog returned HTTP {exc.code}. {detail}".strip()) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ResearchError(f"Could not reach the online chapter catalog: {exc}") from exc
    try:
        result = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ResearchError("The online chapter catalog returned invalid JSON.") from exc
    if not isinstance(result, dict):
        raise ResearchError("The online chapter catalog returned an unexpected response.")
    return result


def _creator(value: str) -> str:
    value = value.strip()
    value = re.sub(r"\s*\(audio\)\s*$", "", value, flags=re.IGNORECASE)
    return value.strip()


def _notes_identifiers(path: Path | None) -> tuple[str, str]:
    if path is None or not path.is_file():
        return "", ""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "", ""
    isbn_match = re.search(r"(?im)^\s*-\s*ISBN:\s*([^\r\n]+)", text)
    asin_match = re.search(r"(?im)^\s*-\s*ASIN(?: or other release identifier)?:\s*([^\r\n]+)", text)
    return (
        isbn_match.group(1).strip() if isbn_match else "",
        asin_match.group(1).strip() if asin_match else "",
    )


def search_candidates(
    *,
    title: str,
    author: str = "",
    narrator: str = "",
    runtime_seconds: float | None = None,
    language: str = "",
    notes_path: Path | None = None,
    limit: int = 10,
) -> list[ChapterCandidate]:
    """Find recording-specific candidates using audio tags and optional notes."""
    title = title.strip()
    if not title:
        raise ResearchError("A book title is needed to search the online chapter catalog.")
    author = _creator(author)
    narrator = _creator(narrator)
    if narrator and author and narrator.casefold() == author.casefold():
        narrator = ""
    isbn, asin = _notes_identifiers(notes_path)
    params: list[tuple[str, str]] = [
        ("title", title),
        ("limit", str(max(1, min(limit, 20)))),
        ("expand", "work"),
        ("expand", "lean"),
    ]
    if author:
        params.append(("author", author))
    if narrator:
        params.append(("narrator", narrator))
    if runtime_seconds is not None and runtime_seconds > 0:
        params.append(("runtime", str(round(runtime_seconds))))
    if language:
        params.append(("language", language))
    if isbn:
        params.append(("isbn", isbn))
    if asin:
        params.append(("asin", asin))
    response = _get_json(f"{API_ROOT}/works/match?{urllib.parse.urlencode(params)}")
    rows = response.get("results")
    if not isinstance(rows, list):
        raise ResearchError("The online chapter catalog returned no candidate list.")

    candidates: list[ChapterCandidate] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        work = row.get("work")
        if not isinstance(work, dict):
            continue
        work_id = str(work.get("id") or row.get("id") or "")
        recording_id = str(row.get("recording_id") or "")
        if not work_id or not recording_id:
            continue
        recording = next(
            (item for item in (work.get("recordings") or []) if str(item.get("id") or "") == recording_id),
            None,
        )
        if not isinstance(recording, dict):
            continue
        authors = ", ".join(str(item.get("name", "")) for item in work.get("authors", []) if item.get("name"))
        narrators = ", ".join(str(item.get("name", "")) for item in recording.get("narrators", []) if item.get("name"))
        reasons = row.get("reasons") or {}
        reason_text = ", ".join(f"{key}: {value}" for key, value in reasons.items())
        candidates.append(ChapterCandidate(
            work_id=work_id,
            recording_id=recording_id,
            title=str(work.get("title", "Untitled")),
            authors=authors,
            narrators=narrators,
            publisher=str(recording.get("publisher", "")),
            release_date=str(recording.get("release_date", "")),
            runtime_minutes=int(recording["runtime_min"]) if recording.get("runtime_min") is not None else None,
            chapter_count=int(recording.get("chapter_count") or 0),
            score=int(row.get("score") or 0),
            reasons=reason_text,
        ))
    return candidates


def fetch_chapters(candidate: ChapterCandidate) -> list[tuple[int, str]]:
    """Return (start_ms, title) entries for one selected recording."""
    url = f"{API_ROOT}/works/{urllib.parse.quote(candidate.work_id, safe='')}/recordings/{urllib.parse.quote(candidate.recording_id, safe='')}/chapters"
    response = _get_json(url)
    rows = response.get("chapters")
    if not isinstance(rows, list) or not rows:
        raise ResearchError("This online recording has no chapter timings in the catalog.")
    chapters: list[tuple[int, str]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            start_ms = int(row["start_ms"])
            title = str(row["title"]).strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise ResearchError("The online chapter list contains an invalid start time or title.") from exc
        if start_ms < 0 or not title:
            raise ResearchError("The online chapter list contains an invalid start time or blank title.")
        chapters.append((start_ms, title))
    chapters.sort(key=lambda item: item[0])
    if not chapters or chapters[0][0] != 0:
        raise ResearchError("The online chapter list does not begin at the start of the recording.")
    if any(a[0] >= b[0] for a, b in zip(chapters, chapters[1:])):
        raise ResearchError("The online chapter list contains duplicate or out-of-order start times.")
    return chapters

