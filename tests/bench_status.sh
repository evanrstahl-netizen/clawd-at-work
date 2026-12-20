#!/bin/bash
# Median wall time of `clawd-status sessions` over 30 runs with 5 live session files, in ms; then of `clawd-status
# history` with a history of 200 lines for each of them and for 5 sessions that ended (the widget runs that one when the
# popup opens and every 15 s after, never in the steady state).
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

# history: 10 files of 200 lines (the last 5 of them end), one change of state every 20 s
mkdir -p "$CLAWD_STATE_DIR/history"
for i in 1 2 3 4 5 6 7 8 9 10; do
    sid=00000000-0000-4000-8000-0000000000$(printf %02d $i)
    states=(working waiting working done)
    for ((n = 0; n < 200; n++)); do
        printf '{"t":%d,"state":"%s","activity":"none","detail":"Edit · sampler.py","project":"work","account":{"label":"Work","color":"#5aa9e6"},"prev_detail":"Read · notes.md"}\n' \
            $((EPOCHSECONDS - 4000 + 20 * n)) "${states[n % 4]}"
    done > "$CLAWD_STATE_DIR/history/$sid.jsonl"
    ((i <= 5)) || printf '{"t":%d,"state":"ended","activity":"none","detail":"Session ended","project":"work","account":{"label":"Work","color":"#5aa9e6"}}\n' \
        $((EPOCHSECONDS - 30)) >> "$CLAWD_STATE_DIR/history/$sid.jsonl"
done
"$root/bin/clawd-status" history | jq -e '(.live | length) == 5 and (.ended | length) == 5' > /dev/null

times=()
for ((i = 0; i < runs; i++)); do
    s=${EPOCHREALTIME/./}
    "$root/bin/clawd-status" history > /dev/null
    e=${EPOCHREALTIME/./}
    times+=($((e - s)))
done
median_us=$(printf '%s\n' "${times[@]}" | sort -n | sed -n "$((runs / 2 + 1))p")
printf 'median of %d runs: %d.%03d ms (history, 10 files of 200 lines)\n' "$runs" $((median_us / 1000)) $((median_us % 1000))
