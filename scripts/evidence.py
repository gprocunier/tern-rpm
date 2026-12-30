#!/usr/bin/env python3
"""Turn a matching COPR build into a narrowly scoped installation request."""

import json
import os
import re
import sys
import time
from pathlib import Path

from copr_state import RESULTS, artifact, build_url, targets, verify_logs
from trust import ROOT, pins, require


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
            policy = verify_logs(bid, target)
            break
        except (KeyError, RuntimeError, ValueError) as exc:
            if attempt == 5 or "EPEL" in str(exc):
                raise
            print(f"Waiting for published packages and logs at {build_url(bid)}", flush=True)
            time.sleep(30)
    key_file = ROOT / "tests/project-key.fingerprint"
    fingerprint = key_file.read_text().strip() if key_file.exists() else ""
    if not fingerprint:
        require(
            (data["version"], data["release"]) == ("1.0.7", "1"),
            "Pin the first project signing fingerprint before subsequent releases",
        )
    else:
        require(re.fullmatch("[0-9A-F]{40,64}", fingerprint), "Invalid fingerprint")
    plan = dict(
        data,
        target=target,
        nevra=nevra,
        build=bid,
        key=fingerprint,
        policy=policy,
        results=RESULTS,
        url=build_url(bid),
    )
    Path(sys.argv[1]).write_text(json.dumps(plan))


if __name__ == "__main__":
    main()
