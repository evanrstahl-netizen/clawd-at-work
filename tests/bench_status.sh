#!/bin/bash
# Median wall time of `clawd-status sessions` over 30 runs with 5 live session files, in ms.
# Uses throwaway state and config folders; the real ones are never touched. The sessions belong to this
# script's own process, so none of them is pruned.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export CLAWD_STATE_DIR=$tmp/state CLAWD_CONFIG_DIR=$tmp/config HOME=$tmp/home
mkdir -p "$HOME" "$CLAWD_STATE_DIR/sessions"

read -r stat < "/proc/$$/stat"
set -- ${stat##*) }
start=${20}

i=0
for state in waiting error working done ready; do
    i=$((i + 1))
    sid=00000000-0000-4000-8000-00000000000$i
    printf '{"session_id":"%s","cwd":"/tmp/work","project":"work","state":"%s","activity":"read","detail":"Read · sampler.py","since":%d,"turn_started":null,"subagents":%d,"pid":%d,"pid_start":"%s","host":"konsole","konsole":{"service":":1.9","window":"/Windows/1","session":"/Sessions/%d"},"account":{"label":"Work","color":"#5aa9e6"}}\n' \
        "$sid" "$state" $((EPOCHSECONDS - 30 * i)) $((i % 3)) $$ "$start" "$i" > "$CLAWD_STATE_DIR/sessions/$sid.json"
    : > "$CLAWD_STATE_DIR/sessions/.$sid.lock"
done
"$root/bin/clawd-status" sessions | jq -e '(.sessions | length) == 5' > /dev/null

runs=30
times=()
for ((i = 0; i < runs; i++)); do
    s=${EPOCHREALTIME/./}
    "$root/bin/clawd-status" sessions > /dev/null
    e=${EPOCHREALTIME/./}
    times+=($((e - s)))
done
median_us=$(printf '%s\n' "${times[@]}" | sort -n | sed -n "$((runs / 2 + 1))p")
printf 'median of %d runs: %d.%03d ms\n' "$runs" $((median_us / 1000)) $((median_us % 1000))
