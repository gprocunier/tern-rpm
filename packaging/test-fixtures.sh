#!/usr/bin/env bash
set -euo pipefail
fixtures=lib/term/tests/fixtures
source_file=lib/term/src/screen/snapshot_legacy.rs
if [[ -f $fixtures/screen-tss5.bin && -f $fixtures/history-tsh3.bin ]]; then exit 0; fi
if [[ -e $fixtures/screen-tss5.bin || -e $fixtures/history-tsh3.bin ]]; then
    echo 'Incomplete legacy fixture set' >&2
    exit 1
fi
echo "66aba6fc2d888cdf29173c92e587d50558ad51abff8b602df179b58f32ab1422  $source_file" | sha256sum -c -
echo 'Upstream omits screen-tss5.bin and history-tsh3.bin. Skipping three legacy snapshot tests.'
patch --fuzz=0 -p1 "$@" < "$(dirname "$0")/missing-fixtures.patch"
