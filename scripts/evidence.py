#!/usr/bin/env python3
"""Turn a matching COPR build into a narrowly scoped installation request."""

import json
import os
import re
import sys
import time
from pathlib import Path

from copr_state import RESULTS, artifact, build_url, release_files, targets, verify_logs
from installed_evidence import lookup
from trust import ROOT, SHA256, VERSION, pins, require, verify_manifest


def previous_release(data, target, nevra, root=ROOT / "tests/fixtures"):
    """Select an older, recorded COPR artifact for the same distro ABI and architecture."""
    current = (*map(int, data["version"].split(".")), int(data["release"]))
    choices = {}
    suffix = nevra.rsplit(".", 2)[-2:]
    # Packaging revisions share the signed manifest for one upstream version.
    for path in root.glob("*/published*.json"):
        record = json.loads(path.read_text())
        version = record["version"]
        require(path.parent.name == version and re.fullmatch(VERSION, version), "Bad prior version")
        if target not in record["packages"]:
            continue
        rev, bid = record["release"], record["build"]
        require(type(rev) is int and type(bid) is int and min(rev, bid) > 0, "Bad prior build")
        expected_name = "published.json" if rev == 1 else f"published-{rev}.json"
        require(path.name == expected_name, "Bad prior release filename")
        rank = (*map(int, version.split(".")), rev)
        if rank >= current:
            continue
        old = record["packages"][target]
        if old["nevra"].rsplit(".", 2)[-2:] != suffix:
            continue
        expected = f"tern-{version}-{rev}." + ".".join(suffix)
        require(old["nevra"] == expected and re.fullmatch(SHA256, old["sha256"]), "Bad prior RPM")
        verify_manifest(path.parent, version, record["upstream_commit"])
        choices[rank] = dict(
            version=version,
            upstream_commit=record["upstream_commit"],
            nevra=expected,
            sha256=old["sha256"],
            build=bid,
        )
    return choices[max(choices)] if choices else None


def main():
    target = os.environ["TARGET"]
    bid = int(os.environ["BUILD_ID"])
    require(target in targets(), "Unknown target")
    print(f"{target} {build_url(bid)}", flush=True)
    state = os.environ["BUILD_STATE"]
    if bid <= 0 or state != "succeeded":
        require(re.fullmatch("[a-z_-]+", state), "Invalid build state")
        if summary := os.getenv("GITHUB_STEP_SUMMARY"):
            with open(summary, "a") as stream:
                print(
                    f"### [{target}]({build_url(bid)})\n\nCOPR **{state}**. Runtime unverified.",
                    file=stream,
                )
        raise RuntimeError(f"{target} COPR state {state}. See {build_url(bid)}")
    data = pins(ROOT / "tern.spec")
    require(
        data["version"] == os.environ["EXPECTED_VERSION"]
        and data["upstream_commit"] == os.environ["EXPECTED_COMMIT"],
        "Stale monitor checkout",
    )
    for attempt in range(6):
        try:
            nevra = artifact(bid, target, data)
            policy = verify_logs(bid, target, data)
            files = release_files(bid, target, nevra)
            installed_test = lookup(target, bid, data, nevra)
            break
        except (KeyError, RuntimeError, ValueError) as exc:
            if attempt == 5 or "EPEL" in str(exc):
                raise
            print(f"Waiting for published packages and logs at {build_url(bid)}", flush=True)
            time.sleep(30)
    fingerprint = (ROOT / "tests/project-key.fingerprint").read_text().strip()
    require(re.fullmatch("(?:[0-9A-F]{40}|[0-9A-F]{64})", fingerprint), "Invalid fingerprint")
    plan = dict(
        data,
        **files,
        target=target,
        nevra=nevra,
        build=bid,
        key=fingerprint,
        installed_test=installed_test,
        previous=previous_release(data, target, nevra),
        policy=policy,
        results=RESULTS,
        url=build_url(bid),
    )
    Path(sys.argv[1]).write_text(json.dumps(plan))


if __name__ == "__main__":
    main()
