#!/usr/bin/env bash
# Offline, throwaway upgrade fixture. No keys from the builder or COPR.
set -euo pipefail
umask 077
[[ $1 =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
mkdir -p SOURCES gnupg
export GNUPGHOME="$work/gnupg"
# Rawhide checks vendor changes on upgrade. Preserve the verified RPM's
# vendor while keeping the offline fixture and signing key distinguishable.
vendor=$(cat /exchange/payload/vendor)
[[ "$vendor" == "Fedora Copr - user greg-at-redhat" ]]
for source in tern LICENSE THIRD-PARTY-NOTICES.txt PACKAGING-LICENSE; do
    cp "/exchange/payload/$source" SOURCES/
done
cat > lower.spec <<'SPEC'
%global debug_package %{nil}
%global __os_install_post %{nil}
Name: tern
Version: %{tested_version}
Release: 0.1.test
Summary: Unpublished downgrade fixture for DNF upgrade tests
License: %{tested_license}
Vendor: %{tested_vendor}
Packager: Temporary Tern RPM test <test@example.invalid>
Source0: tern
Source1: LICENSE
Source2: THIRD-PARTY-NOTICES.txt
Source3: PACKAGING-LICENSE
%description
Test-only lower release containing the same installed executable.
%install
install -Dm0755 %{SOURCE0} %{buildroot}%{_bindir}/tern
install -Dm0644 -t %{buildroot}%{_licensedir}/tern %{SOURCE1} %{SOURCE2} %{SOURCE3}
%files
%{_bindir}/tern
%license %{_licensedir}/tern
SPEC
rpmbuild -bb --quiet --define "_topdir $work" --define "_rpmformat 4" \
    --define '_binary_payload w2.zstdio' --define "tested_version $1" \
    --define "tested_vendor $vendor" \
    --define "tested_license $(cat /exchange/payload/license-id)" lower.spec
gpg --batch --pinentry-mode loopback --passphrase '' --quick-generate-key \
    'Temporary Tern RPM test <test@example.invalid>' rsa3072 sign 1d > /dev/null 2>&1
fingerprint=$(gpg --batch --with-colons --list-keys 2>/dev/null | awk -F: '$1=="fpr" && !found {print $10; found=1}')
[[ $fingerprint =~ ^[A-F0-9]{40}$ ]]
gpg --batch --armor --export "$fingerprint" > /exchange/lower.asc
rpmsign --define "_openpgp_sign_id $fingerprint" --addsign RPMS/*/tern-*.rpm
cp RPMS/*/tern-*.rpm /exchange/lower.rpm
chmod 0644 /exchange/lower.{asc,rpm}
