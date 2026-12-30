#!/usr/bin/env python3
"""Hold upstream's Cargo.lock immutable. Derive a Linux-only source overlay."""

import hashlib
import re
import tomllib
from pathlib import Path

WINDOWS = re.compile(
    r"windows_(?:i686|x86_64|aarch64)_(?:gnullvm|msvc|gnu)|winapi-(?:i686|x86_64)-pc-windows-gnu"
)
EXCLUSIONS = {
    "tiny-keccak": (
        "2.0.2",
        """
[dependencies]
crunchy = "0.2.2"
[features]
default = []
cshake = []
fips202 = ["keccak", "shake", "sha3"]
k12 = []
keccak = []
kmac = ["cshake"]
parallel_hash = ["cshake"]
sha3 = []
shake = []
sp800 = ["cshake", "kmac", "tuple_hash"]
tuple_hash = ["cshake"]
""",
    ),
    "webview2-com-sys": (
        "0.39.1",
        """
[dependencies.windows]
version = "0.62"
features = ["Win32_Foundation", "Win32_Globalization", "Win32_System_Com",
            "Win32_System_Ole", "Win32_System_Variant", "Win32_System_WinRT",
            "Win32_UI_WindowsAndMessaging"]
[dependencies.windows-core]
version = "0.62"
[build-dependencies.thiserror]
version = "2"
""",
    ),
    "to_method": ("1.1.0", ""),
}


def overlay():
    lock = Path("Cargo.lock").read_text()
    root = Path("rpm-inputs")
    root.mkdir(exist_ok=True)
    patches = ["[patch.crates-io]"]
    derived = []
    entries = lock.split("[[package]]")
    for block in entries[1:]:
        item = tomllib.loads(block)
        name, version = item["name"], item["version"]
        source = item.get("source")
        if source == "registry+https://github.com/rust-lang/crates.io-index":
            if not re.fullmatch("[0-9a-f]{64}", item.get("checksum", "")):
                raise ValueError(f"Missing crate digest for {name}")
        elif source and not re.fullmatch(
            r"git\+https://github\.com/(?:stencil-hq/etude|can1357/oh-my-pi)#[0-9a-f]{40}", source
        ):
            raise ValueError(f"Review source of {name}")
        if name in EXCLUSIONS or WINDOWS.fullmatch(name):
            expected, extra = EXCLUSIONS.get(name, (version, ""))
            if (
                expected != version
                or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
                or item.get("source") != "registry+https://github.com/rust-lang/crates.io-index"
                or not re.fullmatch("[0-9a-f]{64}", item["checksum"])
            ):
                raise ValueError(f"Review exclusions before updating {name} {version}")
            dest = root / f"{name}-{version}"
            dest.mkdir()
            cargo = f'[package]\nname="{name}"\nversion="{version}"\nedition="2021"\nlicense="MIT"\n[lib]\npath="lib.rs"\n'
            (dest / "Cargo.toml").write_text(cargo + extra)
            if name == "to_method":
                code = (Path(__file__).resolve().parents[1] / "packaging/to_method.rs").read_text()
            else:
                # Metadata only for Cargo's cross-platform resolution. Never link a stub.
                code = (
                    'compile_error!("Excluded from Tern Linux builds. Review the dependency graph.");\n'
                )
            (dest / "lib.rs").write_text(code)
            patches.append(f'rpm_override_{len(patches)} = {{ package = "{name}", path = "{dest}" }}')
            block = re.sub(r'^(?:source|checksum) = "[^"]+"\n', "", block, flags=re.MULTILINE)
        derived.append(block)
    new_lock = "[[package]]".join([entries[0], *derived])
    (root / "Cargo.lock").write_text(new_lock)
    (root / "upstream-lock.sha256").write_text(
        hashlib.sha256(lock.encode()).hexdigest() + "  Cargo.lock\n"
    )
    (root / "overrides.toml").write_text("\n".join(patches) + "\n")
    with Path(".cargo/config.toml").open("a") as config:
        config.write("\n" + (root / "overrides.toml").read_text())


if __name__ == "__main__":
    overlay()
