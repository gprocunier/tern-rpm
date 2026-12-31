#!/usr/bin/env python3
"""Observe delivery, wait for live chroots or recover a pinned subset on VORPAL."""

import argparse
import json
import os
import platform
import re
import subprocess
import time

from copr_state import (
    CLONE,
    FINAL,
    PROJECT,
    PROJECT_URL,
    build_url,
    matrix,
    retryable,
    snapshot,
    targets,
)
from trust import ROOT, SHA1, pins, require


def git(*args):
    return subprocess.check_output(["git", *args], text=True, timeout=90).strip()


def identity(tag):
    data = pins(ROOT / "tern.spec")
    prefix = "tern-" + data["version"]
    require(
        tag == prefix + "-" + data["release"] or (tag == prefix and data["release"] == "1"),
        "Tag does not match the checked-out version and release",
    )
    ref = "refs/tags/" + tag
    commit = git("rev-parse", ref + "^{commit}")
    require(re.fullmatch(SHA1, commit), "Expected a full packaging commit")
    remote = git("ls-remote", "--tags", "origin", ref, ref + "^{}").splitlines()
    require(remote and remote[-1].split()[0] == commit, "Fetch the exact immutable tag first")
    require(
        not git("diff", "--name-only", ref, "--", "tern.spec", "targets.txt", "verification"),
        "Stale checkout or changed target list",
    )
    if os.getenv("PACKAGING_COMMIT"):
        require(os.environ["PACKAGING_COMMIT"] == commit, "Unexpected tag commit after publication")
    print(f"{tag} at https://github.com/gprocunier/tern-rpm/commit/{commit}", flush=True)
    return commit, data


def observe(tag, commit, data, seconds):
    started = time.monotonic()
    previous = None
    while True:
        current = snapshot(tag, commit, data)
        if current != previous:
            for name, (bid, state) in current.items():
                if previous is None or previous.get(name) != (bid, state):
                    url = build_url(bid) if bid else PROJECT_URL + "builds/"
                    print(f"{name} {state} {url}", flush=True)
            previous = current
        elapsed = time.monotonic() - started
        waiting = any(state not in FINAL | {"missing", "disabled"} for _, state in current.values())
        arrival = any(state == "missing" for _, state in current.values()) and elapsed < 600
        if not (waiting or arrival) or elapsed >= seconds:
            return current
        time.sleep(min(60, seconds - elapsed))


def command(commit, selected):
    cmd = [
        "copr-cli",
        "buildscm",
        PROJECT,
        "--type",
        "git",
        "--clone-url",
        CLONE,
        "--commit",
        commit,
        "--spec",
        "tern.spec",
        "--method",
        "make_srpm",
        "--enable-net",
        "off",
        "--nowait",
    ]
    for chroot in selected:
        cmd.extend(["-r", chroot])
    return cmd


def recover(args, commit, data, results):
    selected = retryable(results, args.retry)
    if not selected:
        print("No eligible failed or missing chroot. Preserving in-flight and successful builds.")
        return
    print(" ".join(command(commit, selected)), flush=True)
    if not args.execute:
        print("Dry run only. Check the logs and confirm a transient failure before using --execute.")
        return
    require(not os.getenv("GITHUB_ACTIONS"), "Recovery needs authenticated local clients")
    from copr.v3 import Client

    client = Client.create_from_config_file()
    require(client.project_proxy.auth_check().name == PROJECT.split("/")[0], "Wrong COPR account")
    # Refresh the queue immediately before submitting. A delayed create event
    # or another operator may already have recovered some of the targets.
    current = snapshot(args.tag, commit, data)
    selected = retryable(current, selected)
    if selected:
        result = subprocess.run(
            command(commit, selected), capture_output=True, text=True, timeout=150, check=False
        )
        require(result.returncode == 0, "Check COPR before considering another submission")
        print(f"Submitted {len(selected)} chroot(s) for {commit}. Watch {PROJECT_URL}builds/")


def verify_target(name, data, results):
    """Run the hosted tests against the exact observed build on a native workstation."""
    require(name in results and name in targets(), "Unknown target")
    require(platform.machine() == name.rsplit("-", 1)[-1], "Run on the requested architecture")
    bid, status = results[name]
    require(status == "succeeded" and bid > 0, f"{name} is {status}. See {build_url(bid)}")
    env = dict(
        os.environ,
        TARGET=name,
        BUILD_ID=str(bid),
        BUILD_STATE=status,
        EXPECTED_VERSION=data["version"],
        EXPECTED_COMMIT=data["upstream_commit"],
    )
    result = subprocess.run(["tests/verify-target.sh"], env=env, check=False)
    return result.returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("--wait", type=int, default=0, help="bounded queue timeout in seconds")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--retry", nargs="+", choices=targets())
    mode.add_argument(
        "--verify", choices=targets(), help="replay the installation tests for one target"
    )
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    require(not args.execute or args.retry, "--execute requires explicit chroots")
    os.chdir(ROOT)
    commit, data = identity(args.tag)
    results = observe(args.tag, commit, data, args.wait)
    if args.verify:
        return verify_target(args.verify, data, results)
    if args.retry:
        recover(args, commit, data, results)
        return
    if out := os.environ.get("GITHUB_OUTPUT"):
        with open(out, "a") as stream:
            print("matrix=" + json.dumps(matrix(data, results), separators=(",", ":")), file=stream)
    else:
        require(all(state == "succeeded" for _, state in results.values()), "Incomplete release")


if __name__ == "__main__":
    raise SystemExit(main())
