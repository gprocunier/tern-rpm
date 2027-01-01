#!/usr/bin/env python3
"""Read-only discovery and deterministic publication of the tested RPM tree."""

import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import toolchain
from source import download_signed, source_url
from trust import (
    REPO,
    ROOT,
    SHA1,
    SHA256,
    VERSION,
    digest,
    download,
    pins,
    prepare_archive,
    require,
    verify_manifest,
)

SPEC = Path("tern.spec")
BOT = "41898282+github-actions[bot]@users.noreply.github.com"
MATERIAL = (
    "manifest.txt",
    "manifest.txt.sig",
    "toolchain.sha256",
    "channel.sha256",
    "channel-rust-nightly.toml.asc",
)
ALLOWED = [str(SPEC), *("verification/" + name for name in MATERIAL)]
# Editing verification infrastructure and documentation cannot change an RPM.
BUILD_PATHS = [
    "tern.spec",
    ".copr",
    "packaging",
    "rpm-ownership.patch",
    "el10-browser.patch",
    "LICENSE",
    "stencil-release.pem",
    "verification",
    "scripts/make-srpm.sh",
    "scripts/build-env.sh",
    "scripts/linux-inputs.py",
    "scripts/source.py",
    "scripts/toolchain.py",
    "scripts/trust.py",
    "scripts/unpack-rust.sh",
    "scripts/policy.py",
    "scripts/smoke.py",
]


def git(*args):
    return subprocess.check_output(["git", *args], text=True, timeout=120).strip()


def github(path):
    return json.loads(
        subprocess.check_output(["gh", "api", "--hostname", "github.com", path], timeout=90)
    )


def version_key(version):
    require(re.fullmatch(VERSION, version), "Invalid numeric version")
    return tuple(map(int, version.split(".")))


def stable(releases):
    versions = [
        r["tag_name"][1:]
        for r in releases
        if r.get("draft") is False
        and r.get("prerelease") is False
        and re.fullmatch("v" + VERSION, r["tag_name"])
    ]
    require(versions, "No published stable vMAJOR.MINOR.PATCH release")
    return max(versions, key=version_key)


def latest():
    # The latest endpoint can be an SDK. Compare every stable Tern version.
    entries = []
    page = 1
    while True:
        batch = github(f"repos/{REPO}/releases?per_page=100&page={page}")
        entries.extend(batch)
        if len(batch) < 100:
            return stable(entries)
        page += 1


def resolve(version):
    commit = github(f"repos/{REPO}/commits/refs/tags/v{version}")["sha"]
    require(re.fullmatch(SHA1, commit), "Invalid upstream commit")
    return commit


def revision(old, version, commit):
    require(version_key(version) >= version_key(old["version"]), "Refusing downgrade")
    require(re.fullmatch(SHA1, commit), "Invalid upstream commit")
    if version == old["version"]:
        require(commit == old["upstream_commit"], "Upstream tag moved")
        return old["release"]
    return "1"


def rewrite(text, data, day):
    date = datetime.strptime(day, "%Y-%m-%d").strftime("%a %b %d %Y")
    require(data["release"] == "1", "New upstream versions must reset Release")
    for key, value in {
        "Version:": data["version"],
        "Release:": "1%{?dist}",
        **{
            "%global " + k: data[k]
            for k in ("upstream_commit", "upstream_sha256", "linux_sha256", "rust_date")
        },
    }.items():
        text, count = re.subn(
            rf"^({re.escape(key)}[ \t]+)\S+[ \t]*$", rf"\g<1>{value}", text, flags=re.MULTILINE
        )
        require(count == 1, f"Expected one {key}")
    require(text.count("\n%changelog\n") == 1, "Expected one changelog")
    version = data["version"]
    entry = f"* {date} GitHub Actions <{BOT}> - {version}-1\n- Update to v{version}\n"
    return text.replace("\n%changelog\n", f"\n%changelog\n{entry}\n")


def tag_for(data, tags):
    version, release = data["version"], data["release"]
    tag = f"tern-{version}-{release}"
    prefix = f"tern-{version}"
    if tag not in tags and release == "1" and prefix in tags:
        tag = prefix
    for existing in tags:
        match = re.fullmatch(rf"tern-({VERSION})(?:-([1-9][0-9]*))?", existing)
        if match:
            previous = (version_key(match[1]), int(match[2] or "1"))
            require(previous <= (version_key(version), int(release)), "Packaging downgrade")
    return tag, tag not in tags


def verify_existing(tag):
    ref = f"refs/tags/{tag}"
    commit = git("rev-parse", ref + "^{commit}")
    require(
        not git("diff", "--name-only", ref, "--", *BUILD_PATHS),
        "An existing tag has different packaging. Bump Release and add a changelog entry.",
    )
    subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], check=True)
    return commit


def current_tag():
    """Resolve the installed release independently of a failed update attempt."""
    data = pins(SPEC)
    tag, missing = tag_for(data, set(git("tag", "--list", "tern-*").splitlines()))
    require(not missing, f"Unpublished packaging on main. Missing {tag}")
    verify_existing(tag)
    return tag


def export(**values):
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as stream:
            for name, value in values.items():
                require("\n" not in str(value) and "\r" not in str(value), "Bad job output")
                print(f"{name}={value}", file=stream)


