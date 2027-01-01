#!/usr/bin/env bash
# Controller on a native runner. The target has no access to the Docker socket,
# the repository, a GitHub token, VORPAL's HOME, or COPR credentials.
set -euo pipefail
: "${TARGET:?}" "${BUILD_ID:?}" "${BUILD_STATE:?}" "${EXPECTED_VERSION:?}" "${EXPECTED_COMMIT:?}"
engine=${ENGINE:-docker}
arch=${TARGET##*-}
[[ $(uname -m) == "$arch" ]] || { echo 'Use a matching native runner.' >&2; exit 1; }
work=$(mktemp -d)
label="tern-check-$$-${RANDOM}"
side="$label-weston"
kwin="$label-kwin"
helper="$label-helper"
volume="$label-vol"
default_volume="$label-default-vol"
cleanup() {
    "$engine" rm -f "$label" "$side" "$kwin" >/dev/null 2>&1 || true
    "$engine" volume rm "$volume" "$default_volume" >/dev/null 2>&1 || true
    "$engine" image rm "$helper" >/dev/null 2>&1 || true
    rm -rf -- "$work"
}
trap cleanup EXIT
python3 -B scripts/evidence.py "$work/plan.json"
ubi=0
repos=
plugin=dnf-plugins-core
case $TARGET in
    fedora-*)
        release=${TARGET#fedora-}
        image=registry.fedoraproject.org/fedora:${release%-*}
        plugin=dnf5-plugins ;;
    centos-stream-10-*)
        image=quay.io/centos/centos:stream10
        repos=baseos,appstream ;;
    rhel-10-*)
        if [[ -n ${RHEL_TEST_IMAGE:-} ]]; then
            image="$RHEL_TEST_IMAGE"
            repos="rhel-10-for-$arch-baseos-rpms,rhel-10-for-$arch-appstream-rpms"
        else
            image=registry.access.redhat.com/ubi10/ubi:latest
            repos="ubi-10-for-$arch-baseos-rpms,ubi-10-for-$arch-appstream-rpms"
            ubi=1
            echo "::warning::Testing $TARGET in UBI 10. Full RHEL DNF lifecycle checks remain open."
        fi ;;
    *) echo "Unknown target" >&2; exit 1 ;;
esac
inside() { "$engine" exec "$label" "$@"; }
provision() {
    "$engine" run -d --name "$label" --user 0:0 \
        -e BASE_REPOS="$repos" -e UBI_ONLY="$ubi" "$@" sleep infinity >/dev/null
    # The target container expands these variables.
    # shellcheck disable=SC2016
    inside bash -ec '
    args=()
    if [[ -n $BASE_REPOS ]]; then args+=("--disablerepo=*" "--enablerepo=$BASE_REPOS"); fi
    dnf -q -y "${args[@]}" --setopt=install_weak_deps=False --setopt=gpgcheck=True \
        install "$1" python3 rpm gnupg2 shadow-utils desktop-file-utils util-linux
    mkdir -p /check /exchange/wayland
    chmod 1777 /exchange
    chown 1000:1000 /exchange/wayland
    chmod 0700 /exchange/wayland
    ' _ "$plugin"
    "$engine" cp "$work/plan.json" "$label:/exchange/plan.json"
    for f in scripts/smoke.py tests/{runtime,desktop}.py; do
        "$engine" cp "$f" "$label:/check/${f##*/}"
    done
}
test_phase() { inside python3 -B /check/runtime.py "$1"; }
wait_display() {
    # The inner shell receives the socket name as its first argument.
    # shellcheck disable=SC2016
    inside bash -ec '
        for i in {1..200}; do
            if [[ -S /exchange/wayland/$1 ]]; then exit 0; fi
            sleep 0.1
        done
        echo "Missing Wayland socket $1" >&2
        exit 1
    ' _ "$1"
}
"$engine" volume create "$volume" >/dev/null
provision --pull=always -v "$volume:/exchange:z" "$image"
test_phase prepare
"$engine" build --quiet -t "$helper" - < tests/Helperfile
"$engine" run -d --name "$side" --network=none --user 1000:1000 \
    -v "$volume:/exchange:z" -e XDG_RUNTIME_DIR=/exchange/wayland "$helper" \
    weston --backend=headless --renderer=pixman --shell=kiosk-shell.so \
    --width=1360 --height=856 --socket=wayland-rpm --idle-time=0 >/dev/null
