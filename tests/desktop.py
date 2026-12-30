#!/usr/bin/env python3
"""Connect twice to a real, isolated Wayland compositor as a fresh user."""

import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from smoke import check, stop


def wait_for(predicate, message, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = predicate()
        if found:
            return found
        time.sleep(0.25)
    raise RuntimeError(message)


def main():
    check(os.geteuid() != 0, "Use an unprivileged account")
    home = Path.home()
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    check((runtime / os.environ["WAYLAND_DISPLAY"]).is_socket(), "Weston did not start")
    os.environ.update(
        TERN_DAEMON_SOCKET=str(home / "gui.sock"),
        TERN_CONFIG_DIR=str(home / ".config/tern"),
        SHELL="/bin/bash",
        LIBGL_ALWAYS_SOFTWARE="1",
    )
    binary = "/usr/bin/tern"

    def cli(*args):
        return subprocess.check_output([binary, *args], cwd=home, text=True, timeout=20)

    def window(log, *args):
        with log.open("wb") as output:
            proc = subprocess.Popen(
                [binary, *args],
                cwd=home,
                stdout=output,
                stderr=subprocess.STDOUT,
                env=dict(os.environ, WAYLAND_DEBUG="client"),
            )

        def frame():
            check(proc.poll() is None, "Window closed before drawing")
            data = log.read_bytes()
            return (
                b'set_app_id("so.stencil.tern")' in data
                and re.search(
                    rb"wl_surface[#@]\d+\.attach\(wl_buffer.*?wl_surface[#@]\d+\.commit\(",
                    data,
                    flags=re.DOTALL,
                )
                and b".done(" in data
            )

        try:
            wait_for(frame, "No buffer attached and committed to a Wayland surface")
            return proc
        except Exception:
            stop(proc)
            raise

    def blocks():
        return [
            str(b["id"])
            for s in json.loads(cli("ls", "--json"))["sessions"]
            for t in s["tabs"]
            for b in t["blocks"]
            if b.get("live")
        ]

    def ask(label):
        cli("send", block, "text", f'printf "{label}-%s\\\\n" "$$"')
        cli("send", block, "keys", "Enter")
        return wait_for(
            lambda: re.search(rf"^{label}-([0-9]+)$", cli("capture", block), re.MULTILINE),
            "Graphical shell did not answer",
            timeout=25,
        )[1]

    gui = None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            gui = window(Path(tmp) / "first", "-e", "/bin/bash", "--norc", "--noprofile")
            block = wait_for(blocks, "No graphical terminal block")[0]
            pid = ask("wayland")
            stop(gui)
            check(block in blocks(), "Daemon lost the shell when the window detached")
            gui = window(Path(tmp) / "second")
            check(
                block in blocks() and ask("reattached") == pid, "Graphical reattach changed the shell"
            )
            for where in (".local/bin/tern", ".local/share/applications/so.stencil.tern*.desktop"):
                check(not list(home.glob(where)), "Unexpected local desktop integration")
            print("Wayland frame, shell command and graphical reattach to the same PID passed")
    finally:
        if gui is not None:
            stop(gui)
        if (home / "gui.sock").is_socket():
            cli("daemon", "stop", "--socket", str(home / "gui.sock"))


if __name__ == "__main__":
    main()
