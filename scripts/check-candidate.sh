#!/usr/bin/env bash
# Inside a disposable read-only checkout in a Fedora runner.
set -euo pipefail
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
desktop-file-validate packaging/*.desktop
python3 -B scripts/check-licenses.py
# Check the binary requirements separately from the common SRPM's build dependencies.
rpmspec -q --requires tern.spec > "$out/fedora-requires"
grep -Fx 'libwebkit2gtk-4.1.so.0()(64bit)' "$out/fedora-requires"
rpmspec --define 'rhel 10' -q --requires tern.spec > "$out/el10-requires"
if grep -Ei 'epel|webkit|wpe' "$out/el10-requires"; then
    echo "Unavailable EL 10 dependency" >&2
    exit 1
fi
make -f .copr/Makefile srpm spec="$PWD/tern.spec" outdir="$out"
set -- "$out"/*.src.rpm
[[ $# == 1 && -f $1 ]]
rpm -qp --queryformat '%{NAME} %{VERSION}-%{RELEASE}\n' "$1"
rpmlint tern.spec "$1"
expected=$(rpmspec -q --srpm --qf '%{NAME}-%{VERSION}-%{RELEASE}' tern.spec)
[[ $(rpm -qp --qf '%{NAME}-%{VERSION}-%{RELEASE}' "$1") == "$expected" ]]
rpm -qp --requires "$1" > "$out/build-requires"
if grep -Ei 'epel|webkit|libwpe' "$out/build-requires"; then
    echo "Unexpected build dependency" >&2
    exit 1
fi
mkdir "$out/sources"
(cd "$out/sources" && rpm2cpio "$1" | cpio --quiet -id)
(cd "$out/sources" && sha256sum -c "$OLDPWD/verification/toolchain.sha256")
cmp tern.spec "$out/sources/tern.spec"
cmp el10-browser.patch "$out/sources/el10-browser.patch"
bash scripts/unpack-rust.sh "$out/sources" "$out/rust" "$(uname -m)"
"$out/rust/bin/rustc" --test --edition 2021 packaging/to_method.rs -o "$out/conversions"
"$out/conversions"
