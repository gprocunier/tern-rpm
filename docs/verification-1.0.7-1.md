# Tern 1.0.7-1 verification

**31 December 2026 UTC** · [Build 11623317](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/build/11623317/) succeeded in all eight native COPR chroots. Both RHEL packages also passed [installed runtime tests](#native-rhel-installation) in fresh RHEL 10 Mock roots. COPR plugin enablement, upgrade and removal passed in Fedora, CentOS Stream and UBI. **Those lifecycle operations on full RHEL remain open on both architectures.**

## Release history

- [Upstream v1.0.7](https://github.com/stencil-hq/tern/releases/tag/v1.0.7) resolves to [`e66a2e03e3953996fdecf3edcadeae647b37aa78`](https://github.com/stencil-hq/tern/commit/e66a2e03e3953996fdecf3edcadeae647b37aa78). The signed stable [manifest](../tests/fixtures/1.0.7/manifest.txt) authenticates this commit. The [source tarball](https://codeload.github.com/stencil-hq/tern/tar.gz/e66a2e03e3953996fdecf3edcadeae647b37aa78) has SHA-256 `c4fbd6d1532f788d5dca554d85412f5d8a11df6deeb4e9724d687c0899a65e3a`.
- A [queued dispatch](https://github.com/gprocunier/tern-rpm/actions/runs/52831352611) was cancelled without a release before the final licensing checks landed.
- The [manual release run](https://github.com/gprocunier/tern-rpm/actions/runs/52834311692) passed [source preflight](https://github.com/gprocunier/tern-rpm/actions/runs/52834311692/job/163551674463), [published](https://github.com/gprocunier/tern-rpm/actions/runs/52834311692/job/163649611320) [`tern-1.0.7-1`](https://github.com/gprocunier/tern-rpm/tree/tern-1.0.7-1) at [`0a3347932b9e67363fb4ce715f77d00888e09f47`](https://github.com/gprocunier/tern-rpm/commit/0a3347932b9e67363fb4ce715f77d00888e09f47) and [observed all eight builds](https://github.com/gprocunier/tern-rpm/actions/runs/52834311692/job/163649703009). GitHub delivered the tag creation event on 30 December at 23:35:40 UTC with HTTP 200. COPR recorded the same tag and submission second.
- The first runtime jobs failed to find the compiler and test output in a source-only log. The [corrected verifier](https://github.com/gprocunier/tern-rpm/commit/121c9794de634bef7b42a74a6931795b0e802d91) checks the complete builder stream and both COPR download layouts. The [temporary upgrade fixture](https://github.com/gprocunier/tern-rpm/commit/6b6110b9ada225ddf3778c56604e7b73ad94ab2a) preserves the verified package vendor for Rawhide's vendor check. Neither change altered the RPM inputs.
- The [manual repeat](https://github.com/gprocunier/tern-rpm/actions/runs/52872470666) on 31 December at 00:41 UTC passed 26 offline tests, verified the same upstream release and skipped publishing. Exactly one project build and one packaging tag existed afterward. The two UBI jobs returned status 2 after passing their tests. This keeps the missing full RHEL results visible in Actions.

## Native builds and clean installations

Each chroot link opens its compressed native build log. Each package link points to the signed file from build 11623317. Each environment link opens the corresponding Actions job. The last six columns describe results **in that environment**. RHEL refers to the native COPR build only in the two UBI rows.

| Native COPR chroot | RPM (epoch absent) | Runtime image | Signature | DNF install | Shell | Weston | Upgrade | Removal |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [fedora-45-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-45-x86_64/11623317-tern/builder-live.log.gz) | [`tern-1.0.7-1.fc45.x86_64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-45-x86_64/11623317-tern/tern-1.0.7-1.fc45.x86_64.rpm) | [Fedora 45](https://github.com/gprocunier/tern-rpm/actions/runs/52872470666/job/163681309052) | Pass | Pass | Pass | Pass | Pass | Pass |
| [fedora-45-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-45-aarch64/11623317-tern/builder-live.log.gz) | [`tern-1.0.7-1.fc45.aarch64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-45-aarch64/11623317-tern/tern-1.0.7-1.fc45.aarch64.rpm) | [Fedora 45](https://github.com/gprocunier/tern-rpm/actions/runs/52872470666/job/163681309084) | Pass | Pass | Pass | Pass | Pass | Pass |
| [fedora-rawhide-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-rawhide-x86_64/11623317-tern/builder-live.log.gz) | [`tern-1.0.7-1.fc46.x86_64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-rawhide-x86_64/11623317-tern/tern-1.0.7-1.fc46.x86_64.rpm) | [Rawhide](https://github.com/gprocunier/tern-rpm/actions/runs/52872470666/job/163681309136) | Pass | Pass | Pass | Pass | Pass | Pass |
| [fedora-rawhide-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-rawhide-aarch64/11623317-tern/builder-live.log.gz) | [`tern-1.0.7-1.fc46.aarch64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-rawhide-aarch64/11623317-tern/tern-1.0.7-1.fc46.aarch64.rpm) | [Rawhide](https://github.com/gprocunier/tern-rpm/actions/runs/52872470666/job/163681309065) | Pass | Pass | Pass | Pass | Pass | Pass |
| [centos-stream-10-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/centos-stream-10-x86_64/11623317-tern/builder-live.log.gz) | [`tern-1.0.7-1.el10.x86_64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/centos-stream-10-x86_64/11623317-tern/tern-1.0.7-1.el10.x86_64.rpm) | [Stream 10](https://github.com/gprocunier/tern-rpm/actions/runs/52872470666/job/163681309020) | Pass | Pass | Pass | Pass | Pass | Pass |
| [centos-stream-10-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/centos-stream-10-aarch64/11623317-tern/builder-live.log.gz) | [`tern-1.0.7-1.el10.aarch64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/centos-stream-10-aarch64/11623317-tern/tern-1.0.7-1.el10.aarch64.rpm) | [Stream 10](https://github.com/gprocunier/tern-rpm/actions/runs/52872470666/job/163681309034) | Pass | Pass | Pass | Pass | Pass | Pass |
| [rhel-10-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/rhel-10-x86_64/11623317-tern/builder-live.log.gz) | [`tern-1.0.7-1.el10.x86_64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/rhel-10-x86_64/11623317-tern/tern-1.0.7-1.el10.x86_64.rpm) | [UBI 10 only](https://github.com/gprocunier/tern-rpm/actions/runs/52872470666/job/163681309054) | Pass | Pass | Pass | Pass | Pass | Pass |
| [rhel-10-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/rhel-10-aarch64/11623317-tern/builder-live.log.gz) | [`tern-1.0.7-1.el10.aarch64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/rhel-10-aarch64/11623317-tern/tern-1.0.7-1.el10.aarch64.rpm) | [UBI 10 only](https://github.com/gprocunier/tern-rpm/actions/runs/52872470666/job/163681309170) | Pass | Pass | Pass | Pass | Pass | Pass |

- Each native build ran 1,130 upstream terminal tests, one downstream conversion test, desktop validation and an unprivileged shell detach and reattach test before publication. The upstream archive omits two snapshots needed by three legacy tests. [Fixture handling and build flags](../README.md#tests-and-limitations) describe the exception. The builders used Rust nightly 2026-12-13, the locked dependencies and the matched GNU/Linux host and target. The application was compiled from source offline.
- The post-publication jobs used native x86_64 or Arm64 runners and fresh distro containers. DNF selected the exact chroot, required package signatures and installed the RPM with weak dependencies disabled. Two downloads per target matched the SHA-256 below, for first install and for upgrade. The isolated key check used the [COPR public key](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/pubkey.gpg) with fingerprint `887DDECF97EEE3AAA8609E8B4129ED104A382C0F`. Checks covered origin, installed files, ELF machine, `tern 1.0.7 (e66a2e0)`, full commit and desktop metadata.
- Shell output, daemon detach and reattach preserved the same shell PID and state. Unprivileged headless Weston tests rendered a frame and exercised graphical reattachment. KDE, hardware GPU rendering and optional embedded browsers were outside this test environment. WPE and WebKitGTK were absent.
- Upgrade used a signed, unpublished local revision `1.0.7-0.1.test` of the same executable. DNF replaced it with the signed COPR package. Removal cleared system files and preserved the unprivileged user's data. Migration between upstream versions was not tested.
- All four x86_64 runtime images also passed fresh rootless Podman tests with default weak dependencies, including enable, install, a current-version upgrade check, removal and disabling the repository. The RHEL package again ran in UBI. No test changed a host repository.
- For recovery, the dry run and the authenticated command's no-op path both saw all eight successes and submitted nothing. Offline fixtures tested queue changes, failed targets and a missing delivery. No live retry was necessary.

## Native RHEL installation

The [companion test source](https://github.com/gprocunier/tern-rpm/tree/2d331e3753dd60ea17889cb8cc7b40ae7d9c7375/tests/installed) went to the isolated `tern:custom:installed-11623317` subproject. [Test build 11623546](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/build/11623546/) used the already published Tern package as an exact build requirement. The Tern repository still has a single release build. There is no new Tern version or tag.

In fresh RHEL 10.3 chroots, Mock used DNF to install the appropriate `tern-1.0.7-1.el10` from the parent `copr_base` repository. Each transaction contained just that package from COPR. Every other package, including the Mutter and D-Bus test tools, came from BaseOS or AppStream. The results below cover the two actual RHEL installations.

| Chroot and native log | Installed header SHA-256 | CLI and PTY | Dynamic libraries | Wayland reattach |
| --- | --- | --- | --- | --- |
| [rhel-10-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern:custom:installed-11623317/rhel-10-x86_64/11623546-tern-installed-tests/builder-live.log.gz) | `df269a67cc149a103a41a4f8ac09d73996c9be78b9bfe4faf08f472849984940` | Pass | 9 of 9 | Mutter passed |
| [rhel-10-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern:custom:installed-11623317/rhel-10-aarch64/11623546-tern-installed-tests/builder-live.log.gz) | `e8da73558418639568acb58f9cfeef92dbc6fe13a21237deae6af5872918ab1c` | Pass | 9 of 9 | Mutter passed |

Before submission the signed packages were verified against the pinned project key in an isolated RPM database. On each builder, the installed header and signature matched the preverified package. Both passed `rpm -V` before and after launch, ELF architecture and commit checks, desktop validation, shell output, detach and reattach, and two graphical launches under a private headless Mutter session with software rendering. The tests ran offline as UID 1000. WPE and WebKitGTK were absent. The session did not require host locale or color management services.

Mock performed the installation before running the tests. Its unprivileged builder cannot run a system-wide DNF upgrade or removal. The hosted UBI tests cover the explicit COPR plugin and those lifecycle steps. No claim is made that the corresponding commands were run on registered RHEL hosts.

## Enterprise Linux dependencies

Build logs show BaseOS and AppStream. CRB or CodeReady Builder appeared in metadata, with no package transactions from those repositories. There was no EPEL use. Each minimal Stream 10 runtime installed 14 new dependencies from BaseOS and 24 from AppStream. Each minimal UBI 10 runtime installed 8 from UBI BaseOS and 25 from UBI AppStream. These counts exclude Tern and test tools. The transaction audit allowed only the two selected repositories and the project itself. The remaining RHEL lifecycle tests require [entitled workers](../README.md#local-development).

## Default DNF transactions

The [expanded manual run](https://github.com/gprocunier/tern-rpm/actions/runs/52873811172) passed 30 offline tests, skipped publishing and verified each package in two fresh containers. The first container exercised a minimal install, shell, graphics, upgrade and removal. The second used the distribution's default weak dependency policy for the install, checked an update when already current, removed Tern and disabled the COPR. The containers shared no mutable layer or package cache. Both verified the project key, signature, artifact digest, repository and package contents.

Each count includes Tern and excludes preinstalled test tools. The dependency column covers additional packages in the default installation only. No default installation pulled EPEL, WPE or WebKitGTK.

| Native runner target | Minimal | Default | Default dependency sources | DNF checks |
| --- | ---: | ---: | --- | --- |
| [fedora-45-x86_64](https://github.com/gprocunier/tern-rpm/actions/runs/52873811172/job/163685838653) | 39 | 45 | Fedora | Pass |
| [fedora-45-aarch64](https://github.com/gprocunier/tern-rpm/actions/runs/52873811172/job/163685838793) | 39 | 45 | Fedora | Pass |
| [fedora-rawhide-x86_64](https://github.com/gprocunier/tern-rpm/actions/runs/52873811172/job/163685838701) | 38 | 44 | Fedora | Pass |
| [fedora-rawhide-aarch64](https://github.com/gprocunier/tern-rpm/actions/runs/52873811172/job/163685838661) | 38 | 44 | Fedora | Pass |
| [centos-stream-10-x86_64](https://github.com/gprocunier/tern-rpm/actions/runs/52873811172/job/163685838601) | 39 | 44 | 14 BaseOS + 29 AppStream | Pass |
| [centos-stream-10-aarch64](https://github.com/gprocunier/tern-rpm/actions/runs/52873811172/job/163685838647) | 39 | 44 | 14 BaseOS + 29 AppStream | Pass |
| [rhel-10-x86_64](https://github.com/gprocunier/tern-rpm/actions/runs/52873811172/job/163685838716) | 34 | 36 | UBI 8 BaseOS + 27 AppStream | UBI only, full RHEL open |
| [rhel-10-aarch64](https://github.com/gprocunier/tern-rpm/actions/runs/52873811172/job/163685838720) | 34 | 34 | UBI 8 BaseOS + 25 AppStream | UBI only, full RHEL open |

## Artifact checksums

The [common source RPM](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/srpm-builds/11623317/tern-1.0.7-1.src.rpm) has SHA-256 `d488f78db5ccf1b908b8131cf69e0ec9ccfc04817f332a9e48c329eb4e3f9a14`. Its 11 input files matched the clean local SRPM by digest. Linting the eight binaries, source RPM and spec reported zero errors and eight [source warnings](../README.md#local-development).

| Chroot | Bytes | RPM SHA-256 |
| --- | ---: | --- |
| fedora-45-x86_64 | 93,957,145 | `261d7feee90bc1317fe8ac9eb733e7445374b82e086a9176a02050f9afea893a` |
| fedora-45-aarch64 | 89,552,069 | `9ae3aae3493aec709a551da7b622b17df27810b04a009d7a48df7c99c36e3f6d` |
| fedora-rawhide-x86_64 | 93,960,326 | `1dd694ac7f0f7aa0cc1d5336df893d8b65d508eb6b53e7bb62d16d5c980b4ec5` |
| fedora-rawhide-aarch64 | 89,563,312 | `303050afd271691d97adf216e8cbdc1de808627f22669c3c13792508d3948213` |
| centos-stream-10-x86_64 | 94,388,601 | `cf0f0acaadf19fac54cc75e6ab828fd8b7ac2cc90b243fa6ec1025b0eeadf734` |
| centos-stream-10-aarch64 | 89,682,204 | `014b942ad858c284c58aaa1d8eb6c24ece7609409cb070e79033308f292a12f8` |
| rhel-10-x86_64 | 94,388,616 | `ac4ba7409191305774981ac4590d40a77fec7a336540fb9021e67a474e865337` |
| rhel-10-aarch64 | 89,768,388 | `22f1700838f80873f5bc0566f7ed5c63b5545129c81cef9c926d3d126a01adbf` |
