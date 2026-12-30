"""Exercise eight-target reconciliation without contacting COPR."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import copr_state as state
import reconcile
import trust

TARGETS = state.targets()
PINS = trust.pins(BASE / "tern.spec")


class Reconciliation(unittest.TestCase):
    def setUp(self):
        self.success = dict.fromkeys(TARGETS, "succeeded")

    def test_rawhide_and_el_arm_failures_preserve_six_successes(self):
        failed = ["fedora-rawhide-x86_64", "centos-stream-10-aarch64"]
        first = self.success | dict.fromkeys(failed, "failed")
        partial = state.fold(TARGETS, TARGETS, [(1, first)])
        self.assertEqual(state.retryable(partial, TARGETS), failed)
        self.assertEqual(sum(v[1] == "succeeded" for v in partial.values()), 6)
        second = state.fold(
            TARGETS, TARGETS, [(1, first), (2, {failed[0]: "running"}), (3, {failed[1]: "succeeded"})]
        )
        self.assertEqual(state.retryable(second, TARGETS), [])
        self.assertEqual(second[failed[0]], (2, "running"))
        self.assertEqual(second[failed[1]], (3, "succeeded"))
        self.assertTrue(all(second[n] == (1, "succeeded") for n in TARGETS if n not in failed))

    def test_postponed_rhel_arm_and_missing_delivery(self):
        missing = state.fold(TARGETS, TARGETS[:-1], [])
        self.assertEqual(missing["rhel-10-aarch64"], (0, "disabled"))
        self.assertEqual(state.retryable(missing, TARGETS), TARGETS[:-1])
        matrix = state.matrix(PINS, missing)["include"]
        self.assertEqual([row["target"] for row in matrix], TARGETS)
        for row in matrix:
            self.assertEqual(row["runner"].endswith("-arm"), row["target"].endswith("-aarch64"))
            self.assertEqual(row["version"], PINS["version"])

    def test_retry_command_pins_commit_only_for_explicit_chroots(self):
        selected = ["fedora-rawhide-aarch64", "rhel-10-aarch64"]
        command = reconcile.command("f" * 40, selected)
        self.assertEqual(command[command.index("--commit") + 1], "f" * 40)
        self.assertEqual([command[i + 1] for i, arg in enumerate(command) if arg == "-r"], selected)
        self.assertNotIn("main", command)
        self.assertNotIn("epel", " ".join(command))
        with self.assertRaises(ValueError):
            state.retryable(state.fold(TARGETS, TARGETS, []), ["epel-10-aarch64"])

    def test_active_queued_and_older_failed_results(self):
        one = TARGETS[0]
        for status in ("pending", "waiting", "running", "starting", "importing"):
            results = state.fold(TARGETS, TARGETS, [(5, {one: status}), (1, {one: "failed"})])
            self.assertEqual(state.retryable(results, [one]), [])
        results = state.fold(TARGETS, TARGETS, [(2, {one: "failed"}), (1, self.success)])
        self.assertEqual(state.retryable(results, TARGETS), [])

    def test_reject_an_epel_dependency_and_distinguish_crb_metadata(self):
        for target in (n for n in TARGETS if not n.startswith("fedora-")):
            log = "BaseOS\nAppStream\nCentOS Stream 10 - CRB 26 kB/s\n"
            self.assertIn("metadata only", state.audit_repos(log, target))
            for transaction in (
                "libexample aarch64 2.4-1.el10 epel 7 k",
                "Extra Packages for Enterprise Linux 10",
                "libexample x86_64 2.4-1.el10 crb 7 k",
                "libexample aarch64 2.4-1.el10 codeready-builder-for-rhel-10-aarch64-rpms",
            ):
                with self.assertRaises(ValueError):
                    state.audit_repos(log + transaction, target)
            with self.assertRaises(ValueError):
                state.audit_repos("", target)

    def test_stale_and_wrong_arch_packages(self):
        pkg = {
            "name": "tern",
            "arch": "aarch64",
            "version": PINS["version"],
            "epoch": None,
            "release": PINS["release"] + ".el10",
        }
        for overrides in (
            {"release": "0.el10"},
            {"release": "1.fc45"},
            {"arch": "x86_64"},
            {"version": "0.0.0"},
            {"epoch": 2},
        ):
            with (
                patch.object(state, "api", return_value={"packages": [pkg | overrides]}),
                self.assertRaises(ValueError),
            ):
                state.artifact(1, "rhel-10-aarch64", PINS)
        with patch.object(state, "api", return_value={"packages": [pkg]}):
            self.assertTrue(state.artifact(1, "rhel-10-aarch64", PINS).endswith(".el10.aarch64"))

    def test_only_exact_tag_or_commit_counts_including_pre_srpm_queue(self):
        tag = "tern-" + PINS["version"] + "-" + PINS["release"]
        commit = "f" * 40
        jobs = [{"id": num, "state": "pending", "chroots": TARGETS} for num in (8, 7, 6)]

        def api(path, **params):
            return {"items": jobs if path == "build/list" else []}

        with (
            patch.object(state, "api", side_effect=api),
            patch.object(state, "scm", side_effect=["main", tag, commit]),
        ):
            found = state.rows(tag, commit, PINS)
        self.assertEqual([bid for bid, _ in found], [7, 6])
        self.assertEqual(found[0][1], dict.fromkeys(TARGETS, "pending"))

    def test_missing_native_verification_is_not_success(self):
        name = TARGETS[0]
        config = {"state": "succeeded", "result_url": state.RESULTS + name + "/00000001-tern/"}
        with (
            patch.object(state, "api", return_value=config),
            patch.object(state, "fetch", return_value=b"build complete"),
            self.assertRaisesRegex(ValueError, "native"),
        ):
            state.verify_logs(1, name)


if __name__ == "__main__":
    unittest.main()
