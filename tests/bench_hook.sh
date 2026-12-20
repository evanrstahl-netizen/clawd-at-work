#!/bin/bash
# Median wall time of clawd-hook over 50 runs each, in ms: first on the PreToolUse fixture (no change of state, so no
# history line), then on UserPromptSubmit and Stop one after the other (every run changes the state, so every run appends
# a line to the session's history). Both must stay under 20 ms.
# Uses throwaway state and config folders; the real ones are never touched.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export CLAWD_STATE_DIR=$tmp/state CLAWD_CONFIG_DIR=$tmp/config HOME=$tmp/home
mkdir -p "$HOME"

runs=50

# median_of <label> <fixture>...: runs the hook on the fixtures in turn, $runs times in all
median_of() {
    local label=$1 i
    shift
    local -a fixtures=("$@") times=()
    for ((i = 0; i < runs; i++)); do
        start=${EPOCHREALTIME/./}
        "$root/bin/clawd-hook" < "$root/tests/fixtures/${fixtures[i % ${#fixtures[@]}]}.json"
        end=${EPOCHREALTIME/./}
        times+=($((end - start)))
    done
    median_us=$(printf '%s\n' "${times[@]}" | sort -n | sed -n "$((runs / 2 + 1))p")
    printf 'median of %d runs: %d.%03d ms%s\n' "$runs" $((median_us / 1000)) $((median_us % 1000)) "$label"
}

median_of "" PreToolUse_Edit
rm -rf "$CLAWD_STATE_DIR"
median_of " (a history line each run)" UserPromptSubmit Stop
lines=$(wc -l < "$CLAWD_STATE_DIR/history"/*.jsonl)
((lines == runs)) || { echo "expected $runs history lines, found $lines" >&2; exit 1; }
