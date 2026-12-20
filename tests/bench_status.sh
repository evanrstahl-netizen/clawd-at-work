#!/bin/bash
# Median wall time of `clawd-status sessions` over 30 runs, in ms, in four set-ups, and of `clawd-status history` (the widget
# runs that one when the popup opens and every 15 s after, never in the steady state). All use throwaway state and config
# folders; the real ones are never touched.
#   1. 5 live session files, nothing to correct (the steady state). The sessions belong to this script's own process, so
#      none of them is pruned.
#   1b. The same 5 sessions with 6 subagents each (30 records of what a subagent is doing: the cleaned `agents` of each session).
#   2. 5 live session files of which 3 are corrected: a prompt whose Bash command is running (approved), a Bash tool whose
#      command is gone (interrupted) and a session that has been quiet for 12 minutes (stale). That is the dearest case: the
#      process tree is read, `stat` runs once and a second jq call puts the corrected records in order.
#   3. The same two questions asked of a process with 63 children that are all shells (the most clawd-status looks into: it
#      says nothing about a process with more than 64), none of them the command: every child's start time and command line
#      is read. Not a case that happens; the bound that makes sure it stays cheap.
#   4. The approved prompt of a command that is 120 KB long (a script pasted into the command): the command line is cut at its
#      end and compared on its first 60 characters. Bash's pattern removal takes time with the square of the length when its
#      pattern is not there, so each is guarded; this line is what notices an unguarded one.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
status=${CLAWD_STATUS:-$root/bin/clawd-status}   # CLAWD_STATUS=<path> times another copy of the script (the one before a change)
tmp=$(mktemp -d)
bg=()
many=
# stop what the set-ups started: the shells under $many with their `sleep`s, the sleeps in $bg, the shell that waits
cleanup() {
    local shell kid
    for shell in $(cat "/proc/${many:-0}/task/${many:-0}/children" 2> /dev/null); do
        for kid in $(cat "/proc/$shell/task/$shell/children" 2> /dev/null); do kill "$kid" 2> /dev/null || :; done
        kill "$shell" 2> /dev/null || :
    done
    kill ${many:-} "${bg[@]}" 2> /dev/null || :
    rm -rf "$tmp"
}
trap cleanup EXIT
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
    local runs=30 times=() i s e median_us label=$1
    shift
    for ((i = 0; i < runs; i++)); do
        s=${EPOCHREALTIME/./}
        "$status" "${@:-sessions}" > /dev/null
        e=${EPOCHREALTIME/./}
        times+=($((e - s)))
    done
    median_us=$(printf '%s\n' "${times[@]}" | sort -n | sed -n "$((runs / 2 + 1))p")
    printf '%s: median of %d runs: %d.%03d ms\n' "$label" "$runs" $((median_us / 1000)) $((median_us % 1000))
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
"$status" sessions | jq -e '(.sessions | length) == 5 and ([.sessions[] | has("state_source")] | any | not)' > /dev/null
measure "steady state, nothing to correct"

# 1b. 5 sessions with 6 agents each, as the hook writes them: a record with a detail of its own and a type
for i in 1 2 3 4 5; do
    sid=00000000-0000-4000-8000-00000000000$i
    agents=
    for a in 1 2 3 4 5 6; do
        agents+=${agents:+,}$(printf '{"id":"agent%d%d00000000000001","type":"general-purpose","activity":"bash","detail":"Bash · npm test -- --watch=false","since":%d,"started":%d}' \
            "$i" "$a" $((EPOCHSECONDS - 20)) $((EPOCHSECONDS - 5)))
    done
    jq -c --argjson agents "[$agents]" '. + {subagents: 6, agents: $agents}' "$CLAWD_STATE_DIR/sessions/$sid.json" > "$CLAWD_STATE_DIR/sessions/.$sid.tmp"
    mv "$CLAWD_STATE_DIR/sessions/.$sid.tmp" "$CLAWD_STATE_DIR/sessions/$sid.json"
done
"$status" sessions | jq -e '(.sessions | length) == 5 and ([.sessions[] | (.agents | length) == 6] | all)' > /dev/null
measure "5 sessions with 6 agents each"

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
"$status" history | jq -e '(.live | length) == 5 and (.ended | length) == 5' > /dev/null

measure "history, 10 files of 200 lines" history

# set-up 2. A shell whose command line has the shape of the Bash tool's (`... && eval '<command>' < /dev/null && pwd -P >| ...`)
# stands for the shell of an approved prompt.
bash -c "true && eval 'sleep 30' < /dev/null && pwd -P >| /dev/null" &
bg+=($!)
sleep 20 &
bg+=($!)
sleep 20 &
bg+=($!)
sleep 0.2
write_session 1 waiting none "Wants to run Bash: sleep 30" 20 null "$me" "$my_start"
write_session 2 working bash "Bash · sleep 300" 300 $((EPOCHSECONDS - 300)) "${bg[1]}" "$(start_of "${bg[1]}")"
write_session 3 working think "Thinking" 900 $((EPOCHSECONDS - 900)) "${bg[2]}" "$(start_of "${bg[2]}")"
touch -d "@$((EPOCHSECONDS - 100))" "$CLAWD_STATE_DIR/sessions/00000000-0000-4000-8000-000000000002.json"
touch -d "@$((EPOCHSECONDS - 720))" "$CLAWD_STATE_DIR/sessions/00000000-0000-4000-8000-000000000003.json"
"$status" sessions | jq -e '[.sessions[] | select(.session_id | endswith("1")) | .inferred] == ["approved"]
    and ([.sessions[] | select(.session_id | endswith("2")) | .inferred] == ["interrupted"])
    and ([.sessions[] | select(.session_id | endswith("3")) | .stale] == [true])' > /dev/null
measure "three sessions corrected"

# set-up 3. The sessions of a process whose 63 children are shells running `sleep`.
rm -f "$CLAWD_STATE_DIR"/sessions/* "$CLAWD_STATE_DIR"/sessions/.*.lock
rm -rf "$CLAWD_STATE_DIR/approved"
bash -c 'for ((i = 0; i < 63; i++)); do bash -c "sleep 20; :" & done; wait' > /dev/null 2>&1 &
many=$!
sleep 1
write_session 1 waiting none "Wants to run Bash: make -j8" 20 null "$many" "$(start_of "$many")"
write_session 2 working bash "Bash · sleep 300" 300 $((EPOCHSECONDS - 300)) "$many" "$(start_of "$many")"
touch -d "@$((EPOCHSECONDS - 100))" "$CLAWD_STATE_DIR/sessions/00000000-0000-4000-8000-000000000002.json"
"$status" sessions | jq -e '(.sessions | length) == 2 and ([.sessions[] | has("state_source")] | any | not)' > /dev/null
measure "63 child shells, none of them the command"

# set-up 4. One shell whose command line carries a command of 120 KB; the prompt shows the beginning of it.
rm -f "$CLAWD_STATE_DIR"/sessions/* "$CLAWD_STATE_DIR"/sessions/.*.lock
rm -rf "$CLAWD_STATE_DIR/approved"
big=$(head -c 120000 /dev/zero | tr '\0' x)
bash -c "true && eval 'echo $big; sleep 20' < /dev/null && pwd -P >| /dev/null" > /dev/null &
bg+=($!)
sleep 0.5
prompt="Wants to run Bash: echo ${big:0:55}"$'\u2026'
write_session 1 waiting none "$prompt" 20 null "$me" "$my_start"
"$status" sessions | jq -e '[.sessions[] | .inferred] == ["approved"]' > /dev/null
measure "a 120 KB command line, approved"
