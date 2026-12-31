#!/usr/bin/env python3
"""Verification common to discovery, source preparation and offline RPM builds."""

import argparse
import base64
import hashlib
import io
import re
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path, PurePosixPath

REPO = "stencil-hq/tern"
KEY_DIGEST = "180505705a13dba0720635eca51042e9c266734d6a060a3b36732fb2d5e97ad2"
CONTEXT = b"stencil.build-manifest.v1\n"
VERSION = r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"
ROOT = Path(__file__).resolve().parents[1]
SHA256 = r"[0-9a-f]{64}"
SHA1 = r"[0-9a-f]{40}"
ARCHES = ("x86_64", "aarch64")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def field(text, key):
    matches = re.findall(rf"^{re.escape(key)}[ \t]+(\S+)[ \t]*$", text, re.MULTILINE)
    require(len(matches) == 1, f"Expected one literal {key} field")
    return matches[0]


def pins(spec):
    text = Path(spec).read_text()
    require(field(text, "Name:") == "tern", "Wrong spec")
    version, release = field(text, "Version:"), field(text, "Release:")
    require(re.fullmatch(VERSION, version), "Invalid RPM version")
    require(re.fullmatch(r"[1-9][0-9]*%\{\?dist\}", release), "Invalid RPM release")
    data = {"version": version, "release": release.split("%")[0]}
    for key, pattern in (
        ("upstream_commit", SHA1),
        ("upstream_sha256", SHA256),
        ("linux_sha256", SHA256),
        ("rust_date", r"20\d\d-\d\d-\d\d"),
    ):
        data[key] = field(text, "%global " + key)
        require(re.fullmatch(pattern, data[key]), f"Invalid {key}")
    return data


def check_key(key):
    match = re.fullmatch(
        rb"-----BEGIN PUBLIC KEY-----\n([A-Za-z0-9+/=\n]+)\n-----END PUBLIC KEY-----\n?", key
    )
    require(match, "Expected one SPKI key")
    der = base64.b64decode(match[1].replace(b"\n", b""), validate=True)
    require(hashlib.sha256(der).hexdigest() == KEY_DIGEST, "Unreviewed signing key")


def parse_manifest(raw, version, commit):
    require(re.fullmatch(VERSION, version) and re.fullmatch(SHA1, commit), "Invalid identity")
    require(0 < len(raw) <= 65536 and raw.endswith(b"\n"), "Invalid manifest size or termination")
    lines = raw.decode("ascii").split("\n")[:-1]
    require(
        lines[:4]
        == ["product tern", f"version {version}", "channel stable", f"source {REPO}@{commit}"],
        "Signed Tern release identity mismatch",
    )
    files, trees = set(), set()
    for line in lines[4:]:
        row = line.split(" ")
        require(len(row) in (3, 5) and re.fullmatch(SHA256, row[1]), "Malformed digest or field count")
        if row[0] == "file" and len(row) == 5:
            _, _, size, target, name = row
            require(re.fullmatch(r"[1-9][0-9]{0,18}", size), "Invalid file size")
            require(
                re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*", name) and name not in files,
                "Invalid or duplicate file",
            )
            files.add(name)
        elif row[0] == "tree" and len(row) == 3:
            target = row[2]
            require(target not in trees, "Duplicate tree")
            trees.add(target)
        else:
            raise ValueError("Malformed or unknown manifest record")
        require(re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", target), "Invalid target")
    require(files, "Empty release inventory")


def verify_manifest(directory, version, commit, key=ROOT / "stencil-release.pem"):
    check_key(key.read_bytes())
    raw = (directory / "manifest.txt").read_bytes()
    signature = directory / "manifest.txt.sig"
    require(
        0 < len(raw) <= 65536 and signature.stat().st_size == 384, "Wrong manifest/signature length"
    )
    result = subprocess.run(
        ["openssl", "dgst", "-sha256", "-verify", str(key), "-signature", str(signature)],
        input=CONTEXT + raw,
        capture_output=True,
        check=False,
    )
    require(result.returncode == 0, "Invalid Stencil release signature")
    parse_manifest(raw, version, commit)


def download(url, destination, expected=None):
    """Use the exact URL for both initial pinning and later source checks."""
    dest = Path(destination)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        pending = Path(temp) / "download"
        subprocess.run(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--location",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "--max-redirs",
                "3",
                "--connect-timeout",
                "30",
                "--max-time",
                "600",
                "--retry",
                "3",
                "--output",
                str(pending),
                url,
            ],
            check=True,
        )
        if expected is not None:
            require(digest(pending) == expected, f"Digest mismatch for {dest.name}")
        pending.replace(dest)


