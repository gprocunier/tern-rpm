# Tern 1.0.8-1 verification

**31 December 2026 UTC** · [COPR build 11624488](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/build/11624488/) built all eight native packages from the same source RPM. Both RHEL packages passed a [separate native installation and runtime test](#native-rhel-installation). **Direct COPR plugin use, upgrade and removal on full RHEL remain unverified.** The corresponding UBI 10 checks passed. The two RHEL jobs return exit status 2 after the UBI tests, so each overall Actions run reports failure. The other six target jobs passed.

## Release record

- [Stable upstream v1.0.8](https://github.com/stencil-hq/tern/releases/tag/v1.0.8) resolves to [`17a8e817a18b5f6e85438fd484e678fdceae648a`](https://github.com/stencil-hq/tern/commit/17a8e817a18b5f6e85438fd484e678fdceae648a). The authenticated [manifest](../tests/fixtures/1.0.8/manifest.txt) and [signature](../tests/fixtures/1.0.8/manifest.txt.sig) bind the upstream commit. The [codeload archive](https://codeload.github.com/stencil-hq/tern/tar.gz/17a8e817a18b5f6e85438fd484e678fdceae648a) has SHA-256 `41760ff38db880deac19deff06cf2709d298a96b10e414cf085e788085b53d21`. The separate Linux source hash is `d02abdcbbeba144144969aaccd17ac4a01d2927345d200ef7c28f231a59a7b7a`.
- The [input review](https://github.com/gprocunier/tern-rpm/commit/05cfe52ba9083067551b047e583fae1c30182a9c) covered the three new locked crates, additional artwork and changed dependency inventories. The Linux archive retains the MIT Octicons mark and uses the generic icon for the GitLab derivative. Preparation checked 874 crate records and the original `Cargo.lock`. The [packaging notes](../README.md#provenance-and-build-method) explain the licensing, Rust toolchain and Linux-specific changes.
- [Manual dispatch](https://github.com/gprocunier/tern-rpm/actions/runs/52915726783) at 06:26 UTC passed [36 offline tests and common SRPM preflight](https://github.com/gprocunier/tern-rpm/actions/runs/52915726783/job/163823656720). The [writer](https://github.com/gprocunier/tern-rpm/actions/runs/52915726783/job/163824333114) reproduced the tested tree and published [`tern-1.0.8-1`](https://github.com/gprocunier/tern-rpm/tree/tern-1.0.8-1) at [`9457d8763de466ba8b43020320c28388f4398d86`](https://github.com/gprocunier/tern-rpm/commit/9457d8763de466ba8b43020320c28388f4398d86). GitHub delivered the tag creation event at 06:28:05 UTC with HTTP 200. COPR recorded the same tag in build 11624488 at 06:28:03 UTC. All eight workers finished by 07:37:03 UTC. The [monitor](https://github.com/gprocunier/tern-rpm/actions/runs/52915726783/job/163824456564) verified each result.
- GitHub created the [scheduled run](https://github.com/gprocunier/tern-rpm/actions/runs/52919524822) at 06:56:24 UTC and queued it behind the manual run. Its [candidate check](https://github.com/gprocunier/tern-rpm/actions/runs/52919524822/job/163855116391) started at 07:41:58 UTC. The scheduled run and [manual repeat](https://github.com/gprocunier/tern-rpm/actions/runs/52925401173) each ran 40 offline tests and skipped publication. The manual repeat finished at 07:50:34 UTC. Each run rechecked all eight results. Only the original [1.0.7-1](verification-1.0.7-1.md) and this release had Tern tags and Tern builds after the repeat. Isolated RHEL test builds carry test code only.
- The [common SRPM](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/srpm-builds/11624488/tern-1.0.8-1.src.rpm) has SHA-256 `595c70e92b802625ff22dd3a7d57dfdcfb42d0147799a30a861a0f29c3de03be`. All 11 source payload digests matched both local preparations. Linting all eight signed binaries, the source RPM and spec produced zero errors and eight [source warnings](../README.md#local-development). The warnings concern generated source names and archive extensions.

## Native builds and fresh installations

Each chroot links to the corresponding build log. Package names link to the signed RPM and environment names link to the manual repeat's native job. Results after the environment column refer to that environment. A successful upgrade here includes both a lower test revision and a real signed upgrade from 1.0.7-1.

| COPR chroot | NEVRA (no epoch) | DNF environment | Signature | Install | PTY | Upgrade | Removal | Weston and KWin |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [fedora-45-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-45-x86_64/11624488-tern/builder-live.log.gz) | [`tern-1.0.8-1.fc45.x86_64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-45-x86_64/11624488-tern/tern-1.0.8-1.fc45.x86_64.rpm) | [Fedora 45](https://github.com/gprocunier/tern-rpm/actions/runs/52925401173/job/163857166238) | Pass | Pass | Pass | Pass | Pass | Pass |
| [fedora-45-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-45-aarch64/11624488-tern/builder-live.log.gz) | [`tern-1.0.8-1.fc45.aarch64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-45-aarch64/11624488-tern/tern-1.0.8-1.fc45.aarch64.rpm) | [Fedora 45](https://github.com/gprocunier/tern-rpm/actions/runs/52925401173/job/163857166286) | Pass | Pass | Pass | Pass | Pass | Pass |
| [fedora-rawhide-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-rawhide-x86_64/11624488-tern/builder-live.log.gz) | [`tern-1.0.8-1.fc46.x86_64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-rawhide-x86_64/11624488-tern/tern-1.0.8-1.fc46.x86_64.rpm) | [Rawhide](https://github.com/gprocunier/tern-rpm/actions/runs/52925401173/job/163857166235) | Pass | Pass | Pass | Pass | Pass | Pass |
| [fedora-rawhide-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-rawhide-aarch64/11624488-tern/builder-live.log.gz) | [`tern-1.0.8-1.fc46.aarch64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/fedora-rawhide-aarch64/11624488-tern/tern-1.0.8-1.fc46.aarch64.rpm) | [Rawhide](https://github.com/gprocunier/tern-rpm/actions/runs/52925401173/job/163857166305) | Pass | Pass | Pass | Pass | Pass | Pass |
| [centos-stream-10-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/centos-stream-10-x86_64/11624488-tern/builder-live.log.gz) | [`tern-1.0.8-1.el10.x86_64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/centos-stream-10-x86_64/11624488-tern/tern-1.0.8-1.el10.x86_64.rpm) | [Stream 10](https://github.com/gprocunier/tern-rpm/actions/runs/52925401173/job/163857166239) | Pass | Pass | Pass | Pass | Pass | Pass |
| [centos-stream-10-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/centos-stream-10-aarch64/11624488-tern/builder-live.log.gz) | [`tern-1.0.8-1.el10.aarch64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/centos-stream-10-aarch64/11624488-tern/tern-1.0.8-1.el10.aarch64.rpm) | [Stream 10](https://github.com/gprocunier/tern-rpm/actions/runs/52925401173/job/163857166314) | Pass | Pass | Pass | Pass | Pass | Pass |
| [rhel-10-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/rhel-10-x86_64/11624488-tern/builder-live.log.gz) | [`tern-1.0.8-1.el10.x86_64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/rhel-10-x86_64/11624488-tern/tern-1.0.8-1.el10.x86_64.rpm) | [UBI 10](https://github.com/gprocunier/tern-rpm/actions/runs/52925401173/job/163857166287) | Pass | Pass | Pass | Pass | Pass | Pass |
| [rhel-10-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/rhel-10-aarch64/11624488-tern/builder-live.log.gz) | [`tern-1.0.8-1.el10.aarch64`](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/rhel-10-aarch64/11624488-tern/tern-1.0.8-1.el10.aarch64.rpm) | [UBI 10](https://github.com/gprocunier/tern-rpm/actions/runs/52925401173/job/163857166370) | Pass | Pass | Pass | Pass | Pass | Pass |

All builds used nightly Rust 2026-12-13, the native GNU/Linux target, upstream release features and the locked source tree with networking disabled. Each ran **1,133 upstream terminal tests** and one conversion test, plus desktop validation and an unprivileged PTY test. Two snapshot files absent upstream prevented three additional [legacy tests](../README.md#tests-and-limitations) from running.

Each native Actions job installed Tern through DNF in two fresh containers with separate users and caches. It selected the exact chroot, pinned the [project key](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern/pubkey.gpg) to `887DDECF97EEE3AAA8609E8B4129ED104A382C0F` and checked the RPM signature, digest, repository, installed files, ELF, `tern 1.0.8 (17a8e81)` and the full commit. Four downloads of the new package per target matched the recorded hashes, covering minimal and default installation and both upgrades. The [previous RPMs](../tests/fixtures/1.0.7/published.json) were independently verified before use.

The shell test captured output and reconnected to the original shell PID. Under Weston and KDE KWin, Tern opened two successive windows, submitted a surface buffer and reattached to the same live shell. The first container used minimal dependencies and the second used the distro defaults. Both uninstalls kept user data. The second root also checked an upgrade while already current and disabled the COPR.

The [local verification command](../README.md#local-development) also passed from a fresh checkout on Fedora 45 x86_64. It exercised both installations, both upgrades, all four signed downloads, two private displays, removal and repository disablement.

Four pairs of rootless x86_64 clients started while COPR still served 1.0.7-1 as the latest release. Each retained the signed prior installation and user state, then upgraded directly from COPR. In each pair one client also ran on KWin before and after the upgrade. The RHEL RPMs used UBI 10 for these direct transactions. One exploratory test using a long-paused virtual compositor had failed to start a new shell on consecutive runs of 1.0.7. After recreating the compositor, each of the four clients passed two consecutive graphical tests. The suite uses fresh displays and closes the second window gracefully. These tests used software rendering. A complete Plasma session, physical GPU and optional embedded browsers were not tested.

## Native RHEL installation

The isolated [companion build 11625440](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/build/11625440/) using [these test sources](https://github.com/gprocunier/tern-rpm/tree/70ca2f9ca7abc473bdea091ab62771f1c308b11c/tests/installed) installed the specific parent package via Mock and DNF in both native RHEL chroots. Tern was the only package from `copr_base`. All other packages came from BaseOS and AppStream. The tests matched the installed RPM signature and header with the previously verified release and ran `rpm -V` before and after launch. The manual repeat matched each native header with the signed DNF downloads.

| Native log | System | Header SHA-256 | Loaded interfaces | Shell | Mutter |
| --- | --- | --- | --- | --- | --- |
| [rhel-10-x86_64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern:custom:installed-11624488/rhel-10-x86_64/11625440-tern-installed-tests/builder-live.log.gz) | RHEL 10.3 | `345940e7fb5454eb1528582a24a8a9dbe42f1b288625ce3494f1dd8f01c6d988` | 9/9 | Pass | Pass |
| [rhel-10-aarch64](https://download.copr.fedorainfracloud.org/results/greg-at-redhat/tern:custom:installed-11624488/rhel-10-aarch64/11625440-tern-installed-tests/builder-live.log.gz) | RHEL 10.3 | `c90cf9374591d2a52b3143f248682e2e4973ebfb4a4245422eaaa479e8db4878` | 9/9 | Pass | Pass |

The two native RHEL jobs tested the executable, desktop metadata, shell output, detach and reattach, and two Tern launches on a private headless Mutter display. Mutter and D-Bus are test tools. The headless session had no system locale or color service. Mutter warned about those missing services. Tern still rendered both windows and reattached to the original shell. The unprivileged build user cannot upgrade or remove the system package. The [authorized RHEL procedure](../README.md#local-development) remains necessary for the direct DNF lifecycle.

## Repository and dependency checks

**Build dependencies.** The [release spec](https://github.com/gprocunier/tern-rpm/blob/9457d8763de466ba8b43020320c28388f4398d86/tern.spec) uses GCC’s C++ compiler, CMake, Make, binutils, Python, OpenSSL, desktop validation and standard source tools. The SRPM carries the pinned Rust toolchains and vendored crates. EL build transactions used BaseOS and AppStream for distribution packages. CRB or CodeReady Builder appeared in metadata only. No build used EPEL.

**Runtime dependencies.** DNF resolved the generated requirements plus Bash, fontconfig, the icon theme, XKB data, Wayland, XCB, EGL, Vulkan and Mesa. Both minimal and default installations ran without EPEL, WPE or WebKitGTK. EL clients did not need CRB. Mutter, Weston and KWin ran as test tools. Rawhide produced the `fc46` release suffix during this run.

Counts include Tern and exclude preinstalled test tools. EL dependency counts are **BaseOS + AppStream**, minimal then default, excluding Tern. UBI rows use the UBI equivalents. RPM requirements count includes generated shared library and RPM capabilities.

| Target | Minimal | Default | Dependency origins | RPM requires |
| --- | ---: | ---: | --- | ---: |
| fedora-45-x86_64 | 39 | 45 | Fedora | 70 |
| fedora-45-aarch64 | 39 | 45 | Fedora | 55 |
| fedora-rawhide-x86_64 | 38 | 44 | Fedora | 72 |
| fedora-rawhide-aarch64 | 38 | 44 | Fedora | 57 |
| centos-stream-10-x86_64 | 39 | 44 | 14 + 24 / 14 + 29 | 68 |
| centos-stream-10-aarch64 | 39 | 44 | 14 + 24 / 14 + 29 | 53 |
| rhel-10-x86_64 | 34 | 36 | 8 + 25 / 8 + 27 | 68 |
| rhel-10-aarch64 | 34 | 34 | 8 + 25 / 8 + 25 | 53 |

## Signed artifacts

| Chroot | Bytes | SHA-256 |
| --- | ---: | --- |
| fedora-45-x86_64 | 94,375,418 | `2cc908b4607a866cd8cbaa53b6e8eb37ba0905e8196cf3975f30eafad848a87e` |
| fedora-45-aarch64 | 89,988,540 | `d76636a80a80780c2a62e647cfefa25646ba33a89fe76d7c7f66b9e27b45ec6e` |
| fedora-rawhide-x86_64 | 94,363,303 | `b0b8e79f79f86b1e613ccc856421fcaad830c190df24f8a5325050ca1c31ec63` |
| fedora-rawhide-aarch64 | 89,981,684 | `473199cb1e695d8979e11c095b5b8e53ef5db0a5ed6d33ad6cc34de762e94e7f` |
| centos-stream-10-x86_64 | 94,878,942 | `818d0926eb84e0e5a9f09281fe50a9eabb12228bf419625e8d104e72f88aded2` |
| centos-stream-10-aarch64 | 89,987,246 | `1ca4d133f4af6c55c8336b0bac6a0a94027a0c1bd5f5e3b1559e73813c77a51e` |
| rhel-10-x86_64 | 94,878,931 | `e141b05da4a24016cf8553c4114b83b680e47182e8f8725af7982bdb56702727` |
| rhel-10-aarch64 | 89,987,227 | `96bcb98f631abfa3d1ed31c38b4d89322f1cc5c87cd4c9050737952d1a3609b3` |

Both [recovery commands](../README.md#release-and-recovery) ran in a clean checkout of the immutable tag and preserved all successful results. The offline tests simulated missed deliveries, a late queue arrival, failed chroots, a packaging-only revision and an interrupted publish. No live failed-target retry was needed.
