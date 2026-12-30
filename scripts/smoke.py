#!/usr/bin/env python3
"""Exercise a real PTY, detach the observing client and resume the same shell."""

import argparse
import json
import mmap
import os
import re
import struct
import subprocess
import tempfile
import time
from pathlib import Path


def check(value, reason):
    if not value:
        raise RuntimeError(reason)


def identity(binary, version, commit, arch):
    with binary.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as elf:
        check(elf[:6] == b"\x7fELF\x02\x01", "Not a little-endian ELF64")
        check(
            struct.unpack_from("<H", elf, 18)[0] == {"aarch64": 183, "x86_64": 62}[arch],
            "Wrong ELF machine",
        )
        check(len(commit) == 40 and elf.find(commit.encode()) != -1, "Missing full upstream commit")
    expected = f"tern {version} ({commit[:7]})"
    actual = subprocess.check_output([binary, "--version"], text=True, timeout=15).strip()
    check(actual == expected, f"Expected {expected}, observed {actual}")
    print(f"{actual} ELF {arch} full commit {commit}", flush=True)


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def exercise(binary, root):
    sock = root / "test.sock"
    cfg = root / "settings"
    env = {
        "HOME": str(root),
        "PATH": "/usr/bin:/bin",
        "SHELL": "/bin/bash",
        "LANG": "C.UTF-8",
        "XDG_RUNTIME_DIR": str(root),
        "TERN_DAEMON_SOCKET": str(sock),
        "TERN_CONFIG_DIR": str(cfg),
    }
    for key in ("USER", "LOGNAME"):
        if key in os.environ:
            env[key] = os.environ[key]

    def run(*args):
        return subprocess.check_output([binary, *args], text=True, env=env, cwd=root, timeout=20)

    def watch():
        proc = subprocess.Popen([binary, "events"], env=env, cwd=root, stdout=subprocess.DEVNULL)
        time.sleep(0.3)
        check(proc.poll() is None, "Failed to connect an event observer")
        return proc

    def send(text):
        run("send", block, "text", text)
        run("send", block, "keys", "Enter")

    def capture(pattern):
        for _ in range(75):
            result = re.search(pattern, run("capture", block), re.MULTILINE)
            if result:
                return result
            time.sleep(0.2)
        raise RuntimeError("PTY failed to return expected output")

    blocked = subprocess.run(
        [binary, "register"], text=True, cwd=root, env=env, capture_output=True, timeout=15, check=False
    )
    check(
        blocked.returncode != 0 and "managed by RPM" in blocked.stderr + blocked.stdout,
        "Local registration was not blocked",
    )
    daemon = subprocess.Popen([binary, "daemon", "--socket", sock], env=env, cwd=root)
    observer = None
    try:
        for _ in range(100):
            if sock.is_socket():
                break
            check(daemon.poll() is None, "Daemon exited during startup")
            time.sleep(0.1)
        check(sock.is_socket(), "Daemon socket missing")
        block = str(
            json.loads(
                run("new", "session", "rpm", "--json", "--", "/bin/bash", "--norc", "--noprofile")
            )["block"]
        )
        observer = watch()
        send('value=$((6*7)); printf "first-%s-%s\\n" "$value" "$$"')
        pid = capture(r"^first-42-([0-9]+)$")[1]
        stop(observer)
        time.sleep(0.25)
        observer = watch()
        sessions = json.loads(run("ls", "--json"))["sessions"]
        check(any(s["name"] == "rpm" for s in sessions), "Session lost at detach")
        send('printf "resumed-%s-%s\\n" "$((value+1))" "$$"')
        capture(rf"^resumed-43-{pid}$")
        check(not (root / ".local/bin/tern").exists(), "Created a user-local executable")
        check(
            not list((root / ".local/share/applications").glob("*tern*.desktop")),
            "Created user desktop files",
        )
        print("PTY output, client detach, reconnect, same PID and shell state passed", flush=True)
    finally:
        if observer is not None:
            stop(observer)
        try:
            if sock.is_socket():
                run("daemon", "stop", "--socket", str(sock))
                daemon.wait(timeout=10)
        finally:
            stop(daemon)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("version")
    parser.add_argument("commit")
    parser.add_argument("arch", choices=("x86_64", "aarch64"))
    args = parser.parse_args()
    check(os.geteuid() != 0, "Run as an unprivileged test user")
    binary = args.binary.resolve(strict=True)
    identity(binary, args.version, args.commit, args.arch)
    with tempfile.TemporaryDirectory(prefix="tern-", dir="/tmp") as directory:
        exercise(binary, Path(directory))


if __name__ == "__main__":
    main()
