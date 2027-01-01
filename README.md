# Stencil Tern RPMs

[Tern](https://stencil.so/tern) is a multiplexing terminal from [stencil-hq/tern](https://github.com/stencil-hq/tern). This independent packaging project builds the same **stable release from source** on Fedora 45, Fedora Rawhide, CentOS Stream 10 and RHEL 10, on x86_64 and aarch64.

Check [COPR builds](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/builds/) and [per-target verification](https://github.com/gprocunier/tern-rpm/actions/workflows/update-upstream.yml) before installing. A successful build alone says nothing about the DNF transaction. [targets.txt](targets.txt) is the authoritative list. The workflow derives its matrix from this file and compares it to the [project](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/).

The [1.0.8-1 verification report](docs/verification-1.0.8-1.md) links the eight signed RPMs, native build logs and installation tests, including upgrades from [1.0.7-1](docs/verification-1.0.7-1.md). Both architectures passed [native RHEL 10 installation, shell and Wayland tests](docs/verification-1.0.8-1.md#native-rhel-installation) in COPR. The hosted RHEL jobs remain red because direct COPR plugin use, upgrades and removal have only been verified in UBI 10 for these RPMs. [Full RHEL verification](#local-development) requires an entitled environment.

## Installation

Install the COPR plugin for your distribution if it is missing.

```bash
# Fedora, DNF 5
sudo dnf install dnf5-plugins

# CentOS Stream and RHEL, DNF 4
sudo dnf install dnf-plugins-core
```

Enable **one** matching chroot. Choose the command for your distribution. Use a registered RHEL system with BaseOS and AppStream for RHEL.

```bash
# Fedora 45
sudo dnf copr enable greg-at-redhat/tern "fedora-45-$(uname -m)"
# Fedora Rawhide
sudo dnf copr enable greg-at-redhat/tern "fedora-rawhide-$(uname -m)"
# CentOS Stream 10
sudo dnf copr enable greg-at-redhat/tern "centos-stream-10-$(uname -m)"
# RHEL 10
sudo dnf copr enable greg-at-redhat/tern "rhel-10-$(uname -m)"
```

For example, on RHEL 10 aarch64 the explicit command is `sudo dnf copr enable greg-at-redhat/tern rhel-10-aarch64`. Check the proposed repository, the [project signing key](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/pubkey.gpg) and the transaction. The repository base is `https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/CHROOT/` with your exact chroot substituted. Leave signature checks enabled. Compare the full fingerprint with the [pinned key](tests/project-key.fingerprint) before accepting it. This project uses `887DDECF97EEE3AAA8609E8B4129ED104A382C0F`.

```bash
sudo dnf install tern
dnf info --installed tern
rpm -V tern
/usr/bin/tern --version
/usr/bin/tern
```

### Web links and browser blocks

**Fedora 45 and Rawhide.** Starting with `1.0.8-2`, installing or upgrading Tern pulls in [WebKitGTK 4.1](https://packages.fedoraproject.org/pkgs/webkitgtk/webkit2gtk4.1/) even with weak dependencies disabled. The RPM requires `libwebkit2gtk-4.1.so.0()(64bit)` because Tern loads it dynamically. If a running window already reported a missing web engine, run `tern restart` after upgrading. The session daemon keeps the shells running.

**CentOS Stream 10 and RHEL 10.** [RHEL 10 removed WebKitGTK](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/pdf/10.0_release_notes/Red_Hat_Enterprise_Linux-10-10.0_Release_Notes-en-US.pdf#page=155). BaseOS and AppStream provide neither engine that Tern supports. The [EL 10 patch](el10-browser.patch) defaults web links to the system browser and respects an existing link preference. A desktop browser and `xdg-utils` are needed for external links. Embedded browser blocks and browser automation remain unavailable with the standard EL repositories.

## Update and removal

Use `sudo dnf upgrade tern`. Save work before quitting any active shells. Use `sudo dnf remove tern` to remove the package. To stop using the repository, run `sudo dnf copr disable greg-at-redhat/tern`. These operations leave user settings and data in your home directory.

The RPM owns `/usr/bin/tern`, hicolor icons, a launcher and a hidden `tern:` link handler. It leaves your default browser, terminal, file manager and text editor alone. The package suppresses first-run registration and local command links, blocks `tern register` and prevents the application updater from replacing the binary. Sharing, reconnecting hosts, crash submission and automatic tool updates default to off. The RPM starts no services and installs no agents. Tern can start its local per-user session daemon when you open it.

If you previously installed the tarball, quit that copy and inspect `type -a tern`, your application menu and `~/.local/share/applications/so.stencil.tern*.desktop`. Use the old installation's unregister command if appropriate. Retire only links and launchers you recognize as belonging to the old copy. A user-local binary or desktop entry can shadow the system one. No RPM scriptlet edits your home directory.

## Provenance and build method

1. [The updater](scripts/update-upstream.py) filters [all release pages](https://github.com/stencil-hq/tern/releases) for published stable `vMAJOR.MINOR.PATCH` versions, compares numeric components, and resolves both the old and the proposed tags to commits. A downgrade or moved tag stops publication.
2. [trust.py](scripts/trust.py) verifies the exact bytes `stencil.build-manifest.v1\n` followed by the untouched manifest using RSA PKCS#1 v1.5 and SHA-256. The [pinned public key](stencil-release.pem) was reviewed against [install.sh](https://github.com/stencil-hq/tern/blob/v1.0.7/install.sh) and [signed.rs](https://github.com/stencil-hq/tern/blob/v1.0.7/app/tern/src/signed.rs). The SHA-256 of its DER SubjectPublicKeyInfo is `180505705a13dba0720635eca51042e9c266734d6a060a3b36732fb2d5e97ad2`. Product, channel, version, exact source commit, signature and record format must match. The installer is never executed.
3. The manifest authenticates the source reference. The spec separately pins the SHA-256 of `https://codeload.github.com/stencil-hq/tern/tar.gz/COMMIT` and the normalized Linux source archive. Source preparation checks both, the upstream key set, the release feature flags and the toolchain date. It verifies the official [Rust distribution key](https://static.rust-lang.org/rust-key.gpg.ascii) fingerprint `108F66205EAEB0AAA8DD5E1C85AB96E6FA1BE5FE`, the signed dated channel and six SHA-256 pins for Cargo, rustc and rust-std. Only the target compiler is extracted in the binary build. No Tern binaries are downloaded.
4. [The SRPM entry point](.copr/Makefile) prepares one SRPM with both architectures' inputs. [make-srpm.sh](scripts/make-srpm.sh) runs `cargo vendor --locked`, validates both target graphs offline, tests patch applicability and stores the signed release, notices, dependency inventories and verification material alongside the build inputs. The upstream lock and Stencil's patches stay intact. The binary build rechecks the inputs and uses `--offline --locked`.
5. [tern.spec](tern.spec) selects the native GNU/Linux target from the RPM architecture. It sets `TERN_VERSION` without `v` and `TERN_BUILD_COMMIT` from the upstream pin. It follows [the release script](https://github.com/stencil-hq/tern/blob/v1.0.8/tools/build/package-tern.sh) with `--no-default-features --features tern/luau-jit,tern/devtools --profile ci`. The downstream build limits Cargo to four jobs, limits the main crate's compiler frontend, omits debug tables and disables LTO for builder memory. It keeps the shipping configuration and strips the executable. It never uses a packaging SHA or workstation CPU tuning.

### Dependency and redistribution review

The [COPR eligibility rules](https://docs.copr.fedorainfracloud.org/user_documentation.html#what-i-can-build-in-copr) apply to build inputs as well as installed files. The source RPM includes the Rust sources, including MPL-2.0 components, and both architecture dependency inventories. Find it in the corresponding [COPR build results](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/builds/). The RPM installs `LICENSE`, `THIRD-PARTY-NOTICES.txt` and `PACKAGING-LICENSE` under `/usr/share/licenses/tern/`. Use `rpm -qd tern` for the installed dependency inventory.

- The upstream code and packaging are MIT licensed. The spec also accounts for bundled libraries, data, grammars, fonts and artwork. `LicenseRef-Fedora-UltraPermissive` matches [Fedora’s entry for the SublimeHQ Packages grant](https://forge.fedoraproject.org/legal/fedora-license-data/src/commit/7d596349a19b469525b68f3522e8ff60d998af1b/UltraPermissive.txt#L397-L407) in `lib/syntax/src/syntaxes/licenses/sublimehq-Packages-LICENSE.txt` reproduced in the notices. OFL, Bitstream Vera and LPPL cover fonts, including Latin Modern Math under GUST. Icon glyphs include CC BY 4.0 artwork. CC0 applies to content such as Git ignore templates. The Linux tar replaces provider logos outside the documented LobeHub list with the original generic [provider icon](packaging/provider.svg).
- [linux-inputs.py](scripts/linux-inputs.py) generates a Linux resolution overlay using the pinned Cargo lockfile-path setting. The derived lock changes only the source and checksum of the explicit local paths. The unsupported Windows import libraries, WebView2 bindings and unused CC0-only `tiny-keccak` are excluded. Metadata-only replacements deliberately cannot compile. The required CC0-only `to_method` is replaced by [two independently implemented MIT conversion methods](packaging/to_method.rs) using standard Rust traits. For dual-licensed crates the build uses the allowed alternative. Non-Linux objects and test binaries in four source crates are pruned only after checksum verification.
- The 1.0.8 inventory also pins the [MIT licensed Octicons GitHub mark](https://github.com/primer/octicons/blob/b5a1530f441e5b2f7b3c874fe669c5d0d1838d9c/icons/mark-github-16.svg). The copyright and permission notice is in `THIRD-PARTY-NOTICES.txt`. The GitLab derivative lacks clear redistribution terms in that inventory, so the Linux source uses the generic icon for it as well.
- [policy.py](scripts/policy.py) compares license declarations, notices and font digests to the [reviewed inventory](packaging/license-policy.json). Unexpected changes require review. Inspect new texts and actual inputs against [Fedora's license data](https://docs.fedoraproject.org/en-US/legal/allowed-licenses/) before updating the inventory. Never approve a new inventory solely because it was generated.
- Native EL builds target the original CentOS Stream and RHEL chroots. No external build repos are configured. The monitor checks the actual build log for EPEL and distinguishes CRB or CodeReady Builder metadata from package transactions. Runtime tests allow only BaseOS, AppStream and this COPR on EL. Wayland, EGL and Mesa software rendering are explicit runtime requirements. X11 keyboard integration and optional system helpers are weak dependencies.

### Tests and limitations

`%check` runs the downstream conversion test, the upstream `stencil-term` library tests, desktop validation and an unprivileged shell and session test before the native build can pass. Versions 1.0.7 and 1.0.8 omit `screen-tss5.bin` and `history-tsh3.bin` from the repository. [The fixture guard](packaging/test-fixtures.sh) excludes exactly the three tests in that unchanged legacy snapshot module only while both fixtures are missing. A partial fixture set or unreviewed module change fails. Both files restore full coverage. The Bash alias test clears the distro's extra prompt hook in the test fixture. It retains the original hostile alias assertions.

The verification matrix uses separate native Linux x86_64 and Arm64 runners. Each job checks the build ID, tag, target state, RPM metadata and full build logs (including the native compiler, locked offline flags, release commit and tests), then starts a fresh image, explicitly selects the chroot and checks the COPR key, signature, DNF origin of Tern and every new EL dependency, NEVRA, ELF machine, full commit, desktop entries and runtime dependencies. An unprivileged test user starts a shell, detaches and reconnects to the same process.

Each target gets two isolated Wayland tests. Weston exercises the minimal installation. KDE KWin exercises the default installation in a separate root with its own user, sockets and caches. Each test requires a rendered frame, shell output, a second window and reattachment to the same shell PID. On Fedora, both tests also check the installed browser requirement and provider, open a local HTML file in a native Tern browser block and wait for JavaScript to change the page title. On EL 10, both tests check that Tern directs a web link to the default browser before trying to load it. The [Fedora 45 helper](tests/Helperfile) keeps compositor dependencies out of the client root. KWin runs on a virtual display with all Linux capabilities dropped. The helper uses a byte-checked copy of KWin without the original scheduling capability. Coverage is limited to software rendering. Full Plasma integration and physical GPUs are outside these checks.

The `make_srpm` results can put only the local `rpmbuild -bs` step in `build.log.gz`. Verification reads `builder-live.log.gz` and `root.log.gz` together for the source and binary steps. DNF metadata may refer to a Pulp `Packages/t/` path or a per-build directory. The verifier checks the exact location for the selected chroot and compares the SHA-256 of the file fetched by DNF with the signed artifact in the specific build directory. Neither the downloaded reference file nor cached RPMs are passed to the clean root.

Each job uses two independent containers made from the same freshly pulled image. The first disables weak dependencies to exercise the core package through graphical launch and upgrade. The second has no access to the upgrade fixture or its signing key. It uses the distribution's normal weak dependency policy for `dnf install tern`, checks a current-version `dnf upgrade tern`, removes the RPM and disables the project. Both installations must pass the same key, signature, digest, origin, repository and dependency checks.

Upgrade coverage always includes an unpublished, locally signed lower `Release: 0.1.test` of the same executable, made in a disposable offline helper, followed by a normal DNF upgrade from COPR. The fixture retains the verified RPM’s Vendor field so Rawhide’s vendor policy applies to an ordinary same-vendor upgrade. Its packager and temporary signing key identify the fixture as a local test. No test package or test signing key is published.

When COPR retains a [recorded earlier release](tests/fixtures/) for the same target and distro release, the first container also checks a real upgrade. It selects the newest earlier RPM, including an earlier packaging revision of the same upstream version. It verifies the prior upstream manifest, RPM digest, signature, project key and identity before downgrading. It runs the old shell test, clears the cache, upgrades through DNF and verifies the new binary and preserved user data. A missing archive is reported separately. Invalid signatures, wrong digests and network outages fail the job.

The RHEL COPR builds run in the selected RHEL chroots. The [installed tests](tests/installed/) can also load the signed release in fresh native RHEL roots after publication. The monitor checks results from the exact parent build and compares the installed RPM header with the one DNF downloaded. Hosted lifecycle checks use UBI 10 in the absence of an entitled RHEL image. **UBI results stay incomplete for the full RHEL lifecycle.** To complete those operations, use an authorized native environment on each architecture with an entitled image and the corresponding RHEL BaseOS and AppStream repositories. Keep subscription material out of this repository and public jobs.

## Local development

Use Fedora with Python 3.11 or later, Git, GNU Make, RPM build tools, GNU tar, OpenSSL, GnuPG, curl, gzip, xz and zstd. The build obtains its own verified Rust toolchain. Build in a disposable working tree with adequate free disk and RAM. Native compilation of the large application crate can require more than 15 GiB of memory plus swap. The following commands start at the repository root.

```bash
sudo dnf install git-core make rpm-build rpmlint python3 openssl gnupg2 curl gcc fedora-license-data \
  tar gzip xz zstd patch desktop-file-utils findutils diffutils cpio
python3 -B -m unittest discover -s tests -v
desktop-file-validate packaging/*.desktop
python3 -B scripts/check-licenses.py
rpmlint tern.spec
out=$(mktemp -d)
make -f .copr/Makefile srpm spec="$PWD/tern.spec" outdir="$out"
rpm -qp --queryformat '%{NAME} %{VERSION}-%{RELEASE}\n' "$out"/*.src.rpm
rpmlint "$out"/*.src.rpm
```

With an already configured [Mock](https://rpm-software-management.github.io/mock/) installation and a matching native worker, use a clean root to rebuild. Select the correct local profile, which can differ from the COPR chroot spelling. Use only authorized RHEL configurations.

```bash
mock -r "fedora-45-$(uname -m)" --clean
mock -r "fedora-45-$(uname -m)" --rebuild "$out"/*.src.rpm
```

The test fixtures live in `tests/fixtures/`, desktop and source adjustments in `packaging/` and signature material in `verification/`. Generated archives, working roots and RPMs stay outside Git.

The local linter reports no binary errors. Source0 through Source2 are generated files. The URL warnings refer to those local names and may appear twice when linting both the spec and SRPM. The normalized Linux tar stays uncompressed for a stable hash inside the compressed SRPM. The vendor tar uses Zstandard, which this rpmlint version flags as an inconsistent extension. The Fedora preflight installs glibc-langpack-en so that rpm can set its locale. No warnings are suppressed.

To repeat one target’s verification from a clean checkout of `main` with the relevant Git tags, use a native machine with Podman (or set `ENGINE=docker`). The command resolves the build ID from the tagged commit. It never submits a build.

```bash
git fetch origin main --tags
tag=$(python3 scripts/update-upstream.py --current-tag)
ENGINE=podman python3 scripts/reconcile.py "$tag" --verify fedora-45-x86_64
```

Substitute any active chroot matching the machine’s architecture. A RHEL target runs UBI 10 by default and returns status 2 after successful UBI tests to keep the missing RHEL result visible. For full verification on an authorized RHEL worker, set `RHEL_TEST_IMAGE` to a pullable full RHEL 10 image with access to the matching RHEL 10 BaseOS and AppStream repos. Keep subscription data out of public images, workflows and Git. Run this command on each architecture after exporting the image name.

```bash
: "${RHEL_TEST_IMAGE:?Export an authorized full RHEL 10 image name}"
tag=$(python3 scripts/update-upstream.py --current-tag)
ENGINE=podman python3 scripts/reconcile.py "$tag" --verify "rhel-10-$(uname -m)"
```

Optional development checks with Ruff, ShellCheck and actionlint are `ruff check scripts tests`, `ruff format --check scripts tests`, `shellcheck -x scripts/*.sh tests/*.sh packaging/*.sh` and `actionlint .github/workflows/update-upstream.yml`.

## Release and recovery

[GitHub Actions](.github/workflows/update-upstream.yml) checks at **00:23, 06:23, 12:23 and 18:23 UTC** (`23 */6 * * *`). [GitHub may delay scheduled events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). Manual dispatch uses the same serialized workflow on `main`. A scheduled check after 45 days without commits can create an empty maintenance commit without triggering an RPM rebuild.

```bash
gh workflow run update-upstream.yml -R gprocunier/tern-rpm --ref main
gh run list -R gprocunier/tern-rpm --workflow update-upstream.yml --limit 5
gh run watch RUN_ID -R gprocunier/tern-rpm --exit-status
copr-cli watch-build BUILD_ID
```

Read-only discovery and preflight jobs test the candidate before a small write job reconstructs the approved spec and material, compares the tested tree and rechecks the branch. The writer never executes upstream code. It publishes the immutable `tern-VERSION-RELEASE` tag and any version update atomically. The [package-scoped create webhook](https://docs.copr.fedorainfracloud.org/user_documentation.html#webhooks) triggers the native builds. No push hook, COPR API token or always-on workstation is involved.

For an upstream update the numeric release resets to 1. For a packaging correction increment the numeric release in `tern.spec` and add a matching changelog entry. Commit on `main`, then dispatch. Keep existing tags immutable. The monitor also runs when no tag was needed. If candidate preparation fails, it independently reconciles the existing tag on main and keeps the candidate error visible. It checks pending jobs before deciding an event is missing, waits for metadata propagation and revalidates all targets. Inspect individual matrix logs for partial publication.

For a transient build failure or missed delivery, use an authenticated workstation with `gh`, `copr-cli` and `python3-copr`. Inspect the original source and chroot logs and confirm the tag still points at the intended packaging commit. For missing deliveries, wait at least ten minutes for the queue to settle. The first recovery command below only shows the proposed submission. The second rechecks the queue and submits only explicitly selected, missing or failed targets pinned to the tag's commit.

```bash
git fetch origin main --tags
tag=tern-1.0.8-2  # substitute the affected immutable tag
git switch --detach "$tag"
python3 scripts/reconcile.py "$tag" --retry fedora-rawhide-aarch64
python3 scripts/reconcile.py "$tag" --wait 600 --retry fedora-rawhide-aarch64 --execute
git switch main
```

Do not retry a deterministic build failure unchanged. Correct the packaging and bump Release for all targets. For a verification-only failure, repair the test environment and dispatch again. A current release with a matching tag triggers no additional build.

### Additional RHEL installation test on COPR

[COPR subprojects](https://docs.copr.fedorainfracloud.org/user_documentation.html#subprojects) can use packages from the main project while keeping their output separate. The small `tern-installed-tests` SRPM includes source and signed-package metadata. It depends on the exact Tern release from the parent project. Its offline tests run as the unprivileged Mock build user. The project does not publish this auxiliary package to Tern users.

The [1.0.8-1 test build 11625440](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/build/11625440/) and the [1.0.7-1 test build 11623546](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/build/11623546/) both used this procedure. To run this additional test for another release from an authenticated workstation, first verify that both RHEL chroots succeeded in the same parent build and have no matching test running or completed. Set `parent` to that release build ID. Use the Tern build ID, never a test build ID. Both examples have already passed.

```bash
: "${parent:?Set parent to the new release build ID}"
out=$(mktemp -d)
python3 -B tests/installed/make-srpm.py "$out"
chroots=()
while read -r chroot; do
    if [[ $chroot == rhel-10-* ]]; then chroots+=(-r "$chroot"); fi
done < targets.txt
copr-cli build "greg-at-redhat/tern:custom:installed-$parent" --enable-net off \
  "${chroots[@]}" --nowait "$out"/*.src.rpm
copr-cli watch-build TEST_BUILD_ID
```

The normal release, native source builds, in-build tests and eight hosted verification jobs run unattended. Submitting this extra isolated test needs local COPR credentials. Subsequent checks automatically read the matching public results. No extra Git tag or webhook is involved.
