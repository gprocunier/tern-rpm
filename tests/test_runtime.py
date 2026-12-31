"""Offline regression cases for the disposable DNF workers."""

import importlib.util
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))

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
