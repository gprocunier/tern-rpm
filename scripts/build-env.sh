#!/usr/bin/env bash
# Source from both RPM phases. The SRPM host never determines the output ABI.
set -euo pipefail
case $1 in
    x86_64|aarch64) target=$1-unknown-linux-gnu ;;
    *) echo "Unsupported RPM target" >&2; exit 1 ;;
esac
[[ $(uname -m) == "$1" ]] || { echo 'Native workers required' >&2; exit 1; }
unset GITHUB_SHA RUSTFLAGS RUSTC_WRAPPER CARGO_ENCODED_RUSTFLAGS CARGO_BUILD_TARGET
unset CFLAGS CXXFLAGS CPPFLAGS LDFLAGS RUSTC RUSTDOC
export TERN_VERSION="$2" TERN_BUILD_COMMIT="$3"
export PATH="$PWD/rpm/rust/bin:/usr/bin:/bin"
export CARGO_HOME="$PWD/rpm/cargo" CARGO_NET_OFFLINE=true CARGO_INCREMENTAL=0
export CARGO_RESOLVER_LOCKFILE_PATH="$PWD/rpm-inputs/Cargo.lock"
# Trim peak RSS. Keep the shipping cfg, release profile and CPU baseline.
export CARGO_PROFILE_CI_LTO=off CARGO_PROFILE_CI_DEBUG=0
jobs=$4
if ((jobs > 4)); then jobs=4; fi
export CARGO_BUILD_JOBS="$jobs"
export LC_ALL=C.UTF-8
sha256sum -c rpm-inputs/upstream-lock.sha256
rustc -vV | grep -Fx "host: $target"
