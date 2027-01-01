"""Offline regression cases for the disposable DNF workers."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import desktop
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

    def test_fedora_needs_a_hard_requirement_and_installed_webkitgtk_provider(self):
        worker = self.worker
        worker.TARGET = "fedora-45-x86_64"
        library = "libwebkit2gtk-4.1.so.0()(64bit)"
        with patch.object(worker, "run", return_value="webkit2gtk4.1-2.54.5") as run:
            for deps in ([], ["libwebkitgtk-6.0.so.4()(64bit)"], ["webkit2gtk4.1-devel"]):
                with self.subTest(deps=deps), self.assertRaisesRegex(RuntimeError, "hard WebKit"):
                    worker.verify_requirements(deps)
            worker.verify_requirements([library])
            run.assert_called_once_with("rpm", "-q", "--whatprovides", library)
            run.return_value = ""
            with self.assertRaisesRegex(RuntimeError, "provider"):
                worker.verify_requirements([library])

    def test_el10_does_not_require_an_unavailable_browser_or_epel(self):
        for target in ("centos-stream-10-aarch64", "rhel-10-x86_64"):
            self.worker.TARGET = target
            self.worker.verify_requirements(["bash", "libEGL.so.1()(64bit)"])
            for dependency in ("epel-release", "libwebkit2gtk-4.1.so.0()(64bit)", "libWPEWebKit"):
                with (
                    self.subTest(target=target, dependency=dependency),
                    self.assertRaises(RuntimeError),
                ):
                    self.worker.verify_requirements([dependency])

    def test_browser_load_error_fails_even_when_the_block_opens_and_is_closed(self):
        def cli(command, request, *args):
            op = json.loads(request)
            commands.append(op["op"])
            if op["op"] == "open":
                return '{"ok":{"block":42}}'
            self.assertEqual(op["block"], 42)
            if op["op"] == "state":
                return '{"ok":{"loading":false,"error":"libwebkit2gtk-4.1.so.0 not found"}}'
            return '{"ok":{}}'

        commands = []
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(RuntimeError, "libwebkit"):
            desktop.exercise_browser(cli, "7", Path(tmp))
        self.assertEqual(commands, ["open", "state", "close"])

    def test_external_links_require_the_explicit_default_browser_response(self):
        def rejected(message):
            output = json.dumps({"error": {"kind": "unsupported", "message": message}})
            return Mock(side_effect=subprocess.CalledProcessError(1, "tern", output=output))

        with redirect_stdout(StringIO()):
            desktop.check_external_links(rejected("web links open in the default browser here"), "7")
        with self.assertRaisesRegex(RuntimeError, "Unexpected browser error"):
            desktop.check_external_links(rejected("missing web engine"), "7")
        with self.assertRaisesRegex(RuntimeError, "embedded browser"):
            desktop.check_external_links(Mock(return_value='{"ok":{"block":42}}'), "7")

    def test_close_second_window_via_daemon_to_avoid_recovery_mode(self):
        gui = Mock()
        gui.wait.return_value = 0
        stop = Mock()
        desktop.finish_session(gui, Path("/tmp/session.sock"), stop)
        stop.assert_called_once_with("daemon", "stop", "--socket", "/tmp/session.sock")
        gui.wait.assert_called_once_with(timeout=30)
        gui.terminate.assert_not_called()
        gui.wait.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "exit cleanly"):
            desktop.finish_session(gui, Path("/tmp/session.sock"), stop)

    def test_a_deliberate_daemon_stop_does_not_hold_the_next_display(self):
        sessions = []

        def stop(socket):
            held = socket.with_suffix(".sock.held")
            self.assertFalse(held.exists())
            held.touch()
            sessions.append(socket)

        with patch.object(desktop, "exercise_window", side_effect=stop):
            desktop.main()
            desktop.main()
        self.assertNotEqual(sessions[0], sessions[1])
        self.assertFalse(any(s.parent.exists() for s in sessions))

    def test_gui_waits_for_a_late_socket_but_detects_an_exited_window(self):
        gui = Mock()
        gui.poll.return_value = None
        socket = Mock()
        socket.is_socket.side_effect = [False, False, True]
        with patch.object(desktop.time, "sleep") as pause:
            desktop.wait_for_daemon(gui, socket)
        self.assertEqual(pause.call_count, 2)
        gui.poll.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "client exited"):
            desktop.wait_for_daemon(gui, socket)

    def test_graphical_rechecks_select_the_requested_private_display(self):
        worker = self.worker
        worker.PLAN.update(version="1.0.7", upstream_commit="a" * 40)
        for display in ("wayland-rpm", "wayland-kwin"):
            with (
                patch.object(worker, "binary_digest", return_value="unchanged"),
                patch.object(worker.subprocess, "run") as launch,
                patch.object(worker, "audit"),
                patch.object(Path, "read_text", return_value="keep me"),
                redirect_stdout(StringIO()),
            ):
                worker.exercise(display=display)
            self.assertEqual(launch.call_count, 2)
            shell, graphical = (call.args[0] for call in launch.call_args_list)
            self.assertIn("/check/smoke.py", shell)
            self.assertEqual(graphical[-1], "/check/desktop.py")
            for argv in (shell, graphical):
                self.assertEqual(argv[:4], ["runuser", "-u", "terncheck", "--"])
                self.assertIn("XDG_RUNTIME_DIR=/exchange/wayland", argv)
                self.assertEqual(
                    [a for a in argv if a.startswith("WAYLAND_DISPLAY=")],
                    ["WAYLAND_DISPLAY=" + display],
                )

    def test_packaging_upgrade_prefers_previous_revision_of_same_upstream_version(self):
        previous = evidence.previous_release(
            {"version": "1.0.8", "release": "2"}, "fedora-45-x86_64", "tern-1.0.8-2.fc45.x86_64"
        )
        self.assertEqual(previous["nevra"], "tern-1.0.8-1.fc45.x86_64")
        self.assertEqual(previous["build"], 11624488)

    def test_next_update_uses_latest_packaging_revision_for_upgrade(self):
        previous = evidence.previous_release(
            {"version": "1.0.8", "release": "3"}, "fedora-45-x86_64", "tern-1.0.8-3.fc45.x86_64"
        )
        self.assertEqual(previous["nevra"], "tern-1.0.8-2.fc45.x86_64")
        self.assertEqual(previous["build"], 11640004)

    def test_recorded_upgrade_requires_older_signed_release_and_matching_abi(self):
        target = self.worker.TARGET
        nevra = "tern-1.0.8-1.el10.aarch64"
        current = {"version": "1.0.8", "release": "1"}
        old = evidence.previous_release(current, target, nevra)
        self.assertEqual(old["build"], 11623317)
        self.assertEqual(old["nevra"], self.worker.PLAN["nevra"])
        for version in ("1.0.6", "1.0.7"):
            self.assertIsNone(evidence.previous_release(dict(current, version=version), target, nevra))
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
            {"version": "1.0.8", "release": "1"}, worker.TARGET, "tern-1.0.8-1.el10.aarch64"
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
