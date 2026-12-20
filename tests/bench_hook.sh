#!/bin/bash
# Median wall time of clawd-hook on the PreToolUse fixture over 50 runs, in ms.
# Uses throwaway state and config folders; the real ones are never touched.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export CLAWD_STATE_DIR=$tmp/state CLAWD_CONFIG_DIR=$tmp/config HOME=$tmp/home
mkdir -p "$HOME"

runs=50
times=()
for ((i = 0; i < runs; i++)); do
    start=${EPOCHREALTIME/./}
    "$root/bin/clawd-hook" < "$root/tests/fixtures/PreToolUse_Edit.json"
    end=${EPOCHREALTIME/./}
    times+=($((end - start)))
done
median_us=$(printf '%s\n' "${times[@]}" | sort -n | sed -n "$((runs / 2 + 1))p")
printf 'median of %d runs: %d.%03d ms\n' "$runs" $((median_us / 1000)) $((median_us % 1000))
