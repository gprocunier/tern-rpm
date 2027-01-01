#!/usr/bin/env python3
"""Run only in a disposable, native, freshly provisioned target container."""

import configparser
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from smoke import check

WORK = Path("/exchange")
PLAN = json.loads((WORK / "plan.json").read_text())
TARGET = PLAN["target"]
ARCH = TARGET.rsplit("-", 1)[1]
USER = "terncheck"
HOME = Path("/home") / USER
SENTINEL = HOME / ".config/tern/rpm-preservation-test"
PROJECT = "greg-at-redhat/tern"
BASE = PLAN["results"] + TARGET + "/"
KEY = PLAN["results"] + "pubkey.gpg"
TARGET_RPM = PLAN["nevra"] + ".rpm"
WEBKIT = "libwebkit2gtk-4.1.so.0()(64bit)"
DISTRIBUTION = platform.freedesktop_os_release()
IS_UBI = os.getenv("UBI_ONLY") == "1"
REPOS = os.environ.get("BASE_REPOS", "")
os.environ.update(LC_ALL="C", LANG="C")


def run(*args, allow_failure=False, timeout=360):
    result = subprocess.run(args, check=False, text=True, capture_output=True, timeout=timeout)
    if result.returncode and not allow_failure:
        # Do not dump arbitrary DNF or GitHub responses into Actions.
        reason = next(
            (
                line[:180]
                for line in (result.stderr + result.stdout).splitlines()
                if re.match(r"^(?:Error:|No match|Problem:|RuntimeError:|Failed to|No package)", line)
                and "://" not in line
            ),
            "",
        )
        raise RuntimeError(f"{args[0]} {args[1]} failed with status {result.returncode} {reason}")
    return result.stdout.strip()


def dnf(*args, project=True, only=False, defaults=False):
    opts = [
        "dnf",
        "-y",
        "-q",
        "--setopt=keepcache=True",
        "--setopt=localpkg_gpgcheck=True",
        "--setopt=gpgcheck=True",
    ]
    if not defaults:
        opts.append("--setopt=install_weak_deps=False")
    if REPOS or only:
        opts.append("--disablerepo=*")
        if not only:
            opts.append("--enablerepo=" + REPOS)
        if project:
            opts.append("--enablerepo=" + repository())
    return run(*opts, *args)


def repository():
    config = configparser.RawConfigParser()
    config.read(Path("/etc/yum.repos.d").glob("*.repo"))
    matching = [s for s in config.sections() if s.endswith(":greg-at-redhat:tern")]
    check(len(matching) == 1, "Expected exactly one Tern repo")
    section = config[matching[0]]
    releasever = DISTRIBUTION.get("VERSION_ID", "rawhide").split(".")[0]
    url = section["baseurl"]
    for key, value in (("basearch", ARCH), ("releasever", releasever)):
        url = url.replace("$" + key, value).replace("$" + "{" + key + "}", value)
    check(url.rstrip("/") + "/" == BASE, f"Wrong DNF target, expected {BASE}")
    check(
        section.getboolean("enabled", fallback=True)
        and section.getboolean("gpgcheck")
        and section.getboolean("sslverify", fallback=True)
        and section["gpgkey"] == KEY,
        "Project key, TLS or RPM checking disabled",
    )
    return matching[0]


def audit():
    check(platform.machine() == ARCH, "A native runtime worker is required")
    version = DISTRIBUTION.get("VERSION_ID", "").split(".")[0]
    if TARGET.startswith("centos-stream-"):
        check(DISTRIBUTION["ID"] == "centos" and version == "10", "Wrong Stream image")
    elif TARGET.startswith("rhel-"):
        check(DISTRIBUTION["ID"] == "rhel" and version == "10", "Wrong RHEL image")
        check(("ubi-" if IS_UBI else "rhel-10-for-") in REPOS, "Wrong Red Hat repositories")
    else:
        check(DISTRIBUTION["ID"] == "fedora", "Wrong Fedora image")
        if "rawhide" in TARGET:
            check(
                DISTRIBUTION.get("REDHAT_SUPPORT_PRODUCT_VERSION") == "rawhide",
                "Expected a Rawhide image",
            )
        else:
            check(version == TARGET.split("-")[1], "Wrong Fedora release")
    dist = (".el" if REPOS else ".fc") + version
    check(PLAN["nevra"].endswith(f"{dist}.{ARCH}"), "RPM and test distribution differ")
    installed = run("rpm", "-qa", "--queryformat", "%{NAME}\n").splitlines()
    if REPOS:
        check(
            not any(re.match(r"(?:webkit|wpe|libwpe)", p, re.IGNORECASE) for p in installed),
            "Unexpected browser engine in the EL 10 root",
        )
        enabled = dnf("repolist", "--enabled")
        check(
            not re.search(r"\b(?:epel|crb|codeready)\b", enabled, re.IGNORECASE),
            "Disallowed EL repository",
        )
        check(not any("epel" in p.lower() for p in installed), "Unexpected EPEL package")
        for repo in REPOS.split(","):
            check(repo in enabled, "Missing intended EL repository " + repo)
    return set(installed)


