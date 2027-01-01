"""Only count companion builds that installed the release under examination."""

import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import installed_evidence as evidence
from trust import pins

DATA = pins(ROOT / "tern.spec")
VERSION = DATA["version"]
COMMIT = DATA["upstream_commit"]
TARGET = "rhel-10-aarch64"
EVR = f"{VERSION}-{DATA['release']}.el10"
NEVRA = f"tern-{EVR}.aarch64"
PARENT = 11623317
HEADER = "a" * 64


class InstalledEvidence(unittest.TestCase):
    def setUp(self):
        self.log = "\n".join(
            [
                "BaseOS AppStream",
                " redhat-release aarch64 10.3-15.el10 baseos 60 k",
                " mutter aarch64 49.8-3.el10 appstream 6 M",
                f" tern aarch64 {EVR} copr_base 86 M",
                f"Testing {TARGET} from COPR build {PARENT} as uid 1000",
                f"Installed {NEVRA} matches preverified signed header {HEADER}",
                evidence.NO_BROWSER,
                f"tern {VERSION} ({COMMIT[:7]}) ELF aarch64 full commit {COMMIT}",
                *[f"Native interface OK {name} symbol" for name in evidence.LIBS],
                "PTY output, client detach, reconnect, same PID and shell state passed",
                "EL 10 directs web links to the default browser",
                "Wayland frame, shell command and graphical reattach to the same PID passed",
                "Installed Tern passed native CLI and Mutter tests",
            ]
        )

    def test_only_matching_arch_release_transaction_and_runtime_count(self):
        def parse(log):
            return evidence.inspect_log(log, TARGET, PARENT, DATA, NEVRA)

        self.assertEqual(parse(self.log), HEADER)
        for old, new in [
            (str(PARENT), "1"),
            ("as uid 1000", "as uid 0"),
            ("copr_base", "appstream"),
            ("tern aarch64", "tern x86_64"),
            (NEVRA, "wrong RPM"),
            ("appstream 6 M", "crb 6 M"),
            ("appstream 6 M", "external 6 M"),
            ("redhat-release", "centos-stream-release"),
            ("libEGL.so.1", "libmissing.so.1"),
            ("Wayland frame", "omitted"),
            ("EL 10 directs web links", "omitted"),
            ("PTY output", "omitted"),
            (HEADER, "abc"),
            ("ELF aarch64", "ELF x86_64"),
            (evidence.NO_BROWSER, "not verified"),
        ]:
            with self.subTest(field=old), self.assertRaises(ValueError):
                parse(self.log.replace(old, new))
        with self.assertRaisesRegex(ValueError, "EPEL"):
            parse(self.log + "\n extra aarch64 1.0-1.el10 epel 1 M\n")

    def test_fedora_and_stream_do_not_query_companion_builds(self):
        with patch.object(evidence, "api") as api:
            for name in ("fedora-45-aarch64", "centos-stream-10-aarch64"):
                self.assertIsNone(evidence.lookup(name, PARENT, DATA, NEVRA))
            api.assert_not_called()

    def test_unknown_and_stale_companions_do_not_establish_a_native_install(self):
        directory = f"tern:custom:installed-{PARENT}"
        old = dict(
            id=42,
            project_dirname="tern:custom:installed-40",
            chroots=[TARGET],
            source_package=dict(name="tern-installed-tests", version=VERSION + "-1"),
        )
        current = old | {"id": 43, "project_dirname": directory}
        url = (
            evidence.RESULTS.removesuffix("tern/")
            + directory
            + "/"
            + TARGET
            + "/00000043-tern-installed-tests/"
        )

        def run():
            return evidence.lookup(TARGET, PARENT, DATA, NEVRA)

        with (
            patch.object(evidence, "api") as api,
            patch.object(evidence, "fetch", return_value=self.log.encode()) as fetch,
            redirect_stdout(StringIO()),
        ):
            api.return_value = {"items": [old]}
            self.assertIsNone(run())
            api.side_effect = [{"items": [old, current]}, {"state": "failed"}]
            self.assertIsNone(run())
            fetch.assert_not_called()
            api.side_effect = [{"items": [current]}, {"state": "succeeded", "result_url": url}]
            self.assertEqual(run(), dict(url=evidence.build_url(43), header=HEADER))
            self.assertEqual(fetch.call_args.args[0], url + "builder-live.log.gz")
