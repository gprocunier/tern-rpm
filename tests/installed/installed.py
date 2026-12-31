#!/usr/bin/python3
"""Exercise installed Tern from an immutable parent build in a new EL root."""

import base64
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from smoke import check, exercise, identity, stop

HERE = Path(__file__).resolve().parent


def rpm(*args):
    return subprocess.check_output(["rpm", *args], text=True, timeout=60).strip()


def installed(proof, arch):
    distro = platform.freedesktop_os_release()
    check(distro["VERSION_ID"].split(".")[0] == "10", "Expected Enterprise Linux 10")
    family = {"rhel": "rhel-10", "centos": "centos-stream-10"}[distro["ID"]]
    target = family + "-" + arch
    entry = proof["packages"][target]
    print(f"Testing {target} from COPR build {entry['build']} as uid {os.getuid()}", flush=True)
    query = "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\n%{SHA256HEADER}\n%{RSAHEADER:base64}"
    nevra, header, signature = rpm("-q", "--qf", query, "tern").split("\n", 2)
    check(nevra == entry["nevra"], "Unexpected installed NEVRA")
    check(header == entry["header"], "Installed header differs from signed builder RPM")
    sig_digest = hashlib.sha256(base64.b64decode("".join(signature.split()), validate=True)).hexdigest()
    check(sig_digest == entry["signature"], "Wrong installed RPM signature")
    check(not rpm("-V", "tern"), "Installed package verification failed")
    names = rpm("-qa", "--qf", "%{NAME}\n").splitlines()
    check(
        not any(re.search("epel|^webkit|^wpe|^libwpe", n, re.IGNORECASE) for n in names),
        "Unexpected EPEL package or optional browser library",
    )
    for suffix in ("", ".url"):
        subprocess.run(
            ["desktop-file-validate", f"/usr/share/applications/so.stencil.tern{suffix}.desktop"],
            check=True,
        )
    print(f"Installed {nevra} matches preverified signed header {header}", flush=True)
    print("RPM file verification and desktop checks passed without EPEL or WebKit", flush=True)
    binary = Path("/usr/bin/tern")
    identity(binary, proof["version"], proof["commit"], arch)
    return binary


def graphical():
    name = os.environ["WAYLAND_DISPLAY"]
    socket = Path(os.environ["XDG_RUNTIME_DIR"]) / name
    compositor = subprocess.Popen(
        [
            "mutter",
            "--wayland",
            "--headless",
            "--no-x11",
            "--virtual-monitor=1360x856",
            "--wayland-display=" + name,
        ],
        cwd=Path.home(),
    )
    try:
        for _ in range(200):
            if socket.is_socket():
                break
            check(compositor.poll() is None, "Headless Mutter exited")
            time.sleep(0.1)
        check(socket.is_socket(), "Missing isolated Mutter socket")
        subprocess.run([sys.executable, "-B", HERE / "desktop.py"], check=True, timeout=180)
    finally:
        stop(compositor)


def main():
    check(os.geteuid() != 0, "Run as an unprivileged user in a fresh test root")
    if len(sys.argv) == 2 and sys.argv[1] == "--compositor":
        graphical()
        return
    proof = json.loads((HERE / "proof.json").read_text())
    binary = installed(proof, platform.machine())
    subprocess.run([HERE / "runtime-libs"], check=True, timeout=30)
    with tempfile.TemporaryDirectory(prefix="tern-pty-", dir="/tmp") as directory:
        exercise(binary, Path(directory))
    with tempfile.TemporaryDirectory(prefix="tern-gui-", dir="/tmp") as home:
        env = dict(
            HOME=home,
            XDG_RUNTIME_DIR=home,
            WAYLAND_DISPLAY="tern-display",
            LIBGL_ALWAYS_SOFTWARE="1",
            GSETTINGS_BACKEND="memory",
            PATH="/usr/bin:/bin",
            LANG="C.UTF-8",
            SHELL="/bin/bash",
        )
        subprocess.run(
            ["dbus-run-session", "--", sys.executable, "-B", HERE / "installed.py", "--compositor"],
            check=True,
            env=env,
            cwd=home,
            timeout=240,
        )
    check(not rpm("-V", "tern"), "Installed package changed after launch")
    print("Installed Tern passed native CLI and Mutter tests", flush=True)


if __name__ == "__main__":
    main()
