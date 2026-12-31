"""Offline regression cases for the disposable DNF workers."""

import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import evidence

REPO = "copr:copr.fedorainfracloud.org:greg-at-redhat:tern"
VENDOR = "Fedora Copr - user greg-at-redhat"


def load_worker():
    spec = importlib.util.spec_from_file_location("worker", BASE / "tests/runtime.py")
    worker = importlib.util.module_from_spec(spec)
    plan = {
        "target": "centos-stream-10-aarch64",
        "results": "https://example.invalid/",
        "nevra": "tern-1.0.7-1.el10.aarch64",
    }
    with (
        patch.dict(os.environ, BASE_REPOS="baseos,appstream", UBI_ONLY="0"),
        patch.object(Path, "read_text", return_value=json.dumps(plan)),
    ):
        spec.loader.exec_module(worker)
    return worker


class RuntimePolicy(unittest.TestCase):
    def setUp(self):
        self.worker = load_worker()

    def test_recorded_upgrade_requires_older_signed_release_and_matching_abi(self):
        target = self.worker.TARGET
        nevra = "tern-1.0.8-1.el10.aarch64"
        current = {"version": "1.0.8"}
        old = evidence.previous_release(current, target, nevra)
        self.assertEqual(old["build"], 11623317)
        self.assertEqual(old["nevra"], self.worker.PLAN["nevra"])
        for version in ("1.0.6", "1.0.7"):
            self.assertIsNone(evidence.previous_release({"version": version}, target, nevra))
        for other in ("tern-1.0.8-1.el11.aarch64", "tern-1.0.8-1.el10.x86_64"):
            self.assertIsNone(evidence.previous_release(current, target, other))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture = shutil.copytree(BASE / "tests/fixtures/1.0.7", root / "1.0.7")
            sig = fixture / "manifest.txt.sig"
            sig.write_bytes(bytes(sig.stat().st_size))
            with self.assertRaisesRegex(ValueError, "signature"):
                evidence.previous_release(current, target, nevra, root)
            record = fixture / "published.json"
            data = json.loads(record.read_text())
            data["packages"][target]["sha256"] = "bad"
            record.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "Bad prior RPM"):
                evidence.previous_release(current, target, nevra, root)

    def test_archived_rpm_expiry_is_visible_and_tampering_never_runs_dnf(self):
        worker = self.worker
        worker.PLAN["previous"] = evidence.previous_release(
            {"version": "1.0.8"}, worker.TARGET, "tern-1.0.8-1.el10.aarch64"
        )
        output = StringIO()
        with patch.object(worker, "dnf") as dnf, patch.object(worker, "urlopen") as get:
            get.side_effect = HTTPError("https://example.invalid", 410, "expired", {}, None)
            with redirect_stdout(output):
                worker.prior_upgrade()
            self.assertIn("::warning::", output.getvalue())
            self.assertEqual(
                get.call_args.args[0], worker.BASE + "11623317-tern/tern-1.0.7-1.el10.aarch64.rpm"
            )
            get.side_effect = HTTPError("https://example.invalid", 503, "outage", {}, None)
            with self.assertRaises(HTTPError):
                worker.prior_upgrade()
            get.side_effect = None
            payload = BytesIO(b"wrong rpm")
            payload.url = "https://example.invalid/tern.rpm"
            get.return_value = payload
            with self.assertRaisesRegex(RuntimeError, "Wrong digest"):
                worker.prior_upgrade()
            dnf.assert_not_called()

    def test_default_and_minimal_installs_keep_the_same_trust_and_repo_policy(self):
        with (
            patch.object(self.worker, "repository", return_value=REPO),
            patch.object(self.worker, "run") as run,
        ):
            self.worker.dnf("install", "tern")
            minimal = list(run.call_args.args)
            self.worker.dnf("install", "tern", defaults=True)
            normal = list(run.call_args.args)
        minimal.remove("--setopt=install_weak_deps=False")
        self.assertEqual(minimal, normal)
        self.assertFalse(any("weak_deps" in flag for flag in normal))
        self.assertIn("--setopt=gpgcheck=True", normal)
        self.assertIn("--setopt=localpkg_gpgcheck=True", normal)
        self.assertIn("--disablerepo=*", normal)
        self.assertEqual(
            {flag for flag in normal if flag.startswith("--enablerepo=")},
            {"--enablerepo=baseos,appstream", "--enablerepo=" + REPO},
        )
        self.assertEqual(normal[-2:], ["install", "tern"])

    def test_every_new_el_package_needs_an_allowed_origin(self):
        packages = {"tern", "libpng"}
        tern = f"Name : tern\nFrom repo : {REPO}\n"
        baseos = "Name : libpng\nFrom repo : baseos\n"
        with (
            patch.object(self.worker, "repository", return_value=REPO),
            patch.object(self.worker, "dnf", return_value=tern + baseos) as info,
            redirect_stdout(StringIO()),
        ):
            self.worker.audit_transaction(packages)
            for invalid in [
                tern,
                tern + baseos * 2,
                tern.replace(REPO, "appstream") + baseos,
                *(tern + baseos.replace("baseos", repo) for repo in ("epel", "crb", "@commandline")),
            ]:
                info.return_value = invalid
                with self.assertRaises(RuntimeError):
                    self.worker.audit_transaction(packages)

    def test_default_install_rejects_a_shared_upgrade_volume(self):
        with (
            patch.object(Path, "exists", return_value=True),
            patch.object(self.worker, "install") as install,
            self.assertRaisesRegex(RuntimeError, "fixture present"),
        ):
            self.worker.check_defaults()
        install.assert_not_called()

    def test_reject_an_upgrade_fixture_that_would_cross_vendors(self):
        self.worker.PLAN["key"] = "project"
        for primary, lower in [(VENDOR, "(none)"), ("other", "other")]:
            with (
                patch.object(self.worker, "verify_signature", return_value="fixture"),
                patch.object(self.worker, "run", side_effect=[primary, lower]),
                patch.object(self.worker, "dnf") as dnf,
                self.assertRaisesRegex(RuntimeError, "vendor"),
            ):
                self.worker.upgrade()
            dnf.assert_not_called()
