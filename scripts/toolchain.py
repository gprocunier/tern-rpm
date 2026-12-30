#!/usr/bin/env python3
"""Select only official rustc, std and cargo for the two GNU/Linux targets."""

import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from trust import ARCHES, ROOT, SHA256, digest, download, require

FINGERPRINT = "108F66205EAEB0AAA8DD5E1C85AB96E6FA1BE5FE"
METADATA = "channel-rust-nightly.toml"
COMPONENTS = ("cargo", "rustc", "rust-std")


def authenticate(path, signature):
    with tempfile.TemporaryDirectory() as home:
        command = ["gpg", "--no-options", "--batch", "--homedir", home, "--no-auto-key-retrieve"]
        subprocess.run(
            command + ["--import", ROOT / "verification/rust-key.asc"], capture_output=True, check=True
        )
        result = subprocess.run(
            command + ["--status-fd", "1", "--verify", signature, path],
            capture_output=True,
            text=True,
            check=False,
        )
        valid = [
            line.split() for line in result.stdout.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")
        ]
        require(
            result.returncode == 0 and len(valid) == 1 and valid[0][-1] == FINGERPRINT,
            "Rust distribution signature or primary key mismatch",
        )


def verify(date, directory, refresh=False):
    require(re.fullmatch(r"20\d\d-\d\d-\d\d", date), "Invalid toolchain date")
    base = f"https://static.rust-lang.org/dist/{date}/"
    manifest = directory / METADATA
    signature = directory / (METADATA + ".asc")
    download(base + METADATA, manifest)
    download(base + METADATA + ".asc", signature)
    authenticate(manifest, signature)
    data = tomllib.loads(manifest.read_text())
    require(data["date"] == date and data["manifest-version"] == "2", "Rust channel mismatch")
    checksums = {}
    for arch in ARCHES:
        target = arch + "-unknown-linux-gnu"
        for pkg in COMPONENTS:
            filename = f"{pkg}-nightly-{target}.tar.xz"
            item = data["pkg"][pkg]["target"][target]
            require(
                item["available"]
                and item["xz_url"] == base + filename
                and re.fullmatch(SHA256, item["xz_hash"]),
                f"Unexpected Rust component {filename}",
            )
            checksums[filename] = item["xz_hash"]
    material = {
        METADATA + ".asc": signature.read_bytes(),
        "channel.sha256": f"{digest(manifest)}  {METADATA}\n".encode(),
        "toolchain.sha256": "".join(f"{sha}  {name}\n" for name, sha in checksums.items()).encode(),
    }
    for name, data in material.items():
        pin = ROOT / "verification" / name
        if refresh:
            pin.write_bytes(data)
        else:
            require(pin.read_bytes() == data, f"Changed Rust distribution metadata {name}")
    return base, checksums


def fetch(date, directory):
    base, checksums = verify(date, directory)
    for name, expected in checksums.items():
        download(base + name, directory / name, expected)
        print(f"Verified {name}", flush=True)


if __name__ == "__main__":
    fetch(sys.argv[1], Path(sys.argv[2]))
