"""Public COPR state. This module has no authenticated operations."""

import gzip
import hashlib
import json
import re
import time
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from trust import ROOT, SHA1, VERSION, require

PROJECT = "greg-at-redhat/tern"
PROJECT_ID = 282780
OWNER, NAME = PROJECT.split("/")
PARAMS = {"ownername": OWNER, "projectname": NAME}
CLONE = "https://github.com/gprocunier/tern-rpm.git"
FRONT = "https://copr.fedorainfracloud.org"
PROJECT_URL = f"{FRONT}/coprs/{PROJECT}/"
RESULTS = f"https://download.copr.fedorainfracloud.org/results/{PROJECT}/"
FINAL = {"succeeded", "failed", "canceled", "cancelled", "skipped", "forked", "unknown"}
RUNNERS = {"aarch64": "ubuntu-24.04-arm", "x86_64": "ubuntu-24.04"}


def targets(path=ROOT / "targets.txt"):
    names = Path(path).read_text().splitlines()
    require(len(names) == len(set(names)) == 8, "Expected exactly eight distinct chroots")
    for name in names:
        require(
            re.fullmatch(
                r"(?:fedora-(?:[0-9]+|rawhide)|centos-stream-[0-9]+|rhel-[0-9]+)-(?:aarch64|x86_64)",
                name,
            ),
            "Invalid COPR target",
        )
        require(
            all(name.rsplit("-", 1)[0] + "-" + arch in names for arch in RUNNERS),
            f"Missing architecture for {name}",
        )
    return names


def fetch(url, size=4 * 1024 * 1024):
    for attempt in range(4):
        try:
            request = Request(url, headers={"User-Agent": "tern-rpm-reconciler/1"})
            with urlopen(request, timeout=45) as response:
                require(response.url.startswith("https://"), "Insecure redirect")
                data = response.read(size + 1)
                require(len(data) <= size, "Oversized COPR response")
                if data.startswith(b"\x1f\x8b"):
                    data = gzip.decompress(data)
                return data
        except (HTTPError, URLError, TimeoutError, ConnectionError) as exc:
            if attempt == 3:
                raise RuntimeError(f"COPR unavailable ({type(exc).__name__})") from None
            time.sleep(3 * (2**attempt))


def api(endpoint, **query):
    suffix = "?" + urlencode(query) if query else ""
    return json.loads(fetch(f"{FRONT}/api_3/{endpoint}{suffix}"))


def configured():
    project = api("project", **PARAMS)
    require(
        project["id"] == PROJECT_ID
        and not project["enable_net"]
        and not project.get("additional_repos")
        and not project["follow_fedora_branching"],
        "COPR project identity, network policy or repositories changed",
    )
    package = api("package", **PARAMS, packagename=NAME)
    src = package["source_dict"]
    require(
        package["auto_rebuild"]
        and package["source_type"] == "scm"
        and src.get("type") == "git"
        and src.get("spec") == "tern.spec"
        and src.get("clone_url") == CLONE
        and src.get("committish") == "main"
        and src.get("source_build_method") == "make_srpm",
        "Unexpected COPR package settings",
    )
    enabled = set(project["chroot_repos"])
    require(not (enabled - set(targets())), "Unexpected extra chroot")
    return enabled


def build_url(bid):
    if not bid:
        return PROJECT_URL + "builds/"
    return f"{PROJECT_URL}build/{int(bid)}/"


@lru_cache(maxsize=128)
def scm(bid):
    config = api(f"build/source-build-config/{int(bid)}")
    src = config.get("source_dict") or {}
    if (
        config.get("source_type") == "scm"
        and src.get("clone_url", "").removesuffix(".git") == CLONE[:-4]
        and src.get("spec") == "tern.spec"
        and src.get("type") == "git"
        and src.get("srpm_build_method", src.get("source_build_method")) == "make_srpm"
    ):
        return src.get("committish")
    return None


def rows(tag, commit, data):
    require(re.fullmatch(SHA1, commit), "Invalid packaging commit")
    require(re.fullmatch(rf"tern-{VERSION}(?:-[1-9][0-9]*)?", tag), "Invalid release tag")
    jobs = api("build/list", **PARAMS, limit=100)["items"]
    matching = []
    for job in jobs:
        # Include queued jobs whose source RPM has not been generated yet.
        source = job.get("source_package") or {}
        if source.get("name") not in (None, "", NAME) or source.get("version") not in (
            None,
            "",
            data["version"] + "-" + data["release"],
        ):
            continue
        if job.get("project_dirname", NAME) != NAME:
            continue
        bid = int(job["id"])
        if scm(bid) not in {tag, "refs/tags/" + tag, commit}:
            continue
        builds = api("build-chroot/list", build_id=bid)["items"]
        by_name = {ch["name"]: ch["state"] for ch in builds}
        for name in job["chroots"]:
            if (
                name not in by_name
                or job["state"] in ("failed", "canceled")
                and by_name[name] not in FINAL
            ):
                by_name[name] = job["state"] if job["state"] != "succeeded" else "unknown"
        matching.append((bid, by_name))
    return matching


def fold(names, enabled, records):
    """A retry must never discard a success or duplicate an active build."""
    results = {}
    for name in names:
        seen = [(bid, jobs[name]) for bid, jobs in sorted(records, reverse=True) if name in jobs]
        done = [row for row in seen if row[1] == "succeeded"]
        active = [row for row in seen if row[1] not in FINAL]
        bid, state = (done or active or seen or [(0, "missing")])[0]
        if name not in enabled:
            state = "disabled"
        results[name] = (bid, state)
    return results


