#!/usr/bin/env python3
"""Prepare the exact signed source reference. Never run upstream install.sh."""

import subprocess
import sys
from pathlib import Path

from trust import (
    REPO,
    ROOT,
    digest,
    download,
    pins,
    prepare_archive,
    require,
    verify_manifest,
)


def resolve(version):
    tag = "refs/tags/v" + version
    text = subprocess.check_output(
        [
            "git",
            "ls-remote",
            "--exit-code",
            "--tags",
            f"https://github.com/{REPO}.git",
            tag,
            tag + "^{}",
        ],
        text=True,
        timeout=90,
    )
    tags = {row.split("\t")[1]: row.split("\t")[0] for row in text.splitlines()}
    return tags.get(tag + "^{}", tags[tag])


def download_signed(version, commit, directory):
    base = f"https://build.stencil.so/web/tern/{version}/tern-build-manifest.txt"
    for suffix in ("", ".sig"):
        download(base + suffix, directory / ("manifest.txt" + suffix))
    verify_manifest(directory, version, commit)


def source_url(commit):
    return f"https://codeload.github.com/{REPO}/tar.gz/{commit}"


def prepare(spec, directory):
    data = pins(spec)
    version = data["version"]
    commit = data["upstream_commit"]
    require(resolve(version) == commit, "Upstream tag moved")
    verify_manifest(ROOT / "verification", version, commit)
    download_signed(version, commit, directory)
    for name in ("manifest.txt", "manifest.txt.sig"):
        require(
            digest(directory / name) == digest(ROOT / "verification" / name),
            f"Reissued {name} requires review",
        )
    archive = directory / "original.tar.gz"
    download(source_url(commit), archive, data["upstream_sha256"])
    clean = directory / f"tern-{commit}-linux.tar"
    date = prepare_archive(archive, commit, clean, data["upstream_sha256"])
    require(date == data["rust_date"], "Review Rust date")
    require(digest(clean) == data["linux_sha256"], "Cleaned tar digest changed")
    print(f"Verified upstream v{version}, source {commit} and distribution archive")
    (directory / "commit").write_text(commit + "\n")
    (directory / "date").write_text(date + "\n")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