wait_display wayland-rpm
test_phase exercise
"$engine" cp tests/lower.sh "$side:/tmp/lower.sh"
"$engine" exec "$side" bash /tmp/lower.sh "$EXPECTED_VERSION"
test_phase upgrade
test_phase prior
prior_result=$(inside bash -ec 'if test -f /exchange/upgrade-result; then cat /exchange/upgrade-result; fi')
test_phase smoke
test_phase remove
# Reuse only the pristine base image. Keep package caches, users, signing
# keys, desktop state and display sockets independent in the two roots.
clean_image=$("$engine" inspect --format '{{.Image}}' "$label")
"$engine" rm -f "$label" "$side" >/dev/null
"$engine" volume create "$default_volume" >/dev/null
provision --pull=never -v "$default_volume:/exchange:z" "$clean_image"
# KWin runs alongside the default install. Its KDE dependencies remain
# outside the target root, just as Weston's did for the core installation.
"$engine" run -d --name "$kwin" --network=none --user 1000:1000 \
    --cap-drop=ALL --security-opt no-new-privileges -v "$default_volume:/exchange:z" \
    -e XDG_RUNTIME_DIR=/exchange/wayland -e LIBGL_ALWAYS_SOFTWARE=1 "$helper" \
    dbus-run-session -- /home/terncheck/kwin_wayland --virtual --width 1360 --height 856 \
    --socket wayland-kwin --no-global-shortcuts --no-kactivities >/dev/null
wait_display wayland-kwin
"$engine" exec "$kwin" rpm -q kwin
test_phase defaults
python3 - "$work/plan.json" "$image" "$ubi" "$prior_result" <<'PY'
import json, os, sys
from pathlib import Path
plan=json.loads(Path(sys.argv[1]).read_text())
name, url, nevra = (plan[k] for k in ("target","url","nevra"))
message=f"### [{name}]({url})\n\n`{nevra}` on `{sys.argv[2]}`\n\n"
message+=f"Build repositories — {plan['policy']}.\n\n"
if name.startswith("fedora-"):
    message+="Both Fedora installs required WebKitGTK 4.1 and ran JavaScript in a local browser block.\n\n"
else:
    message+="EL 10 installed without EPEL, WPE or WebKit and selected the system browser for links.\n\n"
message+="Passed RPM signing key, DNF origin, fresh install, CLI, shell, reconnect, desktop, Weston, signed lower-revision upgrade, removal and user data checks.\n"
message+="\nA second clean root passed installation with default weak dependencies, a current-version upgrade, CLI and KWin reattachment, removal, user data checks and repository disablement.\n"
if sys.argv[4]:
    message+=f"\n{sys.argv[4]}.\n"
else:
    message+="\nNo matching archived version tested. The signed lower test revision passed.\n"
if check := plan.get("installed_test"):
    message+=f"\n[Native RHEL Mock test]({check['url']}) matched the signed header and passed the parent-repo installation, nine loader checks, PTY and Mutter Wayland reattachment.\n"
if sys.argv[3]=="1":
    message+="\n**Direct DNF plugin, upgrade and removal tested only in UBI. These full RHEL checks remain open.**\n"
print(message)
if "GITHUB_STEP_SUMMARY" in os.environ:
    with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f: f.write(message)
PY
if [[ $ubi == 1 ]]; then
    echo "::error::Full RHEL 10 DNF plugin, upgrade and removal need an entitled test root ($TARGET). UBI checks passed."
    exit 2
fi
