#!/usr/bin/env python3
"""Build only an installed-test SRPM from a validated Tern release, without submitting it."""

import argparse
import base64
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from copr_state import RESULTS, artifact, fetch, snapshot, targets
from reconcile import identity
from trust import SHA256, require

CHECK = """
set -eu
mkdir -m 700 /tmp/db
rpm --dbpath /tmp/db --initdb
rpmkeys --dbpath /tmp/db --import /proof/project.asc
rpmkeys --dbpath /tmp/db -Kv /proof/package.rpm
"""


def inspect(directory, name, bid, data, key):
    nevra = artifact(bid, name, data)
    url = f"{RESULTS}{name}/{bid:08d}-tern/{nevra}.rpm"
    path = directory / "package.rpm"
    path.write_bytes(fetch(url, 512 * 1024 * 1024))
    proof = subprocess.check_output(
        [
            os.getenv("ENGINE", "podman"),
            "run",
            "--rm",
            "--network=none",
            "-v",
            f"{directory}:/proof:ro,z",
            "registry.fedoraproject.org/fedora:45",
            "bash",
            "-ec",
            CHECK,
        ],
        text=True,
        timeout=180,
    )
    require(
        re.search(r"signature, key fingerprint: " + key + r": OK", proof, re.I)
        and "NOT OK" not in proof
        and "NOKEY" not in proof,
        "Untrusted RPM",
    )
    query = "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\n%{SHA256HEADER}\n%{RSAHEADER:base64}"
    actual, header, sig = subprocess.check_output(
        ["rpm", "-qp", "--qf", query, path],
        stderr=subprocess.PIPE,
        text=True,
    ).split("\n", 2)
    require(actual == nevra and re.fullmatch(SHA256, header), "Unexpected RPM identity")
    signature = base64.b64decode("".join(sig.split()), validate=True)
    require(len(signature) > 200, "Missing RPM header signature")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    print(f"{name} signed {nevra} from build {bid} SHA-256 {digest}", flush=True)
    return dict(
        nevra=nevra,
        build=bid,
        header=header,
        sha256=digest,
        signature=hashlib.sha256(signature).hexdigest(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outdir", type=Path)
    parser.add_argument("--rehearse-stream", action="store_true", help="local native rehearsal only")
    parser.add_argument("--test-release", type=int, help="revision of the tests, independent of Tern")
    args = parser.parse_args()
    out = args.outdir.resolve()
    require(not out.is_relative_to(ROOT), "Keep SRPMs outside Git")
    out.mkdir(exist_ok=True, parents=True)
    os.chdir(ROOT)
    tag = subprocess.check_output(
        [sys.executable, "-B", "scripts/update-upstream.py", "--current-tag"], text=True
    ).strip()
    commit, data = identity(tag)
    states = snapshot(tag, commit, data)
    selected = [name for name in targets() if name.startswith("rhel-10-")]
    if args.rehearse_stream:
        selected = ["centos-stream-10-" + platform.machine()]
    require(all(states[n][1] == "succeeded" for n in selected), "Missing release RPM")
    test_release = args.test_release if args.test_release is not None else int(data["release"])
    require(test_release >= int(data["release"]), "Invalid test revision")
    key = (ROOT / "tests/project-key.fingerprint").read_text().strip()
    require(re.fullmatch("(?:[0-9A-F]{40}|[0-9A-F]{64})", key), "Invalid project fingerprint")
    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp)
        ref = top / "verify"
        sources = top / "SOURCES"
        ref.mkdir()
        sources.mkdir()
        (ref / "project.asc").write_bytes(fetch(RESULTS + "pubkey.gpg", 65536))
        gpg = subprocess.check_output(
            ["gpg", "--batch", "--homedir", tmp, "--with-colons", "--show-keys", ref / "project.asc"],
            text=True,
            stderr=subprocess.PIPE,
        )
        require(
            gpg.count("pub:") == 1
            and next(line.split(":")[9] for line in gpg.splitlines() if line.startswith("fpr:")) == key,
            "COPR key changed",
        )
        packages = {name: inspect(ref, name, states[name][0], data, key) for name in selected}
        proof = dict(
            version=data["version"],
            commit=data["upstream_commit"],
            tag=tag,
            packaging_commit=commit,
            project_key=key,
            packages=packages,
        )
        (sources / "proof.json").write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n")
        for path in (
            HERE / "installed.py",
            HERE / "runtime-libs.c",
            ROOT / "scripts/smoke.py",
            HERE.parent / "desktop.py",
            ROOT / "LICENSE",
            HERE / "README.md",
        ):
            shutil.copyfile(path, sources / path.name)
        text = (HERE / "tern-installed-tests.spec.in").read_text()
        for name, value in dict(
            VERSION=data["version"],
            TERN_RELEASE=data["release"],
            TEST_RELEASE=str(test_release),
            ARCHES=" ".join(n.rsplit("-", 1)[1] for n in selected),
            DATE=datetime.now(UTC).strftime("%a %b %d %Y"),
        ).items():
            text = text.replace("@" + name + "@", value)
        path = top / "tern-installed-tests.spec"
        path.write_text(text)
        subprocess.run(
            ["rpmbuild", "-bs", "--define", f"_topdir {top}", "--define", "dist .el10", path],
            check=True,
        )
        (srpm,) = (top / "SRPMS").glob("*.src.rpm")
        requirements = subprocess.check_output(["rpm", "-qp", "--requires", srpm], text=True)
        expected = f"tern = {data['version']}-{data['release']}.el10"
        require(expected in requirements.splitlines(), "Host distro or architecture leaked into SRPM")
        require(not (out / srpm.name).exists(), "Use a fresh output directory")
        print(shutil.copy2(srpm, out))


if __name__ == "__main__":
    main()
