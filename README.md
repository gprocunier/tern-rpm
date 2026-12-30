# Stencil Tern RPMs

This repository packages [Tern](https://stencil.so/tern), the multiplexing terminal from [stencil-hq/tern](https://github.com/stencil-hq/tern). Each RPM release comes from one verified stable upstream commit. The [COPR project](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/) compiles the same source RPM natively on the eight chroots in [targets.txt](targets.txt).

The packaging is independent of Stencil. There are no upstream Tern executables in the source RPM. Fedora Rawhide tracks the same stable release as the other targets. Check [builds](https://copr.fedorainfracloud.org/coprs/greg-at-redhat/tern/builds/) and the [release workflow](https://github.com/gprocunier/tern-rpm/actions/workflows/update-upstream.yml) for the status of each target.

## Desktop integration

The RPM owns `/usr/bin/tern`, hicolor application icons, a launcher and a separate hidden `tern:` URI handler. It does not set your default terminal, file manager or text editor. DNF owns application upgrades. Tern's first-run registration, user-local executable link and self-update are disabled for the packaged installation. Sharing, reconnecting hosts, crash submission and automatic tool updates default to off. The RPM starts no services, installs no agents and never edits home directories.

If you previously installed the tarball, quit that copy and inspect `type -a tern`, your user application menu and `~/.local/share/applications/so.stencil.tern*.desktop`. Use the **old** installation's unregister command if appropriate. Retire only the links and launchers you recognize as belonging to that copy. A stale local executable can precede `/usr/bin/tern` in your PATH, and a user desktop entry can shadow the system one. Keep your configuration and sessions.

## Build inputs

The release path authenticates the upstream commit with Stencil's signed stable manifest, pins the codeload archive separately and uses the verified Rust nightly for both GNU/Linux architectures. The binary builds and checks run offline. Optional embedded browser engines are outside the core dependencies. The EL target policy is BaseOS and AppStream, without EPEL.

Packaging code is MIT licensed. The packaged application and bundled components retain their own licenses and notices.
