"""Load songs for the karaoke page, and pack prepared songs for the desktop app.

`singfit prepare` leaves the isolated voices next to each song, and the karaoke measures them.
That needs ffmpeg and the trained models, which the desktop app does not carry. A packed song
has the measurements in `Song.targets.json` instead, and no voices.
"""

from __future__ import annotations

import json
import unicodedata
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from ..config import Config
from ..errors import SongParseError
from ..songs.library import INSTRUMENTAL_SUFFIX, THEME_SUFFIX, VOCALS_SUFFIX
from ..songs.loader import load_song
from ..songs.model import Note, ParseOptions
from ..songs.theme import load_theme
from ..voice.profile import VoiceProfile
from .server import song_payload

TARGETS_SUFFIX = ".targets.json"
TARGETS = ("onsets", "others", "levels", "tune", "voiced", "curve")

Measure = Callable[[Path, Sequence[Note]], dict[str, Any]]


def beside(song: Path, suffix: str) -> Path | None:
    """The file made for a song with this suffix, if there is one."""
    p = song.with_name(song.stem + suffix)
    return p if p.is_file() else None


def packed_targets(song: Path) -> dict[str, Any]:
    """The measurements packed with a song; empty when there are none or they are unusable."""
    path = beside(song, TARGETS_SUFFIX)
    try:
        raw = json.loads(path.read_text(encoding="utf-8")) if path else {}
        return {name: raw[name] for name in TARGETS} if raw else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def load_payloads(
    paths: Sequence[Path],
    config: Config,
    profile: VoiceProfile | None = None,
    track: str | None = None,
    measure: Measure | None = None,
    on_song: Callable[[Path], None] = lambda path: None,
    on_skip: Callable[[SongParseError], None] = lambda error: None,
) -> tuple[list[dict[str, Any]], list[Path]]:
    """What the page needs for each song, in the order it lists them, and the audio to serve.

    `measure` works out the targets from a song's isolated voice; without it (the desktop app)
    only packed ones are used. `on_song` is called before each song, `on_skip` for each that
    cannot be read.
    """
    payloads: list[dict[str, Any]] = []
    audio_files: list[Path] = []
    for path in paths:
        on_song(path)
        try:
            song = load_song(path, ParseOptions(config=config.songs, track=track))
        except SongParseError as e:
            on_skip(e)
            continue
        voice = beside(path, VOCALS_SUFFIX)
        targets = measure(voice, song.notes) if measure and voice else packed_targets(path)
        data = song_payload(song, profile=profile, config=config, **targets)
        theme = load_theme(path.with_name(path.stem + THEME_SUFFIX))
        if theme is not None:
            data["theme"] = theme
        backing = beside(path, INSTRUMENTAL_SUFFIX)
        if backing is not None:
            data["audio"] = f"/audio/{len(audio_files)}"
            audio_files.append(backing)
        payloads.append(data)
    payloads.sort(key=lambda p: (not p.get("audio"), not p["lines"], p["title"].lower()))
    return payloads, audio_files


def pack_songs(
    paths: Sequence[Path],
    out: Path,
    config: Config,
    measure: Measure,
    on_song: Callable[[Path], None] = lambda path: None,
    on_skip: Callable[[SongParseError], None] = lambda error: None,
) -> int:
    """Write the songs to a zip with only what the karaoke plays; returns how many."""
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".part")
    count = 0
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for path in paths:
                on_song(path)
                try:
                    song = load_song(path, ParseOptions(config=config.songs))
                except SongParseError as e:
                    on_skip(e)
                    continue
                # One spelling of accented names, whatever the disk they come from uses.
                name = unicodedata.normalize("NFC", path.stem)
                z.write(path, name + path.suffix)
                for suffix in (".lrc", THEME_SUFFIX, INSTRUMENTAL_SUFFIX):
                    if (made := beside(path, suffix)) is not None:
                        z.write(made, name + suffix)
                voice = beside(path, VOCALS_SUFFIX)
                targets = measure(voice, song.notes) if voice else packed_targets(path)
                if targets:
                    z.writestr(name + TARGETS_SUFFIX, json.dumps(targets))
                count += 1
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)
    return count
