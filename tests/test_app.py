"""Packed songs and the desktop app that plays them (not its window)."""

import json
import zipfile

import pytest

from singfit import app
from singfit.config import Config
from singfit.errors import SingfitError
from singfit.karaoke.load import load_payloads, pack_songs
from singfit.songs.midi import write_midi
from singfit.songs.model import Note

NOTES = [Note(start_s=1 + i / 2, dur_s=0.4, pitch=60 + i) for i in range(8)]


def measure(voice, notes):
    n = len(notes)
    return {
        "onsets": [x.start_s for x in notes],
        "others": [],
        "levels": [-20.0] * n,
        "tune": [0.25] * n,
        "voiced": [0.9] * n,
        "curve": None,
    }


@pytest.fixture
def packed(tmp_path):
    made = tmp_path / "generated"
    made.mkdir()
    name = "Cancio\u0301n"  # as macOS may spell it
    write_midi(made / f"{name}.mid", [("Vocal", NOTES)])
    (made / f"{name}.lrc").write_text("[00:01.00]la la\n", encoding="utf-8")
    for part in ("instrumental", "vocals", "voices", "lead"):
        (made / f"{name}.{part}.m4a").write_bytes(part.encode())
    out = tmp_path / "dist" / "songs.zip"
    assert pack_songs([made / f"{name}.mid"], out, Config(), measure) == 1
    return out


def test_pack_leaves_the_voices_out(packed):
    with zipfile.ZipFile(packed) as z:
        ends = {n.removeprefix("Canci\u00f3n") for n in z.namelist()}
    assert ends == {".mid", ".lrc", ".instrumental.m4a", ".targets.json"}
    assert [p.name for p in packed.parent.iterdir()] == ["songs.zip"]


def test_packed_song_is_graded_as_the_prepared_one(packed, tmp_path):
    folder = tmp_path / "Singfit"
    with zipfile.ZipFile(packed) as z:
        z.extractall(folder)
    (song,), audio = load_payloads(list(folder.glob("*.mid")), Config())
    assert song["tune"] == [0.25] * 8 and song["voiced"] == [0.9] * 8
    assert song["lines"]
    assert song["audio"] == "/audio/0" and audio[0].read_bytes() == b"instrumental"
    app.check(folder)


def test_damaged_targets_only_cost_the_measurements(packed, tmp_path):
    folder = tmp_path / "Singfit"
    with zipfile.ZipFile(packed) as z:
        z.extractall(folder)
    next(folder.glob("*.targets.json")).write_text(json.dumps({"tune": []}))
    (song,), _ = load_payloads(list(folder.glob("*.mid")), Config())
    assert song["tune"] is None


def test_app_without_songs(tmp_path):
    server, said = app.start(tmp_path, 0)
    assert server is None and "No songs yet" in said
    with pytest.raises(SingfitError):
        app.check(tmp_path)
