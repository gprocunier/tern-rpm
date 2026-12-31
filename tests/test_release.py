"""Offline tests using verbatim signed upstream release metadata."""

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from contextlib import chdir, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import policy
import trust

module = importlib.util.spec_from_file_location("updater", BASE / "scripts/update-upstream.py")
updater = importlib.util.module_from_spec(module)
module.loader.exec_module(updater)
licenses = importlib.util.spec_from_file_location("licenses", BASE / "scripts/check-licenses.py")
eligibility = importlib.util.module_from_spec(licenses)
licenses.loader.exec_module(eligibility)
FIXTURES = BASE / "tests/fixtures"
COMMITS = {
    "1.0.6": "d6485d8bb7d52c5ab791ce0daf5b822bf8baf749",
    "1.0.7": "e66a2e03e3953996fdecf3edcadeae647b37aa78",
    "1.0.8": "17a8e817a18b5f6e85438fd484e678fdceae648a",
}


def release(tag="v1.0.7", **kwargs):
    return {"tag_name": tag, "draft": False, "prerelease": False, **kwargs}


def metadata(version, commit, dest):
    for name in ("manifest.txt", "manifest.txt.sig"):
        shutil.copyfile(FIXTURES / version / name, dest / name)
    trust.verify_manifest(dest, version, commit)


