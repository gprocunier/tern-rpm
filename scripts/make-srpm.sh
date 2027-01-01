#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd -P)
spec=$(realpath "$1")
[[ $spec == "$root/tern.spec" && ! -L $root/tern.spec ]]
mkdir -p "$2"
out=$(realpath "$2")
top=$(mktemp -d)
trap 'rm -rf -- "$top"' EXIT
umask 022
unset GH_TOKEN GITHUB_TOKEN GITHUB_SHA RUSTFLAGS CARGO_ENCODED_RUSTFLAGS CARGO_BUILD_TARGET
export PYTHONDONTWRITEBYTECODE=1 GIT_TERMINAL_PROMPT=0 LC_ALL=C.UTF-8
mkdir -p "$top"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS,rpm/verification}
sources="$top/SOURCES"
cd "$root"
python3 scripts/source.py "$spec" "$sources"
commit=$(<"$sources/commit")
date=$(<"$sources/date")
python3 scripts/toolchain.py "$date" "$sources"
bash scripts/unpack-rust.sh "$sources" "$top/rust" "$(uname -m)"
export PATH="$top/rust/bin:$PATH" CARGO_HOME="$top/cargo" CARGO_NET_RETRY=5
export CARGO_NET_GIT_FETCH_WITH_CLI=false CARGO_INCREMENTAL=0
export CARGO_HTTP_TIMEOUT=180
cp rpm-ownership.patch el10-browser.patch "$sources/"
cp -a verification/. "$top/rpm/verification/"
cp "$sources/channel-rust-nightly.toml" "$top/rpm/verification/"
cp -a packaging "$top/rpm/"
cp stencil-release.pem LICENSE "$top/rpm/"
mkdir -p "$top/rpm/scripts"
cp scripts/{trust.py,policy.py,smoke.py,unpack-rust.sh,build-env.sh} "$top/rpm/scripts/"
cd "$top"
tar --no-same-owner -xf "$sources/tern-$commit-linux.tar"
cd "tern-$commit"
patch --dry-run --fuzz=0 -p1 < "$sources/rpm-ownership.patch"
patch --dry-run --fuzz=0 -p1 < "$sources/el10-browser.patch"
bash "$root/packaging/test-fixtures.sh" --dry-run
python3 "$root/scripts/linux-inputs.py"
export CARGO_RESOLVER_LOCKFILE_PATH="$PWD/rpm-inputs/Cargo.lock"
# Shallow Git checkouts still resolve exactly the commit IDs in the lock.
cargo -Zgit=shallow-deps vendor --locked --versioned-dirs rpm-crates \
    > rpm-inputs/vendor.toml 2>"$top/vendor.log" || { tail -25 "$top/vendor.log" >&2; exit 1; }
python3 "$root/scripts/policy.py" --prune
cat rpm-inputs/vendor.toml >> .cargo/config.toml
sha256sum -c rpm-inputs/upstream-lock.sha256
for arch in x86_64 aarch64; do
    cargo tree --frozen -p tern --no-default-features --features tern/luau-jit,tern/devtools \
        --target "$arch-unknown-linux-gnu" -e normal,build --prefix none --format '{p}|{l}' \
        | sed -e "s| ($PWD/[^)]*)||g" -e 's/ (\*)$//' | LC_ALL=C sort -u \
        > "$top/rpm/verification/$arch.dependencies"
done
pack=(tar --sort=name --format=gnu --mtime=@0 --owner=0 --group=0 --numeric-owner --mode='u+rwX,go+rX,go-w')
"${pack[@]}" -cf - rpm-crates rpm-inputs | zstd -q -T2 -5 -o "$sources/tern-vendor.tar.zst"
cd "$sources"
sha256sum tern-vendor.tar.zst rpm-ownership.patch el10-browser.patch > "$top/rpm/verification/prepared.sha256"
cd "$top"
"${pack[@]}" -cf - rpm | gzip -n > "$sources/tern-packaging.tar.gz"
cp "$spec" SPECS/tern.spec
rpmbuild -bs --define "_topdir $top" --define '_source_payload w3.zstdio' "$top/SPECS/tern.spec"
cp "$top"/SRPMS/*.src.rpm "$out/"