def snapshot(tag, commit, data):
    return fold(targets(), configured(), rows(tag, commit, data))


def audit_repos(log, target):
    """Detect enabled EPEL and distinguish CRB metadata from transactions."""
    if target.startswith("fedora-"):
        return "Fedora"
    require(
        not re.search(r"(?i)(?<![\w])epel(?:\b|[0-9])|Extra Packages for Enterprise Linux", log),
        f"{target} used EPEL",
    )
    crb = r"(?:\bcrb\b|codeready[- ]?(?:linux[- ]?)?builder)"
    seen = re.search(crb, log, re.IGNORECASE)
    transactions = [
        line
        for line in log.splitlines()
        if re.search(crb, line, re.IGNORECASE)
        and re.search(r"\b(?:noarch|x86_64|aarch64)\s+\S*\d", line)
    ]
    require(not transactions, f"{target} pulled a package from CRB. Review the transaction")
    require(
        re.search("baseos", log, re.IGNORECASE) and re.search("appstream", log, re.IGNORECASE),
        f"{target} has incomplete BaseOS/AppStream evidence",
    )
    return "BaseOS + AppStream" + (" (CRB metadata only)" if seen else "")


def artifact(bid, name, data):
    args = {"build_id": bid, "chrootname": name}
    packages = api("build-chroot/built-packages", **args)["packages"]
    arch = name.rsplit("-", 1)[1]
    matches = [p for p in packages if p["name"] == NAME and p["arch"] == arch]
    require(len(matches) == 1, f"Expected one binary for {name}")
    package = matches[0]
    dist = (
        r"fc[0-9]+"
        if name.startswith("fedora-rawhide-")
        else ("fc" + name.split("-")[1] if name.startswith("fedora-") else "el" + name.split("-")[-2])
    )
    require(
        package.get("epoch") in (None, 0, "0")
        and package["version"] == data["version"]
        and re.fullmatch(re.escape(data["release"]) + r"\." + dist, package["release"]),
        f"Stale or unexpected NEVRA on {name}",
    )
    return f"tern-{package['version']}-{package['release']}.{arch}"


def release_files(bid, target, nevra):
    """Join Pulp's NEVRA paths to the exact signed file from this build."""
    base = RESULTS + target + "/"
    filename = nevra + ".rpm"
    archive = base + f"{bid:08d}-tern/" + filename
    repo = base + "Packages/t/" + filename
    # Hash outside the fresh test root. No local RPM is passed to DNF.
    raw = fetch(archive, 512 * 1024 * 1024)
    require(raw.startswith(b"\xed\xab\xee\xdb"), "Unexpected RPM archive format")
    return {"locations": [archive, repo], "rpm_sha256": hashlib.sha256(raw).hexdigest()}


def verify_recipe(log, target, data):
    arch = target.rsplit("-", 1)[-1]
    triple = arch + "-unknown-linux-gnu"
    version = data["version"]
    commit = data["upstream_commit"]
    checks = {
        "native compiler": f"host: {triple}",
        "shipping options": (
            "cargo build -p tern --bin tern --no-default-features "
            "--features tern/luau-jit,tern/devtools --profile ci --locked --offline "
            f"--target {triple}"
        ),
        "frozen tests": f"cargo test --profile ci --frozen --target {triple} -p stencil-term --lib",
        "Cargo lock": "Cargo.lock: OK",
        "offline mode": "CARGO_NET_OFFLINE=true",
        "upstream version": f"TERN_VERSION={version}",
        "upstream commit": f"TERN_BUILD_COMMIT={commit}",
        "ELF identity": f"tern {version} ({commit[:7]}) ELF {arch} full commit {commit}",
    }
    for name, marker in checks.items():
        require(marker in log, f"Missing {name} evidence on {target}")
    require("target-cpu=native" not in log, f"Unexpected build host CPU tuning on {target}")


def verify_logs(bid, target, data):
    details = api("build-chroot", build_id=bid, chrootname=target)
    require(details["state"] == "succeeded", "Build state changed")
    base = details["result_url"].rstrip("/") + "/"
    require(base == RESULTS + f"{target}/{bid:08d}-tern/", "Unexpected build log location")
    root = fetch(base + "root.log.gz", 12 * 1024 * 1024).decode(errors="replace")
    # With make_srpm, build.log.gz can contain only the chroot's rpmbuild -bs.
    # The archived builder stream spans both that step and the binary build.
    build = fetch(base + "builder-live.log.gz", 24 * 1024 * 1024).decode(errors="replace")
    policy = audit_repos(root + "\n" + build, target)
    require(
        "PTY output, client detach, reconnect, same PID and shell state passed" in build
        and re.search(r"test result: ok\. [1-9][0-9]{3,} passed; 0 failed", build),
        "Missing native shell or upstream test evidence",
    )
    verify_recipe(build, target, data)
    print(f"{target} native tests verified. Build repositories: {policy}. {base}builder-live.log.gz")
    return policy


def retryable(results, requested):
    require(requested and set(requested) <= results.keys(), "Unknown or empty recovery selection")
    allowed = {"failed", "canceled", "cancelled", "skipped", "missing"}
    return [name for name in results if name in requested and results[name][1] in allowed]


def matrix(data, results):
    include = []
    for target, (bid, state) in results.items():
        runner = RUNNERS[target.rsplit("-", 1)[1]]
        include.append(
            {
                "target": target,
                "id": bid,
                "state": state,
                "runner": runner,
                "version": data["version"],
                "commit": data["upstream_commit"],
            }
        )
    return {"include": include}
