"""Build the desktop app for the system this runs on, into dist/, and check that it works.

macOS: dist/Singfit-<version>-<arch>.dmg. Windows: dist/Singfit-<version>.exe. PyInstaller
cannot build for another system; `make windows` runs this on a Windows machine at GitHub.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import PyInstaller.__main__

from singfit import __version__
from singfit.songs.midi import write_midi
from singfit.songs.model import Note

ROOT = Path(__file__).resolve().parent.parent
DIST, BUILD = ROOT / "dist", ROOT / "build"
MAC = sys.platform == "darwin"
# Only used to prepare and measure songs, which the app does not do.
LEFT_OUT = ("torch", "torchaudio", "transformers", "librosa", "numba", "scipy", "soundfile")


def build() -> Path:
    """Run PyInstaller; returns the program to start."""
    args = [str(ROOT / "packaging" / "launch.py"), "--name=Singfit", "--noconfirm", "--clean"]
    args += ["--windowed", "--onedir" if MAC else "--onefile", "--log-level=WARN"]
    args += [f"--distpath={DIST}", f"--workpath={BUILD}", f"--specpath={BUILD}"]
    args += ["--collect-data=singfit", "--collect-data=pretty_midi"]
    args += [f"--exclude-module={name}" for name in LEFT_OUT]
    if MAC:
        args.append("--osx-bundle-identifier=io.github.nicolasdue.singfit")
    PyInstaller.__main__.run(args)
    return DIST / "Singfit.app/Contents/MacOS/Singfit" if MAC else DIST / "Singfit.exe"


def check(program: Path) -> None:
    """Start the finished app on a small song: it must serve the whole page."""
    with tempfile.TemporaryDirectory() as folder:
        notes = [Note(start_s=1 + i / 2, dur_s=0.4, pitch=60 + i) for i in range(8)]
        write_midi(Path(folder) / "Scale.mid", [("Vocal", notes)])
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        subprocess.run([str(program), "--check", folder], check=True, timeout=180, env=env)


def dmg() -> Path:
    """The app and a shortcut to Applications, in a disk image."""
    out = DIST / f"Singfit-{__version__}-{platform.machine()}.dmg"
    with tempfile.TemporaryDirectory() as folder:
        shutil.copytree(DIST / "Singfit.app", Path(folder) / "Singfit.app", symlinks=True)
        (Path(folder) / "Applications").symlink_to("/Applications")
        cmd = ["hdiutil", "create", "-quiet", "-ov", "-volname", "Singfit", "-format", "UDZO"]
        subprocess.run([*cmd, "-srcfolder", folder, str(out)], check=True)
    return out


def main() -> None:
    if not MAC and sys.platform != "win32":
        sys.exit("the app is built on macOS or Windows")
    program = build()
    check(program)
    if MAC:
        out = dmg()
        shutil.rmtree(DIST / "Singfit", ignore_errors=True)  # the same app, not yet bundled
    else:
        out = program.replace(DIST / f"Singfit-{__version__}.exe")
    print(f"{out} ({out.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
