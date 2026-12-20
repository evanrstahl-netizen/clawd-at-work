#!/bin/bash
# Median wall time of clawd-hook over 50 runs each, in ms: first on the PreToolUse fixture (no change of state, so no
# history line), then on UserPromptSubmit and Stop one after the other (every run changes the state, so every run appends
# a line to the session's history), then, in a session that holds 20 live subagents, on the tool events of those subagents
# (each rewrites its agent's record) and on a SubagentStart and a SubagentStop. All must stay under 20 ms.
# Uses throwaway state and config folders; the real ones are never touched. CLAWD_HOOK=<path> times another copy of the hook
# (the one before a change, say) in place of bin/clawd-hook.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
hook=${CLAWD_HOOK:-$root/bin/clawd-hook}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export CLAWD_STATE_DIR=$tmp/state CLAWD_CONFIG_DIR=$tmp/config HOME=$tmp/home
mkdir -p "$HOME"

runs=50
fixtures=$root/tests/fixtures

# median_of <label> <fixture>...: runs the hook on the fixtures in turn, $runs times in all
median_of() {
    local label=$1 i
    shift
    local -a names=("$@") times=()
    for ((i = 0; i < runs; i++)); do
        start=${EPOCHREALTIME/./}
        "$hook" < "$fixtures/${names[i % ${#names[@]}]}.json"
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

# 20 live subagents: the tool events of each of them (a payload of the captured PreToolUse and PostToolUse of a subagent's
# Read, for agent-1 ... agent-20), one after the other
rm -rf "$CLAWD_STATE_DIR"
fixtures=$tmp/fixtures
mkdir "$fixtures"
cp "$root"/tests/fixtures/{PreToolUse_Edit,PostToolUse,SubagentStart,SubagentStop}.json "$fixtures"
names=()
for ((i = 1; i <= 20; i++)); do
    for kind in SubagentStart PreToolUse_Read_subagent PostToolUse_Read_subagent; do
        sed "s/agentfixture0000001/agent-$i/" "$root/tests/fixtures/$kind.json" > "$fixtures/$kind-$i.json"
    done
    "$hook" < "$fixtures/SubagentStart-$i.json"
    names+=("PreToolUse_Read_subagent-$i" "PostToolUse_Read_subagent-$i")
done
agents=$(jq '.agents // .subagent_ids | length' "$CLAWD_STATE_DIR/sessions"/*.json)
((agents == 20)) || { echo "expected 20 live subagents, found $agents" >&2; exit 1; }
median_of " (20 live subagents, a tool event of one of them)" "${names[@]}"
median_of " (20 live subagents, the lead's own tool event)" PreToolUse_Edit PostToolUse
median_of " (20 live subagents, a SubagentStart of a 21st that a SubagentStop then removes)" SubagentStart SubagentStop
agents=$(jq '.agents // .subagent_ids | length' "$CLAWD_STATE_DIR/sessions"/*.json)
((agents == 20)) || { echo "expected 20 live subagents at the end, found $agents" >&2; exit 1; }