def audit_transaction(packages):
    """Check the origin of every new package in the installed EL transaction."""
    if not REPOS:
        return
    sources = {}
    details = dnf("--cacheonly", "info", "--installed", *sorted(packages))
    current = None
    for line in details.splitlines():
        if name := re.fullmatch(r"Name\s*:\s*(\S+)\s*", line):
            current = name[1]
        if origin := re.fullmatch(r"From repo(?:sitory)?\s*:\s*(\S+)\s*", line, re.IGNORECASE):
            check(current in packages and current not in sources, "Ambiguous DNF result")
            sources[current] = origin[1]
    check(sources.keys() == packages, "Incomplete DNF package origins")
    expected = repository()
    allowed = set(REPOS.split(","))
    for name, repo in sources.items():
        if name == "tern":
            check(repo == expected, "Expected Tern from the selected COPR")
        else:
            check(repo in allowed, f"Unexpected repository for EL dependency {name}")
    for repo in sorted(allowed):
        names = sorted(n for n, source in sources.items() if source == repo)
        print(f"New dependencies from {repo} ({len(names)}): " + ", ".join(names), flush=True)


def verify_signature(rpm, key):
    with tempfile.TemporaryDirectory() as directory:
        db = Path(directory)
        info = run("gpg", "--batch", "--homedir", db, "--with-colons", "--show-keys", key)
        fingerprints = [row.split(":")[9] for row in info.splitlines() if row.startswith("fpr:")]
        check(info.count("pub:") == 1 and fingerprints, "Expected one project signing key")
        run("rpm", "--dbpath", db, "--initdb")
        run("rpmkeys", "--dbpath", db, "--import", key)
        proof = run("rpmkeys", "--dbpath", db, "-Kv", rpm)
        check(
            re.search(r"signature,.*:\s*OK", proof, re.IGNORECASE)
            and "NOKEY" not in proof
            and "NOT OK" not in proof,
            "Missing RPM signature",
        )
        return fingerprints[0]


def install(*, defaults=False):
    check(not Path("/usr/bin/tern").exists() and not run("rpm", "-qa", "tern"), "Contaminated image")
    run("dnf", "clean", "all")
    for attempt in range(4):
        result = subprocess.run(
            ["dnf", "-y", "copr", "enable", PROJECT, TARGET],
            capture_output=True,
            check=False,
            timeout=120,
        )
        if result.returncode == 0:
            break
        time.sleep(10 * (attempt + 1))
    repo = repository()
    print(f"Enabled {repo} at {BASE} on {DISTRIBUTION['PRETTY_NAME']}, UBI={IS_UBI}", flush=True)
    audit()
    keyfile = Path("/tmp/project.gpg")
    # COPR can serve the repository through Pulp or a direct build tree.
    # Match its exact URL and then compare DNF's file to the build-specific digest.
    for attempt in range(16):
        try:
            choices = dnf("--refresh", "repoquery", "--available", "--location", "tern", only=True)
            if set(PLAN["locations"]).intersection(choices.splitlines()):
                with urlopen(KEY, timeout=40) as response:
                    check(response.url == KEY, "Signing key redirect")
                    keyfile.write_bytes(response.read(65536))
                break
        except (OSError, RuntimeError):
            pass
        if attempt == 15:
            raise RuntimeError(f"Timed out waiting for {TARGET_RPM} at {BASE}")
        print(f"Waiting for signed metadata for {PLAN['nevra']} ({attempt + 1}/16)", flush=True)
        time.sleep(30)
    # No cached Tern or sideloaded RPM is present at the first installation.
    check(not list(Path("/var/cache").rglob("tern-*.rpm")), "Found a cached Tern RPM")
    info = run("gpg", "--batch", "--with-colons", "--show-keys", keyfile)
    fpr = next(line.split(":")[9] for line in info.splitlines() if line.startswith("fpr:"))
    check(fpr == PLAN["key"], "COPR project signing key changed")
    check(info.count("pub:") == 1, "Unexpected project key bundle")
    run("rpmkeys", "--import", keyfile)
    print(f"Project key {fpr} from {KEY}", flush=True)
    before = audit()
    dnf("install", "tern", defaults=defaults)
    verify_installed()
    installed = audit() - before
    print(f"Installed {len(installed)} package(s) including {PLAN['nevra']} using {REPOS or 'Fedora'}")
    check("tern" in installed, "DNF did not install tern")
    audit_transaction(installed)


