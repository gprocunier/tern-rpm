#!/usr/bin/env bash
# Called only after checking the pinned hashes. Do not run archive installers.
set -euo pipefail
sources=$1
dest=$2
case $3 in
    x86_64|aarch64) target=$3-unknown-linux-gnu ;;
    *) echo "Unsupported Rust target" >&2; exit 1 ;;
esac
mkdir -p "$dest"
for component in cargo rustc rust-std; do
    archive="$component-nightly-$target"
    payload="$component"
    if [[ $component == rust-std ]]; then payload="rust-std-$target"; fi
    tar --no-same-owner --strip-components=2 -C "$dest" \
        -xf "$sources/$archive.tar.xz" "$archive/$payload"
done
"$dest/bin/rustc" -vV | grep -Fx "host: $target"
"$dest/bin/cargo" --version