def upstream_key_checks(files):
    for name in ("install.sh", "app/tern/src/signed.rs"):
        source = files[name]
        if name == "app/tern/src/signed.rs":
            source = source.split(b"pub(crate) const KEYS:", 1)[-1].split(b"];", 1)[0]
        keys = re.findall(
            rb"-----BEGIN PUBLIC KEY-----\n.*?\n-----END PUBLIC KEY-----", source, re.DOTALL
        )
        require(len(keys) == 1, f"Review key set in {name}")
        check_key(keys[0])
        require(b"stencil.build-manifest.v1\\n" in files[name], f"Review signing context in {name}")


def replace_icon(relative, notice):
    # Tern 1.0.8 adds a monochrome derivative of the unlisted GitLab Duo
    # artwork. Keep the same generic replacement for the two spellings.
    if relative == "app/tern-icons/svg/gitlab.svg":
        return True
    if not re.fullmatch(r"app/tern-icons/svg/provider-[^/]+\.svg", relative):
        return False
    return b"| `" + PurePosixPath(relative).name.encode() + b"` |" not in notice


def prepare_archive(source, commit, dest, expected):
    """Hash the original, then emit a deterministic source tar without unlicensed brand artwork."""
    require(digest(source) == expected, "Upstream archive digest mismatch")
    prefix = "tern-" + commit
    required = {
        "install.sh",
        "app/tern/src/signed.rs",
        "Cargo.lock",
        "Cargo.toml",
        "rust-toolchain.toml",
        "tools/build/package-tern.sh",
        "LICENSE",
        "THIRD-PARTY-NOTICES.txt",
        "app/tern-icons/NOTICE.md",
        "app/tern/Cargo.toml",
    }
    inputs, seen = {}, set()
    with (
        tarfile.open(source, "r:gz") as original,
        tarfile.open(dest, "w", format=tarfile.GNU_FORMAT) as clean,
    ):
        for entry in original:
            name = entry.name
            require(
                name not in seen
                and (name == prefix or name.startswith(prefix + "/"))
                and ".." not in PurePosixPath(name).parts,
                "Unsafe or duplicate archive member",
            )
            seen.add(name)
            relative = name.removeprefix(prefix + "/")
            require(entry.isdir() or entry.isfile() or entry.issym(), "Unsupported archive member")
            if entry.issym():
                require(
                    relative == "app/tern/goldens/fixtures/complete-zsh/tern-complete"
                    and entry.linkname == "../../../../term/shell/zsh/tern-complete",
                    "Review new symbolic link",
                )
            data = original.extractfile(entry) if entry.isfile() else None
            if relative in required:
                require(data and entry.size < 16 * 1024 * 1024, f"Invalid {relative}")
                inputs[relative] = data.read()
                data = io.BytesIO(inputs[relative])
            if replace_icon(relative, inputs.get("app/tern-icons/NOTICE.md", b"")):
                icon = (ROOT / "packaging/provider.svg").read_bytes()
                data, entry.size = io.BytesIO(icon), len(icon)
            entry.uid = entry.gid = entry.mtime = 0
            entry.uname = entry.gname = ""
            entry.pax_headers.clear()
            clean.addfile(entry, data)
    require(set(inputs) == required, f"Missing source inputs: {sorted(required - inputs.keys())}")
    upstream_key_checks(inputs)
    require(
        tomllib.loads(inputs["app/tern/Cargo.toml"].decode())["package"]["name"] == "tern",
        "Wrong Cargo project",
    )
    channel = tomllib.loads(inputs["rust-toolchain.toml"].decode())["toolchain"]["channel"]
    require(re.fullmatch(r"nightly-20\d\d-\d\d-\d\d", channel), "Review Rust toolchain")
    build = inputs["tools/build/package-tern.sh"]
    for token in (
        b"--no-default-features",
        b"--features tern/luau-jit,tern/devtools",
        b"--profile ci --locked",
    ):
        require(token in build, "Upstream Linux release options changed")
    return channel.removeprefix("nightly-")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("commit")
    args = parser.parse_args()
    verify_manifest(ROOT / "verification", args.version, args.commit)
    print(f"Verified signed Tern {args.version} manifest at {args.commit}")


if __name__ == "__main__":
    main()
