#!/bin/bash
# Median wall time of `clawd-status sessions` over 30 runs, in ms, in two set-ups. Both use throwaway state and config
# folders; the real ones are never touched.
#   1. 5 live session files, nothing to correct (the steady state). The sessions belong to this script's own process, so
#      none of them is pruned.
#   2. 5 live session files of which 3 are corrected: a prompt whose Bash command is running (approved), a Bash tool whose
#      command is gone (interrupted) and a session that has been quiet for 12 minutes (stale). That is the dearest case: the
#      process tree is read, `stat` runs once and a second jq call puts the corrected records in order.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
bg=()
trap 'kill "${bg[@]}" 2> /dev/null || :; rm -rf "$tmp"' EXIT
export CLAWD_STATE_DIR=$tmp/state CLAWD_CONFIG_DIR=$tmp/config HOME=$tmp/home
mkdir -p "$HOME" "$CLAWD_STATE_DIR/sessions"

# field 22 of /proc/<pid>/stat
start_of() {
    local line
    read -r line < "/proc/$1/stat"
    set -- ${line##*) }
    echo "${20}"
}
me=$$
my_start=$(start_of "$me")

measure() {
    local runs=30 times=() i s e median_us
    for ((i = 0; i < runs; i++)); do
        s=${EPOCHREALTIME/./}
        "$root/bin/clawd-status" sessions > /dev/null
        e=${EPOCHREALTIME/./}
        times+=($((e - s)))
    done
    median_us=$(printf '%s\n' "${times[@]}" | sort -n | sed -n "$((runs / 2 + 1))p")
    printf '%s: median of %d runs: %d.%03d ms\n' "$1" "$runs" $((median_us / 1000)) $((median_us % 1000))
}

# write_session <n> <state> <activity> <detail> <since age> <turn age or null> <pid> <pid_start>
write_session() {
    local sid=00000000-0000-4000-8000-00000000000$1
    printf '{"session_id":"%s","cwd":"/tmp/work","project":"work","state":"%s","activity":"%s","detail":"%s","since":%d,"turn_started":%s,"subagents":0,"pid":%d,"pid_start":"%s","host":"konsole","konsole":{"service":":1.9","window":"/Windows/1","session":"/Sessions/%d"},"account":{"label":"Work","color":"#5aa9e6"}}\n' \
        "$sid" "$2" "$3" "$4" $((EPOCHSECONDS - $5)) "$6" "$7" "$8" "$1" > "$CLAWD_STATE_DIR/sessions/$sid.json"
    : > "$CLAWD_STATE_DIR/sessions/.$sid.lock"
}

i=0
for state in waiting error working done ready; do
    i=$((i + 1))
    write_session "$i" "$state" read "Read · sampler.py" $((30 * i)) null "$me" "$my_start"
done
"$root/bin/clawd-status" sessions | jq -e '(.sessions | length) == 5 and ([.sessions[] | has("state_source")] | any | not)' > /dev/null
measure "steady state, nothing to correct"

# set-up 2. A shell whose command line carries `eval 'sleep 30'` stands for the Bash tool's shell of an approved prompt.
bash -c "eval 'sleep 30'; :" &
bg+=($!)
sleep 60 &
bg+=($!)
sleep 60 &
bg+=($!)
sleep 0.2
write_session 1 waiting none "Wants to run Bash: sleep 30" 20 null "$me" "$my_start"
write_session 2 working bash "Bash · sleep 300" 300 $((EPOCHSECONDS - 300)) "${bg[1]}" "$(start_of "${bg[1]}")"
write_session 3 working think "Thinking" 900 $((EPOCHSECONDS - 900)) "${bg[2]}" "$(start_of "${bg[2]}")"
touch -d "@$((EPOCHSECONDS - 100))" "$CLAWD_STATE_DIR/sessions/00000000-0000-4000-8000-000000000002.json"
touch -d "@$((EPOCHSECONDS - 720))" "$CLAWD_STATE_DIR/sessions/00000000-0000-4000-8000-000000000003.json"
"$root/bin/clawd-status" sessions | jq -e '[.sessions[] | select(.session_id | endswith("1")) | .inferred] == ["approved"]
    and ([.sessions[] | select(.session_id | endswith("2")) | .inferred] == ["interrupted"])
    and ([.sessions[] | select(.session_id | endswith("3")) | .stale] == [true])' > /dev/null
measure "three sessions corrected"