def prepare_user():
    run("useradd", "-m", "-u", "1000", "-s", "/bin/bash", USER)
    run("runuser", "-u", USER, "--", "mkdir", "-p", SENTINEL.parent)
    run("runuser", "-u", USER, "--", "sh", "-c", 'echo "keep me" > "$1"', "_", SENTINEL)


def prepare():
    install()
    prepare_user()
    payload = WORK / "payload"
    payload.mkdir()
    shutil.copyfile("/usr/bin/tern", payload / "tern")
    for filename in ["LICENSE", "THIRD-PARTY-NOTICES.txt", "PACKAGING-LICENSE"]:
        shutil.copyfile(Path("/usr/share/licenses/tern") / filename, payload / filename)
    (payload / "license-id").write_text(run("rpm", "-q", "--qf", "%{LICENSE}", "tern"))
    (payload / "vendor").write_text(run("rpm", "-q", "--qf", "%{VENDOR}", "tern"))
    for file in payload.iterdir():
        file.chmod(0o644)


def verify_requirements(requirements):
    check(not any("epel" in req.lower() for req in requirements), "Unexpected EPEL requirement")
    if TARGET.startswith("fedora-"):
        check(WEBKIT in requirements, "Missing hard WebKitGTK 4.1 requirement")
        check(run("rpm", "-q", "--whatprovides", WEBKIT), "Missing WebKitGTK 4.1 provider")
    else:
        check(
            not any(re.search("webkit|wpe", req, re.IGNORECASE) for req in requirements),
            "Unavailable EL 10 browser dependency",
        )


def verify_installed():
    actual = run("rpm", "-q", "--qf", "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}", "tern")
    check(actual == PLAN["nevra"], "Wrong installed NEVRA " + actual)
    check(not run("rpm", "-V", "tern"), "Changed package files")
    origin = dnf("--cacheonly", "info", "--installed", "tern")
    check(
        re.search(
            r"^From repo(?:sitory)?\s*:\s*" + re.escape(repository()) + r"\s*$",
            origin,
            re.MULTILINE | re.IGNORECASE,
        ),
        "Unexpected repository of origin",
    )
    files = list(Path("/var/cache").rglob(TARGET_RPM))
    check(len(files) == 1, "Cannot verify the exact RPM downloaded by DNF")
    with files[0].open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    check(digest == PLAN["rpm_sha256"], "Installed RPM differs from the tagged build")
    print(f"DNF download matches COPR build {PLAN['build']} SHA-256 {digest}", flush=True)
    fpr = verify_signature(files[0], "/tmp/project.gpg")
    check(fpr == PLAN["key"], "Untrusted project key")
    if native := PLAN.get("installed_test"):
        header = run("rpm", "-q", "--qf", "%{SHA256HEADER}", "tern")
        check(header == native["header"], "Signed DNF package differs from the native RHEL install")
        print(f"DNF signed header matches native RHEL installation {header}", flush=True)
    requirements = run("rpm", "-q", "--requires", "tern").splitlines()
    verify_requirements(requirements)
    for desktop in ("so.stencil.tern", "so.stencil.tern.url"):
        run("desktop-file-validate", "/usr/share/applications/" + desktop + ".desktop")
    check(
        len(list(Path("/usr/share/icons/hicolor").glob("*/apps/so.stencil.tern.png"))) == 8,
        "Missing application icons",
    )
    audit()
    print(f"{actual} signature OK, from {repository()}, desktop validated, core requirements verified")
    print("RPM requires " + ", ".join(sorted(requirements)), flush=True)


def binary_digest():
    with Path("/usr/bin/tern").open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def exercise(gui=True, release=None, *, display="wayland-rpm"):
    release = release or PLAN
    env = [
        "runuser",
        "-u",
        USER,
        "--",
        "env",
        "HOME=" + str(HOME),
        "XDG_RUNTIME_DIR=/exchange/wayland",
        "WAYLAND_DISPLAY=" + display,
    ]
    before = binary_digest()
    subprocess.run(
        [
            *env,
            "python3",
            "-B",
            "/check/smoke.py",
            "/usr/bin/tern",
            release["version"],
            release["upstream_commit"],
            ARCH,
        ],
        check=True,
        timeout=120,
    )
    if gui:
        print(f"Testing Wayland display {display}", flush=True)
        subprocess.run([*env, "python3", "-B", "/check/desktop.py"], check=True, timeout=180)
    check(
        before == binary_digest(),
        "Managed binary changed on launch",
    )
    check(SENTINEL.read_text().strip() == "keep me", "Lost user data")
    audit()


