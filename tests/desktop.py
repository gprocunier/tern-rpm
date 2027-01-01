#!/usr/bin/env python3
"""Connect twice to a real, isolated Wayland compositor as a fresh user."""

import json
import os
import platform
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


def wait_for_daemon(window, socket):
    # A first frame can arrive before the process that owns the PTY is ready.
    def ready():
        check(window.poll() is None, "Graphical client exited before starting the daemon")
        return socket.is_socket()

    wait_for(ready, "Missing graphical session daemon")


def finish_session(window, socket, cli):
    # Unlike the deliberate first detach, close the second window via its
    # daemon. Two abrupt exits in a row engage Tern's crash-loop protection.
    cli("daemon", "stop", "--socket", str(socket))
    check(window.wait(timeout=30) == 0, "Tern did not exit cleanly")


def exercise_browser(cli, owner, directory):
    """Load a local page in a native browser block without network access."""
    page = directory / "browser.html"
    page.write_text(
        "<!doctype html><title>Loading</title><p>RPM browser test</p>"
        '<script>document.title = "Tern browser ready"</script>'
    )

    def browser(op, **fields):
        result = json.loads(cli("browser", json.dumps({"op": op, **fields}), "--timeout", "15"))
        check("ok" in result, f"Browser {op} failed: {result.get('error')}")
        return result["ok"]

    block = browser("open", owner=int(owner), url=page.as_uri(), show=False)["block"]

    def ready():
        state = browser("state", block=block)
        check(not state.get("error"), f"Browser load failed: {state.get('error')}")
        return not state["loading"] and state["title"] == "Tern browser ready"

    try:
        wait_for(ready, "Embedded browser did not run the local page's script", timeout=30)
    finally:
        browser("close", block=block)
    print("Embedded browser loaded local HTML and executed JavaScript")


def check_external_links(cli, owner):
    # A docked HTTP(S) request follows the link preference. In external mode
    # Tern tells the caller to use the desktop browser before loading the URL.
    request = dict(op="open", owner=int(owner), url="https://example.invalid/", how="beside")
    try:
        cli("browser", json.dumps(request), "--timeout", "15")
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1 or not exc.stdout:
            raise
        error = json.loads(exc.stdout)["error"]
        check(
            error["kind"] == "unsupported" and "default browser" in error["message"],
            f"Unexpected browser error: {error}",
        )
    else:
        raise RuntimeError("EL 10 attempted to open an embedded browser by default")
    print("EL 10 directs web links to the default browser")


def main():
    # A deliberate "daemon stop" leaves a .held marker beside its socket.
    # Keep the user's home across upgrades and isolate each compositor's
    # session so the next launch respects that shutdown.
    with tempfile.TemporaryDirectory(prefix="tern-gui-") as folder:
        exercise_window(Path(folder) / "gui.sock")


def exercise_window(socket):
    check(os.geteuid() != 0, "Use an unprivileged account")
    home = Path.home()
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    check((runtime / os.environ["WAYLAND_DISPLAY"]).is_socket(), "Missing Wayland socket")
    os.environ.update(
        TERN_DAEMON_SOCKET=str(socket),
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
            wait_for_daemon(gui, socket)
            block = wait_for(blocks, "No graphical terminal block")[0]
            pid = ask("wayland")
            stop(gui)
            check(block in blocks(), "Daemon lost the shell when the window detached")
            gui = window(Path(tmp) / "second")
            check(
                block in blocks() and ask("reattached") == pid, "Graphical reattach changed the shell"
            )
            if platform.freedesktop_os_release()["ID"] == "fedora":
                exercise_browser(cli, block, Path(tmp))
            else:
                check_external_links(cli, block)
            for where in (".local/bin/tern", ".local/share/applications/so.stencil.tern*.desktop"):
                check(not list(home.glob(where)), "Unexpected local desktop integration")
            finish_session(gui, socket, cli)
            print("Wayland frame, shell command and graphical reattach to the same PID passed")
    finally:
        if gui is not None:
            stop(gui)
        if socket.is_socket():
            cli("daemon", "stop", "--socket", str(socket))


if __name__ == "__main__":
    main()
