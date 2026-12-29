"""The desktop app: a small window that serves the karaoke and opens it in the browser.

It plays songs that are already prepared (`make pack`), from the `Singfit` folder in the user's
Music folder. A `voice.json` and a `singfit.toml` put there are used too. Preparing songs needs
several GB of models and stays with the command line.
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

from .config import Config
from .errors import SingfitError
from .karaoke.delay import DEFAULT_STORE
from .karaoke.history import DEFAULT_STORE as SCORES
from .karaoke.history import FLAGS_STORE
from .karaoke.load import load_payloads
from .karaoke.server import VENDOR, build_page, make_server
from .songs.loader import discover_songs
from .voice.profile import VoiceProfile

PORT = 5010  # fixed, so the browser remembers the microphone permission
FOLDER = Path.home() / "Music" / "Singfit"
PAGE_MARK = b"<title>singfit karaoke</title>"


def url_of(port: int) -> str:
    return f"http://127.0.0.1:{port}/"


def already_running(port: int = PORT) -> bool:
    """Whether a karaoke is being served there. (On Windows a second server could take the same
    port without an error, so this is asked before serving.)"""
    try:
        with urllib.request.urlopen(url_of(port), timeout=2) as reply:
            return PAGE_MARK in reply.read(2000)
    except (OSError, ValueError):
        return False


def start(folder: Path, port: int = PORT) -> tuple[ThreadingHTTPServer | None, str]:
    """Serve the songs of a folder: (the running server, or None without songs; what to say)."""
    settings, voice = folder / "singfit.toml", folder / "voice.json"
    config = Config.load(settings if settings.is_file() else None)
    profile = VoiceProfile.load(voice) if voice.is_file() else None
    skipped: list[str] = []
    payloads, audio = load_payloads(
        discover_songs([folder]), config, profile, on_skip=lambda e: skipped.append(str(e))
    )
    note = f" {len(skipped)} could not be read." if skipped else ""
    if not payloads:
        return None, f"No songs yet. Unzip your songs into the songs folder, then Reload.{note}"
    page = build_page(payloads)
    try:
        server = make_server(page, port, audio, DEFAULT_STORE, SCORES, FLAGS_STORE)
    except OSError:  # another program has the port
        server = make_server(page, 0, audio, DEFAULT_STORE, SCORES, FLAGS_STORE)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"{len(payloads)} songs ready. Use headphones.{note}"


def stop(server: ThreadingHTTPServer | None) -> None:
    if server is not None:
        server.shutdown()
        server.server_close()


def show_folder(folder: Path) -> None:
    if sys.platform == "win32":
        os.startfile(folder)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])


def check(folder: Path) -> None:
    """Serve a folder once and fetch everything the page loads; raises if anything is missing."""
    import tkinter

    tkinter.Tcl()  # the window toolkit is in the build
    server, said = start(folder, 0)
    if server is None:
        raise SingfitError(said)
    try:
        url = url_of(server.server_address[1])
        for path in ("", "delay", "scores", *(f"vendor/{v}" for v in VENDOR)):
            with urllib.request.urlopen(url + path, timeout=30) as reply:
                body = reply.read()
            if not path and PAGE_MARK not in body:
                raise SingfitError("the page is not the karaoke")
    finally:
        stop(server)


def window() -> None:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("Singfit Karaoke")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=20)
    frame.pack()
    status = tk.StringVar()
    ttk.Label(frame, text="Singfit Karaoke", font=("", 18, "bold")).pack(pady=(0, 8))
    ttk.Label(frame, textvariable=status, wraplength=380, justify="center").pack(pady=(0, 14))
    row = ttk.Frame(frame)
    row.pack()

    server: ThreadingHTTPServer | None = None
    done: queue.Queue = queue.Queue()  # the window may only be touched from its own thread

    def open_page() -> None:
        if server is not None:
            webbrowser.open(url_of(server.server_address[1]))

    def work(old: ThreadingHTTPServer | None) -> None:
        try:
            stop(old)
            FOLDER.mkdir(parents=True, exist_ok=True)
            done.put(start(FOLDER))
        except Exception as e:  # shown in the window: there is no terminal
            done.put((None, f"Error: {e}"))

    def reload() -> None:
        nonlocal server
        old, server = server, None
        sing.state(["disabled"])
        again.state(["disabled"])
        status.set("Loading songs...")
        threading.Thread(target=work, args=(old,), daemon=True).start()
        root.after(100, wait)

    def wait() -> None:
        nonlocal server
        try:
            server, said = done.get_nowait()
        except queue.Empty:
            root.after(100, wait)
            return
        status.set(said)
        again.state(["!disabled"])
        if server is not None:
            sing.state(["!disabled"])
            open_page()

    sing = ttk.Button(row, text="Sing", command=open_page)
    folder = ttk.Button(row, text="Songs folder", command=lambda: show_folder(FOLDER))
    again = ttk.Button(row, text="Reload", command=reload)
    leave = ttk.Button(row, text="Quit", command=root.destroy)
    for button in (sing, folder, again, leave):
        button.pack(side="left", padx=4)
    reload()
    root.mainloop()


def main() -> None:
    if sys.argv[1:2] == ["--check"]:  # used by packaging/build.py on the finished app
        check(Path(sys.argv[2]))
        return
    if already_running():
        webbrowser.open(url_of(PORT))
        return
    window()


if __name__ == "__main__":
    main()
