# Installed Tern tests on Enterprise Linux 10

This companion package contains only MIT-licensed test code, documentation and a record of the release RPMs verified before submission. It carries no terminal binaries, base operating system packages, keys or credentials. It belongs in an isolated [COPR subproject](https://docs.copr.fedorainfracloud.org/user_documentation.html#subprojects) with access to the parent Tern repository.

Mock installs the exact architecture and revision of Tern as a build requirement. The test compares the installed header and signature to those of the package verified against the project key, verifies installed files, checks the version, full upstream commit, ELF and desktop entries, and exercises PTY and graphical reattachment. A separate headless Mutter compositor runs with software rendering on a private session bus. Mutter and the bus are test dependencies only.

The native loader test checks nine core shared-library interfaces with immediate symbol resolution, including libraries opened dynamically by the desktop backend. Use the following command as a non-root user in a matching disposable test root with the test RPM installed.

```bash
/usr/libexec/tern-installed-tests/installed.py
```

## Preparing the test SRPM

Run from the packaging repository root on Fedora with Python 3.11+, GnuPG, RPM build tools, Podman, Git and the matching release tags. Use a fresh output directory. This command verifies the signed, published RPMs using a temporary, network-isolated RPM keyring in Fedora 45. The source RPM contains only the verification record and the test sources. No submission is automatic.

```bash
git fetch origin main --tags
out=$(mktemp -d)
python3 -B tests/installed/make-srpm.py "$out"
rpm -qp --requires "$out"/*.src.rpm
```

Use `--rehearse-stream` to prepare a native CentOS Stream test locally. For a test-only correction, pass a higher `--test-release N`. This changes only the test package revision. Do not change or resubmit the Tern package for a test-only fix.

The test runs offline as the unprivileged Mock build user. It has no privilege to remove, replace or upgrade system packages. The separate clean container suite tests the direct DNF plugin, upgrades, removal and user-data retention. Full RHEL lifecycle testing requires an entitled disposable environment.