def calculate(write=False):
    require(
        os.environ.get("UPSTREAM", REPO) == REPO
        and os.environ.get("UPSTREAM_MODE", "releases") == "releases"
        and os.environ.get("COPR_TRIGGER", "create") == "create",
        "Unexpected release policy",
    )
    require(
        list(Path(".").glob("*.spec")) == [SPEC] and not SPEC.is_symlink(), "One root spec required"
    )
    require(not git("status", "--porcelain", "--untracked-files=no"), "Start at a clean checkout")
    base = git("rev-parse", "HEAD")
    if os.getenv("GITHUB_ACTIONS"):
        require(
            os.environ["GITHUB_REPOSITORY"] == "gprocunier/tern-rpm"
            and os.environ["GITHUB_REF"] == "refs/heads/main"
            and base == os.environ["GITHUB_SHA"],
            "Run from the expected main commit",
        )
    old = pins(SPEC)
    verify_manifest(ROOT / "verification", old["version"], old["upstream_commit"])
    require(resolve(old["version"]) == old["upstream_commit"], "Pinned upstream tag moved")
    version = latest()
    commit = resolve(version)
    data = {"version": version, "release": revision(old, version, commit), "upstream_commit": commit}
    changed = version != old["version"]
    day = os.environ["TEST_DATE"] if write else datetime.now(UTC).date().isoformat()
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        download_signed(version, commit, temp)
        if write:
            # Consume only validated scalars and authenticated metadata. Never
            # extract source, invoke Cargo or run build/test scripts with write.
            for key in ("upstream_sha256", "linux_sha256", "rust_date"):
                data[key] = os.environ["TEST_" + key.upper()]
            require(
                re.fullmatch(SHA256, data["upstream_sha256"])
                and re.fullmatch(SHA256, data["linux_sha256"])
                and re.fullmatch(r"20\d\d-\d\d-\d\d", data["rust_date"]),
                "Invalid tested pins",
            )
        else:
            original = temp / "source.tar.gz"
            clean = temp / "linux.tar"
            download(source_url(commit), original, None if changed else old["upstream_sha256"])
            data["upstream_sha256"] = digest(original)
            data["rust_date"] = prepare_archive(original, commit, clean, data["upstream_sha256"])
            data["linux_sha256"] = digest(clean)
        for name in ("manifest.txt", "manifest.txt.sig"):
            downstream = ROOT / "verification" / name
            if changed:
                downstream.write_bytes((temp / name).read_bytes())
            else:
                require(digest(downstream) == digest(temp / name), "Reissued release material")
        if changed:
            if data["rust_date"] != old["rust_date"]:
                toolchain.verify(data["rust_date"], temp, refresh=True)
            SPEC.write_text(rewrite(SPEC.read_text(), data, day))
        require(pins(SPEC) == data, "Source, build method or toolchain pin drift")
    require(
        re.search(
            r"^\* .+ - " + re.escape(version + "-" + data["release"]) + "$",
            SPEC.read_text().split("\n%changelog\n", 1)[1].splitlines()[0],
        ),
        "Missing current changelog",
    )
    tags = set(git("tag", "--list", "tern-*").splitlines())
    tag, missing = tag_for(data, tags)
    if not missing:
        require(not changed, "A tag already exists for a different tree")
        verify_existing(tag)
    modified = set(git("diff", "--name-only").splitlines())
    require(modified <= set(ALLOWED) and changed == bool(modified), "Unexpected working tree")
    git("add", "--", *ALLOWED)
    tree = git("write-tree")
    maintenance = (
        os.getenv("GITHUB_EVENT_NAME") == "schedule"
        and time.time() - int(git("log", "-1", "--format=%ct")) > 45 * 86400
    )
    return dict(
        data,
        tag=tag,
        tree=tree,
        base=base,
        date=day,
        missing=str(missing).lower(),
        maintenance=str(maintenance).lower(),
    )


def publish():
    require(os.getenv("GITHUB_ACTIONS") == "true", "Use workflow_dispatch on main")
    plan = calculate(write=True)
    require(
        plan["tree"] == os.environ["TEST_TREE"]
        and plan["tag"] == os.environ["TEST_TAG"]
        and plan["base"] == os.environ["TEST_BASE"],
        "Tested candidate changed",
    )
    tag = plan["tag"]
    require(
        git("ls-remote", "origin", "refs/heads/main").split()[0] == plan["base"],
        "main advanced before publication",
    )
    identity = ["-c", "user.name=github-actions[bot]", "-c", "user.email=" + BOT]
    if plan["missing"] == "true":
        ref = "refs/tags/" + tag
        require(not git("ls-remote", "origin", ref), "Tag was already created")
        if plan["tree"] != git("rev-parse", "HEAD^{tree}"):
            git(*identity, "commit", "-m", "Package " + tag)
        require(git("rev-parse", "HEAD^{tree}") == plan["tree"], "Refusing untested tree")
        git("tag", tag)
        git("push", "--atomic", "origin", "HEAD:refs/heads/main", ref)
        print(f"Published {tag} at {git('rev-parse', 'HEAD')}")
    elif plan["maintenance"] == "true":
        git(*identity, "commit", "--allow-empty", "-m", "Keep scheduled release checks active")
        git("push", "origin", "HEAD:refs/heads/main")
        print("Refreshed the schedule without a release tag")
    else:
        print(f"{tag} already exists")
    export(packaging_commit=verify_existing(tag))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", action="store_true")
    mode.add_argument("--current-tag", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.publish:
        publish()
    elif args.current_tag:
        print(current_tag())
    else:
        result = calculate()
        print(
            f"Verified {result['tag']} from {result['upstream_commit']}, needs tag={result['missing']}"
        )
        export(**result)
