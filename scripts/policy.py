#!/usr/bin/env python3
"""Record and verify inputs that need a distribution rights review."""

import argparse
import json
import re
import tomllib
from collections import defaultdict
from pathlib import Path

from trust import ROOT, digest, require

POLICY = ROOT / "packaging/license-policy.json"
CRATES = Path("rpm-crates")
# These crates ship unused Windows/test/WebAssembly objects. Remove only those
# files, after verifying their individual hashes. Cargo.lock stays immutable.
PRUNE = {"ring", "vcpkg", "libloading", "wit-bindgen"}
OBJECTS = {
    ".a",
    ".lib",
    ".dll",
    ".o",
    ".obj",
    ".exe",
    ".so",
    ".wasm",
    ".dylib",
    ".class",
    ".jar",
    ".msi",
    ".apk",
    ".pdb",
    ".node",
    ".deb",
    ".rpm",
}


def inventory(prune=False):
    licenses = defaultdict(set)
    assets = {}
    count = 0
    for parent in [CRATES, Path("vendor"), Path("rpm-inputs")]:
        for manifest in sorted(parent.glob("*/Cargo.toml")):
            directory = manifest.parent
            package = tomllib.loads(manifest.read_text())["package"]
            name = package["name"]
            license_id = package.get("license")
            require(isinstance(license_id, str) and license_id, f"Review licensing of {name}")
            licenses[name].add(license_id)
            if parent != CRATES:
                continue
            index = directory / ".cargo-checksum.json"
            entries = json.loads(index.read_text())
            removed = []
            for path, expected in entries["files"].items():
                file = directory / path
                require(
                    ".." not in Path(path).parts
                    and not Path(path).is_absolute()
                    and not file.is_symlink()
                    and file.is_file(),
                    "Unexpected vendor path",
                )
                if file.suffix.lower() in OBJECTS:
                    require(
                        prune and name in PRUNE and digest(file) == expected,
                        f"Review bundled object {name}/{path}",
                    )
                    file.unlink()
                    removed.append(path)
            if removed:
                for path in removed:
                    del entries["files"][path]
                index.write_text(json.dumps(entries, sort_keys=True, separators=(",", ":")))
                count += len(removed)
    if prune:
        print(f"Removed {count} non-Linux/test objects from locked crate sources")
    require(len(licenses) > 600, "Missing vendor inputs")
    notice = Path("THIRD-PARTY-NOTICES.txt").read_text()
    for section in [
        "TERN THIRD-PARTY NOTICES",
        "RUST CRATE LICENSES",
        "SOURCE NOTICE: lib/fonts-symbols/",
        "SOURCE NOTICE: app/tern-icons/",
    ]:
        require(section in notice, f"Missing notice {section}")
    # Gate changes to the rights statements and the actual embedded fonts.
    for path in re.findall(r"^SOURCE NOTICE: (.+)$", notice, re.MULTILINE):
        file = Path(path)
        require(not file.is_absolute() and ".." not in file.parts and file.is_file(), "Bad notice path")
        if not path.startswith(("tools/android/", "tools/build/conpty/")):
            assets[path] = digest(file)
    require(
        tomllib.loads(Path("Cargo.toml").read_text())["workspace"]["package"]["license"] == "MIT",
        "Review upstream workspace license",
    )
    for path in Path(".").rglob("*"):
        if path.parts[0] in ("rpm-inputs", "rpm-crates", "target", ".git") or not path.is_file():
            continue
        if path.suffix.lower() in OBJECTS:
            raise ValueError(f"Review upstream binary {path}")
        if path.suffix.lower() in (".ttf", ".otf", ".woff", ".woff2") or (
            re.search(r"^(?:license|copying|notice)(?:$|[.-])", path.name, re.IGNORECASE)
        ):
            assets[path.as_posix()] = digest(path)
        if path.name == "Cargo.toml":
            package = tomllib.loads(path.read_text()).get("package", {})
            require(
                package.get("license", "MIT")
                in (
                    {"workspace": True},
                    "MIT",
                    "MIT OR Apache-2.0",
                    "MIT/Apache-2.0",
                    "Apache-2.0 OR MIT",
                ),
                f"Review package licensing in {path}",
            )
    require("LICENSE" in assets and "app/tern-icons/NOTICE.md" in assets, "Missing core asset rights")
    # Pin the reviewed Octicons artwork and our replacements for both GitLab marks.
    for name in ("github", "gitlab", "provider-gitlab-duo"):
        file = Path(f"app/tern-icons/svg/{name}.svg")
        if file.is_file():
            assets[file.as_posix()] = digest(file)
    return {
        "notices_and_fonts": assets,
        "crate_licenses": {pkg: sorted(ids) for pkg, ids in licenses.items()},
    }


def compare(actual, reviewed):
    for key in ("notices_and_fonts", "crate_licenses"):
        known = reviewed[key]
        different = sorted(k for k, value in actual[key].items() if known.get(k) != value)
        if key == "notices_and_fonts":
            different += sorted(known.keys() - actual[key].keys())
        require(not different, f"Manual licensing review needed for {key}: {different[:15]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prune", action="store_true")
    parser.add_argument("--inventory", action="store_true", help="emit review data, never approve it")
    args = parser.parse_args()
    found = inventory(args.prune)
    if args.inventory:
        print(json.dumps(found, indent=2, sort_keys=True))
    else:
        compare(found, json.loads(POLICY.read_text()))
        print(f"Distribution policy matches {len(found['crate_licenses'])} crate names")