def upgrade():
    previous = WORK / "lower.rpm"
    fingerprint = verify_signature(previous, WORK / "lower.asc")
    check(fingerprint != PLAN["key"], "Test key collision")
    vendor = run("rpm", "-q", "--qf", "%{VENDOR}", "tern")
    check(
        vendor == "Fedora Copr - user greg-at-redhat"
        and run("rpm", "-qp", "--qf", "%{VENDOR}", previous) == vendor,
        "Upgrade fixture must preserve the signed package's vendor",
    )
    run("rpmkeys", "--import", WORK / "lower.asc")
    dnf("downgrade", str(previous))
    check(run("rpm", "-q", "--qf", "%{RELEASE}", "tern") == "0.1.test", "Lower revision missing")
    check(run("rpm", "-q", "--qf", "%{VERSION}", "tern") == PLAN["version"], "Changed test version")
    check(SENTINEL.read_text().strip() == "keep me", "Lost data at lower revision")
    dnf("clean", "packages")
    before = audit()
    dnf("upgrade", "tern")
    verify_installed()
    audit_transaction((audit() - before) | {"tern"})
    print("DNF upgrade from signed local Release 0.1.test passed")


def prior_upgrade():
    """Also test a real earlier stable release while COPR retains the signed RPM."""
    old = PLAN.get("previous")
    if not old:
        print("No earlier published fixture for this distro and architecture")
        return
    filename = old["nevra"] + ".rpm"
    url = BASE + f"{old['build']:08d}-tern/" + filename
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / filename
        try:
            with urlopen(url, timeout=150) as reply, path.open("wb") as stream:
                check(reply.url.startswith("https://"), "Insecure prior RPM redirect")
                while chunk := reply.read(1024 * 1024):
                    stream.write(chunk)
                    check(stream.tell() <= 512 * 1024 * 1024, "Unexpected prior RPM size")
        except HTTPError as exc:
            exc.close()
            if exc.code in (404, 410):
                print(f"::warning::Previous {filename} unavailable. Only lower test revision covered.")
                return
            raise
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        check(digest == old["sha256"], "Wrong digest of earlier published RPM")
        check(verify_signature(path, "/tmp/project.gpg") == PLAN["key"], "Wrong prior RPM key")
        query = "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}"
        check(run("rpm", "-qp", "--qf", query, path) == old["nevra"], "Wrong prior RPM identity")
        dnf("downgrade", str(path))
    check(run("rpm", "-q", "--qf", query, "tern") == old["nevra"], "Failed to install prior release")
    check(not run("rpm", "-V", "tern"), "Modified prior release")
    exercise(False, old)
    dnf("clean", "packages")
    before = audit()
    dnf("upgrade", "tern")
    verify_installed()
    audit_transaction((audit() - before) | {"tern"})
    check(SENTINEL.read_text().strip() == "keep me", "Lost data during version upgrade")
    result = f"DNF upgrade from signed {old['nevra']} to {PLAN['nevra']} passed"
    print(result, flush=True)
    (WORK / "upgrade-result").write_text(result)


def check_removed():
    check(not run("rpm", "-qa", "tern"), "Package still installed")
    audit()
    for path in [
        "/usr/bin/tern",
        "/usr/share/applications/so.stencil.tern.desktop",
        "/usr/share/applications/so.stencil.tern.url.desktop",
    ]:
        check(not os.path.lexists(path), f"Removal left {path}")
    check(not list(Path("/usr/share/icons/hicolor").glob("*/apps/so.stencil.tern.png")), "Stale icons")


def remove():
    dnf("remove", "tern")
    check_removed()
    check(SENTINEL.read_text().strip() == "keep me", "Uninstall deleted user data")
    print("Removal and user-data preservation passed")


def check_defaults():
    """Repeat the documented transaction in a second fresh root with distro defaults."""
    check(not (WORK / "lower.rpm").exists(), "Test fixture present in the default install root")
    install(defaults=True)
    prepare_user()
    repo = repository()
    dnf("upgrade", "tern", defaults=True)
    check(run("rpm", "-q", "tern") == PLAN["nevra"], "Wrong RPM after a current-version upgrade")
    check(not run("rpm", "-V", "tern"), "Changed files after a current-version upgrade")
    exercise(display="wayland-kwin")
    dnf("remove", "tern", defaults=True)
    check_removed()
    check(SENTINEL.read_text().strip() == "keep me", "Default uninstall deleted user data")
    run("dnf", "-y", "copr", "disable", PROJECT)
    check(repo not in run("dnf", "-q", "repolist", "--enabled"), "Repository still enabled")
    print("Fresh DNF install with default weak dependencies, update, remove and disable passed")


if __name__ == "__main__":
    {
        "prepare": prepare,
        "exercise": exercise,
        "upgrade": upgrade,
        "prior": prior_upgrade,
        "smoke": lambda: exercise(False),
        "remove": remove,
        "defaults": check_defaults,
    }[sys.argv[1]]()
