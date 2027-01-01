"""Check optional post-publication Mock results against the specific signed Tern release."""

import re

from copr_state import NAME, PARAMS, RESULTS, api, audit_repos, build_url, fetch
from trust import SHA256, require

NO_BROWSER = "RPM file verification and desktop checks passed without EPEL or WebKit"
LIBS = {
    "libfontconfig.so.1",
    "libwayland-client.so.0",
    "libwayland-cursor.so.0",
    "libwayland-egl.so.1",
    "libxkbcommon.so.0",
    "libxcb.so.1",
    "libEGL.so.1",
    "libEGL_mesa.so.0",
    "libvulkan.so.1",
}


def inspect_log(log, target, release_id, data, nevra):
    """Reject a different architecture, release, parent repo, or untested installation."""
    arch = target.rsplit("-", 1)[1]
    commit = data["upstream_commit"]
    version = data["version"]
    require(NO_BROWSER in log, "Missing RPM and desktop checks")
    # The positive assertion contains the word EPEL. Remove only that literal line.
    audit_repos(log.replace(NO_BROWSER, ""), target)
    transactions = re.findall(r"^ +(\S+) +(\S+) +(\S+) +(\S+) +[0-9]", log, re.MULTILINE)
    pkgs = [row for row in transactions if row[1] in {"aarch64", "x86_64", "noarch"}]
    require(
        [row for row in pkgs if row[0] == "tern"]
        == [("tern", arch, version + "-" + data["release"] + ".el10", "copr_base")],
        "Expected the exact parent COPR transaction",
    )
    require(
        all(row[3] in {"appstream", "baseos"} for row in pkgs if row[0] != "tern")
        and any(row[0] == "redhat-release" and row[2].startswith("10.") for row in pkgs),
        "Unexpected RHEL package or repo",
    )
    require(
        re.search(
            rf"^Testing {re.escape(target)} from COPR build {release_id} as uid [1-9]\d*$",
            log,
            re.MULTILINE,
        ),
        "Missing unprivileged installed test",
    )
    headers = re.findall(
        rf"^Installed {re.escape(nevra)} matches preverified signed header ({SHA256})$",
        log,
        re.MULTILINE,
    )
    require(len(headers) == 1, "Missing installed package identity")
    require(
        set(re.findall(r"^Native interface OK (\S+) ", log, re.MULTILINE)) == LIBS,
        "Missing native shared-library checks",
    )
    for expected in (
        f"tern {version} ({commit[:7]}) ELF {arch} full commit {commit}",
        "PTY output, client detach, reconnect, same PID and shell state passed",
        "EL 10 directs web links to the default browser",
        "Wayland frame, shell command and graphical reattach to the same PID passed",
        "Installed Tern passed native CLI and Mutter tests",
    ):
        require(expected in log, "Missing RHEL installed runtime evidence")
    return headers[0]


def lookup(target, release_id, data, nevra):
    if not target.startswith("rhel-10-"):
        return None
    directory = f"{NAME}:custom:installed-{release_id}"
    candidates = []
    for item in api("build/list", **PARAMS, limit=100)["items"]:
        package = item.get("source_package") or {}
        if (
            item.get("project_dirname") == directory
            and target in item["chroots"]
            and package.get("name") == "tern-installed-tests"
            and re.fullmatch(re.escape(data["version"]) + r"-[1-9]\d*", package.get("version") or "")
        ):
            candidates.append(int(item["id"]))
    if not candidates:
        return None
    for bid in sorted(candidates, reverse=True):
        job = api("build-chroot", build_id=bid, chrootname=target)
        if job["state"] != "succeeded":
            continue
        base = (
            RESULTS.removesuffix(NAME + "/") + f"{directory}/{target}/{bid:08d}-tern-installed-tests/"
        )
        require(job["result_url"].rstrip("/") + "/" == base, "Unexpected test result location")
        log = fetch(base + "builder-live.log.gz", 24 * 1024 * 1024).decode(errors="replace")
        header = inspect_log(log, target, release_id, data, nevra)
        print(f"Native RHEL installed-test results from {build_url(bid)}", flush=True)
        return dict(url=build_url(bid), header=header)
    print(
        f"::warning::No successful native installation check for {target}. See {build_url(max(candidates))}"
    )
    return None
