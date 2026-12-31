"""Exercise eight-target reconciliation without contacting COPR."""

import hashlib
import os
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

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

    def test_authenticated_retry_checks_for_late_queue_arrival(self):
        failed, late = "fedora-rawhide-x86_64", "rhel-10-aarch64"
        first = self.success | {failed: "failed", late: "failed"}
        before = state.fold(TARGETS, TARGETS, [(1, first)])
        after = state.fold(TARGETS, TARGETS, [(1, first), (2, {late: "pending"})])
        args = SimpleNamespace(tag="tern-1.0.7-1", retry=TARGETS, execute=True)
        client = Mock()
        auth = client.create_from_config_file.return_value.project_proxy.auth_check
        auth.return_value = SimpleNamespace(name="greg-at-redhat")
        copr = SimpleNamespace(Client=client)
        with (
            patch.dict(sys.modules, {"copr.v3": copr}),
            patch.dict(os.environ, {"GITHUB_ACTIONS": ""}),
            patch.object(reconcile, "snapshot", return_value=after),
            patch.object(
                reconcile.subprocess, "run", return_value=SimpleNamespace(returncode=0)
            ) as run,
            redirect_stdout(StringIO()),
        ):
            reconcile.recover(args, "a" * 40, PINS, before)
            self.assertEqual(run.call_args.args[0], reconcile.command("a" * 40, [failed]))
            self.assertEqual(run.call_count, 1)
            auth.return_value = SimpleNamespace(name="wrong-account")
            with self.assertRaisesRegex(ValueError, "Wrong COPR"):
                reconcile.recover(args, "a" * 40, PINS, before)
            with (
                patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}),
                self.assertRaisesRegex(ValueError, "local clients"),
            ):
                reconcile.recover(args, "a" * 40, PINS, before)
            self.assertEqual(run.call_count, 1)

    def test_missing_delivery_links_to_real_project(self):
        self.assertEqual(state.build_url(0), state.PROJECT_URL + "builds/")
        self.assertEqual(state.build_url(1), state.PROJECT_URL + "build/1/")

    def test_pulp_location_requires_the_digest_of_the_build_specific_rpm(self):
        name = "centos-stream-10-x86_64"
        nevra = "tern-1.0.7-1.el10.x86_64"
        base = state.RESULTS + name + "/"
        raw = b"\xed\xab\xee\xdbtest"
        with patch.object(state, "fetch", return_value=raw) as fetch:
            result = state.release_files(11623317, name, nevra)
        self.assertEqual(result["rpm_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(fetch.call_args.args[0], base + "11623317-tern/" + nevra + ".rpm")
        self.assertIn(base + "Packages/t/" + nevra + ".rpm", result["locations"])
        self.assertNotIn(base + "Packages/t/tern-1.0.6-1.el10.x86_64.rpm", result["locations"])
        with patch.object(state, "fetch", return_value=b"Bad Gateway"), self.assertRaises(ValueError):
            state.release_files(11623317, name, nevra)

    def test_native_verification_selects_the_recorded_target_and_propagates_incomplete(self):
        target = "rhel-10-aarch64"
        with (
            patch.object(reconcile.platform, "machine", return_value="aarch64"),
            patch.object(
                reconcile.subprocess, "run", return_value=SimpleNamespace(returncode=2)
            ) as run,
        ):
            with self.assertRaisesRegex(ValueError, "running"):
                reconcile.verify_target(target, PINS, {target: (42, "running")})
            with self.assertRaisesRegex(ValueError, "architecture"):
                reconcile.verify_target("rhel-10-x86_64", PINS, {"rhel-10-x86_64": (15, "succeeded")})
            result = reconcile.verify_target(target, PINS, {target: (42, "succeeded")})
            self.assertEqual(result, 2)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0], ["tests/verify-target.sh"])
            env = run.call_args.kwargs["env"]
            self.assertEqual(env["TARGET"], target)
            self.assertEqual(env["BUILD_ID"], "42")
            self.assertEqual(env["EXPECTED_VERSION"], PINS["version"])
            self.assertEqual(env["EXPECTED_COMMIT"], PINS["upstream_commit"])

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
        # Subproject tests can enter the queue without source metadata. They
        # must never count as an in-flight release or a reason to retry Tern.
        jobs.insert(
            0,
            {
                "id": 9,
                "state": "pending",
                "chroots": TARGETS[-2:],
                "project_dirname": "tern:custom:installed-7",
            },
        )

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
            state.verify_logs(1, name, PINS)

    def test_complete_builder_log_required_even_if_srpm_log_exists(self):
        target = "rhel-10-aarch64"
        base = state.RESULTS + target + "/00000001-tern/"
        config = {"state": "succeeded", "result_url": base}
        files = {
            "root.log.gz": b"BaseOS AppStream",
            "build.log.gz": b"rpmbuild -bs tern.spec",
            "builder-live.log.gz": b"PTY output, client detach, reconnect, same PID and shell state passed\n"
            b"test result: ok. 1130 passed; 0 failed",
        }

        def fetch(url, limit):
            return files[url.removeprefix(base)]

        with (
            patch.object(state, "api", return_value=config),
            patch.object(state, "fetch", side_effect=fetch),
            patch.object(state, "verify_recipe") as verify_recipe,
            redirect_stdout(StringIO()),
        ):
            self.assertEqual(state.verify_logs(1, target, PINS), "BaseOS + AppStream")
            verify_recipe.assert_called_once_with(files["builder-live.log.gz"].decode(), target, PINS)
            files["builder-live.log.gz"] += b"\nlibexample aarch64 2.4-1.el10 epel 7 k"
            with self.assertRaisesRegex(ValueError, "used EPEL"):
                state.verify_logs(1, target, PINS)

    def test_release_recipe_is_pinned_to_the_actual_architecture_and_commit(self):
        name = "centos-stream-10-aarch64"
        arch = "aarch64-unknown-linux-gnu"
        version, commit = PINS["version"], PINS["upstream_commit"]
        good = (
            f"host: {arch}\nCargo.lock: OK\nCARGO_NET_OFFLINE=true\n"
            f"TERN_VERSION={version}\nTERN_BUILD_COMMIT={commit}\n"
            "cargo build -p tern --bin tern --no-default-features "
            f"--features tern/luau-jit,tern/devtools --profile ci --locked --offline --target {arch}\n"
            f"cargo test --profile ci --frozen --target {arch} -p stencil-term --lib\n"
            f"tern {version} ({commit[:7]}) ELF aarch64 full commit {commit}\n"
        )
        state.verify_recipe(good, name, PINS)
        for changed in (
            good.replace("aarch64", "x86_64"),
            good.replace("--offline", ""),
            good.replace("tern/devtools", "tern/default"),
            good.replace(commit, "0" * 40),
            good.replace("CARGO_NET_OFFLINE=true", "CARGO_NET_OFFLINE=false"),
            good + "RUSTFLAGS=-Ctarget-cpu=native\n",
        ):
            with self.assertRaises(ValueError):
                state.verify_recipe(changed, name, PINS)


if __name__ == "__main__":
    unittest.main()