class Provenance(unittest.TestCase):
    def test_signed_releases(self):
        for version, commit in COMMITS.items():
            trust.verify_manifest(FIXTURES / version, version, commit)

    def test_wrong_signed_identity(self):
        for version, commit in [("1.0.6", COMMITS["1.0.7"]), ("1.0.7", COMMITS["1.0.6"])]:
            with self.assertRaisesRegex(ValueError, "identity"):
                trust.verify_manifest(FIXTURES / "1.0.7", version, commit)

    def test_signature_and_prefix(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            metadata("1.0.7", COMMITS["1.0.7"], directory)
            with patch.object(trust, "CONTEXT", b""), self.assertRaisesRegex(ValueError, "signature"):
                trust.verify_manifest(directory, "1.0.7", COMMITS["1.0.7"])
            sig = directory / "manifest.txt.sig"
            raw = bytearray(sig.read_bytes())
            raw[5] ^= 1
            sig.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "signature"):
                trust.verify_manifest(directory, "1.0.7", COMMITS["1.0.7"])

    def test_malformed_manifest_or_unreviewed_key(self):
        raw = (FIXTURES / "1.0.7/manifest.txt").read_bytes()
        duplicate = raw.splitlines(keepends=True)[4]
        for value in (
            raw[:-1],
            raw + duplicate,
            raw + b"unknown item\n",
            raw + b"\n",
            raw.replace(b"channel stable", b"channel nightly"),
            raw.replace(b"product tern", b"product SDK"),
            raw.replace(b"file ", b"file zz", 1),
        ):
            with self.assertRaises(ValueError):
                trust.parse_manifest(value, "1.0.7", COMMITS["1.0.7"])
        pem = (BASE / "stencil-release.pem").read_bytes()
        with self.assertRaises(ValueError):
            trust.check_key(pem.replace(b"MI", b"NI", 1))

    def test_digest_and_missing_required_input(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "archive.tar.gz"
            clean = Path(temp) / "linux.tar"
            with tarfile.open(archive, "w:gz"):
                pass
            with self.assertRaisesRegex(ValueError, "digest"):
                trust.prepare_archive(archive, COMMITS["1.0.7"], clean, "a" * 64)
            with self.assertRaisesRegex(ValueError, "Cargo.lock"):
                trust.prepare_archive(archive, COMMITS["1.0.7"], clean, trust.digest(archive))

    def test_provider_replacement_also_applies_to_unlisted_derivative(self):
        notice = b"| `provider-github-copilot.svg` | `githubcopilot` |"
        prefix = "app/tern-icons/svg/"
        for name in ("gitlab.svg", "provider-gitlab-duo.svg", "provider-new.svg"):
            self.assertTrue(trust.replace_icon(prefix + name, notice))
        for name in ("github.svg", "provider-github-copilot.svg", "tern.svg"):
            self.assertFalse(trust.replace_icon(prefix + name, notice))

    def test_licensing_change(self):
        reviewed = {"notices_and_fonts": {"LICENSE": "aaa"}, "crate_licenses": {"test": ["MIT"]}}
        for changed in (
            {"notices_and_fonts": {"LICENSE": "bbb"}},
            {"crate_licenses": {"test": ["CC0-1.0"]}},
            {"crate_licenses": {"unknown": ["MIT"]}},
        ):
            with self.assertRaisesRegex(ValueError, "licensing review"):
                policy.compare(reviewed | changed, reviewed)

    def test_fedora_license_status_and_usage(self):
        inventory = {
            "1": {"license": {"expression": "MIT", "status": ["allowed"]}},
            "2": {"license": {"expression": "OFL-1.1", "status": ["allowed-fonts"]}},
            "3": {"license": {"expression": "CC0-1.0", "status": ["allowed-content"]}},
        }
        spec = "License: MIT AND OFL-1.1 AND CC0-1.0"
        self.assertEqual(eligibility.review(spec, inventory), 3)
        with self.assertRaisesRegex(ValueError, "eligibility"):
            eligibility.review(spec + " AND LicenseRef-Unknown", inventory)
        inventory["1"]["license"]["status"] = ["allowed-content"]
        with self.assertRaisesRegex(ValueError, "eligibility"):
            eligibility.review(spec, inventory)


class Versioning(unittest.TestCase):
    def test_filter_and_numeric_order(self):
        entries = [
            release("v1.0.7"),
            release("v1.0.6"),
            release("v81.0.1", draft=True),
            release("v80.0.1", prerelease=True),
            release("v1.0.9-rc.2"),
            release("sdk-v80.0.2"),
            release("nightly"),
            release("v01.0.9"),
        ]
        self.assertEqual(updater.stable(entries), "1.0.7")
        self.assertEqual(updater.stable(entries + [release("v1.0.10")]), "1.0.10")
        with self.assertRaises(ValueError):
            updater.stable(entries[2:])

    def test_unrelated_first_page(self):
        with patch.object(
            updater,
            "github",
            side_effect=[
                [release("sdk-v4.0.0")] * 100,
                [release("v1.0.6"), release()],
            ],
        ):
            self.assertEqual(updater.latest(), "1.0.7")

    def test_repeat_older_moved_and_release_reset(self):
        old = {"version": "1.0.7", "release": "3", "upstream_commit": COMMITS["1.0.7"]}
        self.assertEqual(updater.revision(old, "1.0.7", COMMITS["1.0.7"]), "3")
        with self.assertRaisesRegex(ValueError, "downgrade"):
            updater.revision(old, "1.0.6", COMMITS["1.0.6"])
        with self.assertRaisesRegex(ValueError, "moved"):
            updater.revision(old, "1.0.7", COMMITS["1.0.6"])
        self.assertEqual(updater.revision(dict(old, version="1.0.6"), "1.0.7", COMMITS["1.0.7"]), "1")

    def test_packaging_bump_legacy_and_interruption(self):
        data = {"version": "1.0.7", "release": "1"}
        self.assertEqual(updater.tag_for(data, set()), ("tern-1.0.7-1", True))
        self.assertEqual(updater.tag_for(data, {"tern-1.0.7"}), ("tern-1.0.7", False))
        tags = {"tern-1.0.7-1"}
        self.assertEqual(updater.tag_for(data, tags), ("tern-1.0.7-1", False))
        self.assertEqual(updater.tag_for(dict(data, release="2"), tags), ("tern-1.0.7-2", True))
        with self.assertRaisesRegex(ValueError, "downgrade"):
            updater.tag_for(data, {"tern-1.0.7-2"})


def local_git(*args):
    return subprocess.check_output(["git", *args], text=True, stderr=subprocess.PIPE).strip()


class LocalPublication(unittest.TestCase):
    def check_schedule_maintenance(self, release):
        """Exercise the keepalive against the local Git remote and the real signed fixture."""
        ref = release["tag"]
        before = local_git("ls-remote", "--tags", "origin")
        last_commit = int(local_git("log", "-1", "--format=%ct"))
        with (
            patch.dict(os.environ, GITHUB_EVENT_NAME="schedule"),
            patch.object(updater.time, "time", return_value=last_commit + 44 * 86400) as now,
        ):
            self.assertEqual(updater.calculate()["maintenance"], "false")
            now.return_value = last_commit + 46 * 86400
            with patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_dispatch"):
                self.assertEqual(updater.calculate()["maintenance"], "false")
            plan = updater.calculate()
            self.assertEqual(plan["maintenance"], "true")
            self.assertEqual(plan["missing"], "false")
            os.environ.update({"TEST_" + key.upper(): val for key, val in plan.items()})
            with redirect_stdout(StringIO()):
                updater.publish()
            self.assertEqual(local_git("ls-remote", "--tags", "origin"), before)
            self.assertEqual(local_git("rev-parse", "HEAD^"), local_git("rev-parse", ref))
            self.assertEqual(local_git("rev-parse", "HEAD^{tree}"), release["tree"])
            self.assertEqual(
                local_git("ls-remote", "origin", "refs/heads/main").split()[0],
                local_git("rev-parse", "HEAD"),
            )
            self.assertEqual(updater.current_tag(), ref)

    def test_tree_pins_interrupted_publish_replay_and_no_retag(self):
        # All writes are confined to throwaway local Git repositories.
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp), patch.dict(os.environ, {}, clear=False):
            for key in (
                "GITHUB_ACTIONS",
                "GITHUB_OUTPUT",
                "GITHUB_EVENT_NAME",
                "GIT_DIR",
                "GIT_INDEX_FILE",
                "GIT_WORK_TREE",
            ):
                os.environ.pop(key, None)
            os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            local_git("init", "--bare", "-b", "main", "origin.git")
            local_git("clone", "origin.git", "work")
            with chdir("work"), patch.object(updater, "ROOT", Path.cwd()):
                local_git("config", "user.name", "Fixture")
                local_git("config", "user.email", "fixture@example.invalid")
                shutil.copytree(BASE / "verification", "verification")
                metadata("1.0.6", COMMITS["1.0.6"], Path("verification"))
                start = (BASE / "tern.spec").read_text().split("\n%changelog\n")[0]
                for key, value in {
                    "Version:": "1.0.6",
                    "Release:": "4%{?dist}",
                    "%global rust_date": "2026-12-13",
                    "%global upstream_commit": COMMITS["1.0.6"],
                }.items():
                    start = re.sub(
                        rf"^({re.escape(key)}[ \t]+)\S+$", rf"\g<1>{value}", start, flags=re.MULTILINE
                    )
                Path("tern.spec").write_text(
                    start + "\n%changelog\n* Fixture - 1.0.6-4\n- Local test\n"
                )
                local_git("add", ".")
                local_git("commit", "-m", "Offline fixture")
                with self.assertRaisesRegex(ValueError, "Unpublished packaging"):
                    updater.current_tag()
                local_git("tag", "tern-1.0.6-4")
                self.assertEqual(updater.current_tag(), "tern-1.0.6-4")
                local_git("push", "origin", "main", "--tags")

                def mock_archive(_, path, expected):
                    path.write_bytes(b"fixture representing a verified codeload")
                    if expected:
                        self.assertEqual(trust.digest(path), expected)

                def mock_clean(archive, commit, dest, expected):
                    self.assertEqual(trust.digest(archive), expected)
                    dest.write_bytes(b"clean source")
                    return "2026-12-13"

                with (
                    patch.object(updater, "latest", return_value="1.0.7"),
                    patch.object(updater, "resolve", side_effect=COMMITS.get),
                    patch.object(updater, "download_signed", side_effect=metadata),
                    patch.object(updater, "download", side_effect=mock_archive) as fetch,
                    patch.object(updater, "prepare_archive", side_effect=mock_clean),
                ):
                    plan = updater.calculate()
                    self.assertEqual(plan["missing"], "true")
                    self.assertEqual(plan["tag"], "tern-1.0.7-1")
                    self.assertEqual(trust.pins("tern.spec")["release"], "1")
                    self.assertIn("- Update to v1.0.7", Path("tern.spec").read_text())
                    local_git("restore", "--staged", "--worktree", "--", ".")
                    os.environ.update(
                        GITHUB_ACTIONS="true",
                        GITHUB_REPOSITORY="gprocunier/tern-rpm",
                        GITHUB_REF="refs/heads/main",
                        GITHUB_SHA=plan["base"],
                    )
                    os.environ.update({"TEST_" + key.upper(): val for key, val in plan.items()})
                    os.environ["TEST_TREE"] = "0" * 40
                    with self.assertRaisesRegex(ValueError, "candidate changed"):
                        updater.publish()
                    self.assertEqual(local_git("tag", "-l"), "tern-1.0.6-4")
                    local_git("restore", "--staged", "--worktree", "--", ".")
                    os.environ["TEST_TREE"] = plan["tree"]
                    # Keep fixture tags out of the real release log.
                    with redirect_stdout(StringIO()) as simulated:
                        updater.publish()
                    self.assertEqual(fetch.call_count, 1, "writer must not fetch source archives")
                    tagged = local_git("rev-parse", "tern-1.0.7-1")
                    self.assertIn(f"Published tern-1.0.7-1 at {tagged}", simulated.getvalue())
                    self.assertEqual(updater.current_tag(), "tern-1.0.7-1")
                    self.assertEqual(local_git("rev-parse", "HEAD"), tagged)
                    os.environ["GITHUB_SHA"] = tagged
                    second = updater.calculate()
                    self.assertEqual(second["missing"], "false")
                    self.assertEqual(second["tree"], plan["tree"])
                    self.assertEqual(local_git("ls-remote", "--tags", "origin").count("refs/tags/"), 2)
                    self.check_schedule_maintenance(second)
                    Path("rpm-ownership.patch").write_text("unreleased fixture change")
                    local_git("add", "rpm-ownership.patch")
                    local_git("commit", "-m", "Change input without revision")
                    with self.assertRaisesRegex(ValueError, "different packaging"):
                        updater.verify_existing(plan["tag"])
                    with self.assertRaisesRegex(ValueError, "different packaging"):
                        updater.current_tag()


if __name__ == "__main__":
    unittest.main()
