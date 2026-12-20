# Internals

The reference material behind the [README](../README.md): what the hook writes, how events turn into states, how the
status script and the widget read it, and the details of the buttons that start programs. You do not need any of this to
use the widget. It is here for when something looks wrong, or when you want to change the code.

Contents: [the hook](#the-hook), [the session file](#the-session-file), [events and states](#events-and-states),
[subagents and open prompts](#subagents-and-open-prompts), [what clawd-status adds](#what-clawd-status-sessions-adds),
[what the process tree adds](#what-the-process-tree-adds), [Go to session](#go-to-session), [Services](#services), [New session](#new-session),
[Programs the widget starts](#programs-the-widget-starts), [Agent teams](#agent-teams-and-the-meeting-room),
[The office drawing](#the-office-drawing).

## The hook

`bin/clawd-hook` reads one hook event from Claude Code on stdin and writes one file per session, through a temporary file
and a rename. It always exits 0 and prints nothing, because the output of some hook events goes back into the session. It
makes no network call. A run takes about 10 ms (`tests/bench_hook.sh` prints the median; the limit is 20 ms). Events of one
session are serialised with a lock, so two hooks that overlap do not undo each other. `SessionEnd` deletes the file.

The hook is registered for these 13 events: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure,
PermissionRequest, PermissionDenied, Notification, SubagentStart, SubagentStop, Stop, StopFailure and SessionEnd.

The tool commands in `detail` are untrusted text. The hook folds control characters out of them, cuts them to 80 characters
and escapes them for notifications. They are still your commands in a file: the state folder is owner-only.

## The session file

`~/.local/state/clawd-panel/sessions/<session_id>.json`, one line of JSON, mode 0600. For example:

```json
{"session_id":"0d2f…","cwd":"/home/user/projects/demo","project":"demo","state":"working","activity":"write",
 "detail":"Edit · sampler.py","since":1797700000,"turn_started":1797699950,"subagents":0,
 "subagent_ids":[],"subagent_started":[],"stop_pending":false,"waiting_agent":null,"pid":12345,"pid_start":"75653800","host":"konsole",
 "konsole":{"service":"org.kde.konsole-4242","window":"/Windows/1","session":"/Sessions/3"},
 "account":{"label":"Personal","color":"#ffe08a"}}
```

| Field | Meaning |
|---|---|
| `session_id` | Claude Code's id. It is also the file name, and it is limited to `A-Z a-z 0-9 _ -` |
| `cwd`, `project` | The working folder, and its last part (`Home` for your home folder) |
| `state` | `ready`, `working`, `waiting`, `done` or `error` (see below) |
| `activity` | `think`, `read`, `write`, `bash` or `web` while working; `none` otherwise |
| `detail` | One line, at most 80 characters: `Edit · sampler.py`, `Wants to run Bash: git push`, `Finished · 4 m 12 s` |
| `since` | Epoch seconds when `state` last changed |
| `turn_started` | Epoch seconds of the last prompt, or `null` |
| `subagents` | Subagents running now: the size of `subagent_ids` |
| `subagent_ids` | The `agent_id`s of the running subagents, oldest first, at most 64 (the newest are kept). SubagentStart adds its id, SubagentStop removes it, and a stop for an id that is not in the list changes nothing. An id whose time is more than two hours old is dropped by the session's next event (see below). A payload without an `agent_id` is counted instead: `subagents` goes up or down by one, never below 0, and this list is left as it is |
| `subagent_started` | Epoch seconds of each of those subagents' start or last event, in the same order: a subagent's own tool events and permission requests (they carry its `agent_id`) renew it |
| `stop_pending` | `true` after a Stop that fired while subagents were running: the turn is not over yet (see below) |
| `waiting_agent` | While `state` is `waiting`: the `agent_id` of the subagent whose prompt is open, or `""` when the lead asked. `null` in every other state, and in files that have no such field (see below) |
| `pid`, `pid_start` | The Claude Code process, and field 22 of its `/proc/<pid>/stat`. Together they tell a live session from a recycled pid |
| `host` | `konsole`, `code` (VS Code), `desktop` (the Claude app) or `other` |
| `konsole` | `service`, `window` and `session` from Konsole's `KONSOLE_DBUS_*` variables, for `host` `konsole`; otherwise `null` |
| `account` | `label` and `color` from `accounts.json` |

## Events and states

| Event | State | Detail |
|---|---|---|
| SessionStart | `ready` | New session (a compaction in the middle of a turn keeps everything) |
| UserPromptSubmit | `working` | Thinking |
| PreToolUse | `working` | the tool and its main argument; `activity` is `read`, `write`, `web`, or `bash` for any other tool. While a prompt of another agent is open (below) it changes nothing |
| PostToolUse, PostToolUseFailure, PermissionDenied | `working` | Thinking. Same exception |
| PermissionRequest, Notification `permission_prompt` | `waiting` | Wants to run Bash: … (`waiting_agent` says who asked) |
| Notification `elicitation_dialog` | `waiting` | Has a question for you |
| Notification `idle_prompt` | `done` | Waiting for your reply. It never changes a session that is `waiting`, and never ends a Stop that is waiting for subagents that still run (`stop_pending`, with subagents still listed): in both cases it changes nothing |
| Stop | `done` | Finished · and the turn's length. With subagents still running it stays `working` with the detail `waiting on 2 subagents` (the number follows the live count) and sets `stop_pending`. A Stop on a session that is already `done` changes nothing, and sends no second notification |
| StopFailure | `error` | the error, short |
| SubagentStart, SubagentStop | unchanged | only `subagents` and `subagent_ids` change. The SubagentStop that empties the list while `stop_pending` is set makes the session `done`, as the Stop would have (and sends the notification then). The SubagentStop of the subagent whose prompt is open ends that prompt: `working`, or `done` when it was the last one a Stop waited for |
| SessionEnd | | the file is deleted |

Which tool gives which `activity`: Read, Grep, Glob and NotebookRead give `read`; Write, Edit, MultiEdit and NotebookEdit
give `write`; WebSearch and WebFetch give `web`; every other tool (Bash, the agent tools, MCP tools) gives `bash`. The
main argument in the detail is the command, else the file name (last part of the path), else the pattern, query, URL or
description.

## Subagents and open prompts

Claude Code can end the lead's turn (Stop) while its subagents still run, and can fire SubagentStop twice for one subagent
(in a test run the second time with `stop_hook_active` true). So the hook keeps the ids of the running subagents and does
not let a Stop end the turn while there are any. A new prompt, a StopFailure or a new session clears `stop_pending`. A
session that is `waiting` for you (the lead's own question) or in `error` when the last subagent stops stays that way.
While the wait lasts, the detail `waiting on N subagents` follows the count as subagents start and stop; the detail of any
other event (a tool, a prompt) replaces it, and if the wait ends without a SubagentStop finishing it, the detail reads
`Thinking`.

**Whose prompt it is.** Subagents run in the lead's session: their tool events carry the lead's `session_id`, and also
their own `agent_id` (the lead's events have none; in captured runs a subagent's PreToolUse, PostToolUse and
PermissionRequest all carry it). So while a prompt is open (`waiting`), a tool event from any other agent than the one that
asked leaves it as it is, and a busy sibling cannot hide the question. The asker's own next event clears it (a tool event
or its SubagentStop), and so do a new prompt, a StopFailure, a new session, and the lead's Stop when the lead asked (or the
asker is no longer in `subagent_ids`). A lead's Stop while a listed subagent's prompt is open only sets `stop_pending`. A
file with no `waiting_agent`, or whose asker is not listed, is cleared by any event.

What this cannot tell apart: a PermissionRequest names no `tool_use_id`, so if one agent runs two tool calls at once and
one of them asks, the other's PostToolUse clears the prompt although it is still open. Only events of *other* agents are
told apart from the asker's. Two prompts open at once are tracked as one, the latest. A prompt you dismiss with Esc fires no
event, so it stays shown until the next one; an `idle_prompt` does not end a `waiting` state. (A prompt you *approve* fires
none either; for a Bash command `clawd-status` notices, see [what the process tree adds](#what-the-process-tree-adds).) Whether Claude Code fires
`idle_prompt` while a prompt is open was not captured, and the hook is built to be right either way.

**Subagents that never stop.** A subagent that ends without a SubagentStop (an interrupted one) would hold the session in
`working` for good, so every event drops the subagents whose time is more than two hours old; a subagent that keeps working
renews its time with every tool event. If that empties the list, a pending Stop is over: a SubagentStop makes the session
`done` as above, and any other event (a tool, a prompt) simply ends the wait, because the session is evidently working.

The two hours are only checked when the session sends an event. A session that goes quiet right after such a Stop keeps
showing `working` until its next event (after 10 minutes of silence `clawd-status` marks it `stale`, see below); a new
prompt clears the wait, but the id stays listed until the two hours are up.
Subagents counted without an `agent_id` have no start time and never expire; a SessionStart (`/clear`, resume) clears them.

## What clawd-status sessions adds

`bin/clawd-status sessions` is what the widget polls. It prints one line:

```json
{"sessions":[…],"quiet":false,"most_urgent":"waiting","waiting":1}
```

Each session is its file plus the keys below; the sort order, `most_urgent` and `waiting` are worked out after the process
tree's corrections (next section).

- `station`: where the office puts it. A working session's `activity`, or `meeting` while `subagents` is above 0;
  otherwise the state (`waiting`, `done`, `error`, `ready`, `idle`).
- `rank` and the order: `waiting` 5, `error` 4, `working` 3, `done` 2, `ready` 1, `idle` 0; within a rank the session that
  has been in its state longest comes first.
- `state` becomes `idle` when a session has been `done` for 10 minutes, counted from `since`, the last change of state.
  The hook does not know this; only `clawd-status` does. (This one is not marked: it is a rule about time, not a guess.)
- `age_s`: seconds since `since`.
- When the process tree shows that the hook's picture is wrong, `state` (and with it `activity`, `detail`, `station` and
  `rank`) is the corrected one and `state_source`, `hook_state` and `inferred` say so; a session that has gone quiet gets
  `stale` and `stale_s`. See [what the process tree adds](#what-the-process-tree-adds).

Sessions whose process is gone are dropped, and their files are deleted. A file that is not a session (half written, wrong
shape) is skipped and left alone. `quiet` says whether the quiet file exists.

`bin/clawd-status services [--gpu]` prints one line with the keys `services` (a list, one entry per service of
`services.json`) and `gpu` (see [Services](#services)). Every probe has a time limit and gives empty values when it fails,
so the command still exits 0.

## What the process tree adds

The hook knows only what Claude Code tells it, and two things tell it nothing: approving a permission prompt and pressing
Esc. After an approval the session stays `waiting` through the whole approved command; after an Esc it stays `working` (and
a subagent stays listed) although nothing runs. So `clawd-status sessions` also looks at the session's Claude Code process
(the `pid` and `pid_start` the hook recorded, which it already uses to drop dead sessions) and at when the hook last wrote
the file, and corrects what it **reports**. It never writes the session file: the hook stays its only writer, and a
corrected session is marked as corrected. (The one file it does write is a short memory that keeps an approval from
flickering, see "The hold".)

### What a Bash tool looks like from outside

Seen with Claude Code 2.1.353 in headless runs (`claude -p` with a logging hook, and a watcher sampling the process
tree every 40 ms). A permission prompt was stood in for by a permission-prompt MCP tool that answers after a few seconds:
Claude Code fires PermissionRequest for it as for a dialog, then runs the approved tool the same way. The shell was zsh in
most runs and bash in one.

- A Bash tool call starts one shell as a **direct child of the Claude Code process** (30 to 300 ms after the PreToolUse
  event, or after the approval when there was a prompt): `<shell> -c "source <snapshot file> ... && eval '<the command>' <
  /dev/null && pwd -P >| <file>"`. The command is in single quotes (a `'` inside it is written `'"'"'`), and the command
  itself is a child of that shell. The shell lives exactly as long as the command. The first Bash call of a session first
  starts a short shell (`<shell> -c -l ...`, about 0.2 s) that writes the snapshot file.
- A tool that runs inside the process (Read, Write, Edit, WebFetch, MCP calls, the agent tools) starts nothing. After an
  approved Write the PostToolUse event came 10 ms later.
- Hooks are children too, for as long as they run (tens of milliseconds here), and MCP servers are children from the start
  of the session. A subagent's Bash is a child of the same process.
- An interrupt (the SDK's `interrupt` request) while a Bash tool ran killed the shell and its command within 40 ms and fired
  **no event**: not Stop, PostToolUse or PostToolUseFailure. An interrupt while the model was writing fired none either,
  and left no child. With a subagent running, no SubagentStop followed. Esc in the terminal itself was not driven (it
  needs a terminal), so it is assumed to abort the same way.

### The rules

Times are the hook's: `since`, `turn_started` and the file's modification time are whole seconds, so a moment is up to a
second later than it says, and every comparison below keeps 2 s of room in the direction that leaves the session as the hook
wrote it. A start time is field 22 of `/proc/<pid>/stat`, in ticks since boot (100 a second); `/proc/uptime` turns the
hook's epoch seconds into ticks. Every number that goes into the shell's arithmetic (a `since`, a `turn_started`, a file time,
an uptime, a start time, the memory file's seconds) is first checked to be a plain integer of at most 12 digits (15 for a start
time); anything else, such as the `1e+30` jq prints for a hand-damaged `since`, means the session is reported as the hook wrote
it, and never stops the script or the other sessions.

| Rule | Looks at | Needs all of | Reports |
|---|---|---|---|
| **approved** | state `waiting`, detail `Wants to run Bash: <command>` with a command of 1 to 400 characters and no control character | a direct child of the process that is a shell, running, started at least 2 s after `since`, whose command is the prompt's command (below); and the process is still the one in the file | `working`, activity `bash`, detail `Running Bash: <command>`, station by the usual rule (`bash`, or `meeting` with subagents); `since` is when the shell was first seen |
| **interrupted** | state `working`, activity `bash`, detail `Bash` or `Bash · ...`, no subagents, no pending Stop | the hook last wrote the file 60 s ago or more; a valid `turn_started`; **no** running child of this turn (one that started no earlier than 2 s before `turn_started`); and no older child that is a shell | `idle`, activity `none`, detail as the hook wrote it; `since` is that last write |
| **stale** | state `working` otherwise | the hook last wrote the file 600 s ago or more (3600 s when the tool in flight is neither Bash nor a quick one such as Read or Edit: an MCP call, an agent); the same test of children | the state as the hook wrote it, plus `stale` |

**How the approved rule compares the command.** The prompt's detail holds the command as the hook wrote it: line breaks and
blanks folded into single spaces, the whole detail cut to 80 characters (79 and an `…`) when it was longer. From a child's
command line (`<shell> -c "<setup> && eval '<command>' < /dev/null && pwd -P >| <file>"`: exactly three arguments, the second
`-c`, as captured; the tests carry the real setup text of both shells) the script takes the third argument and reads the
command out of it: what follows the first `&& eval '` (looked for in its first 4 KB) up to the **last** `' < /dev/null`
(looked for in its last 300 characters), which must be followed by ` && pwd -P >| ` and a file name with no blank or quote in it,
to the end. It is the last because the command may hold a ` < /dev/null` of its own: written with each `'` as `'"'"'`, a command
that holds `' < /dev/null` has one inside it, and cutting at the first would stop in the middle of the command and let a
sibling command that begins like the prompt pass for it. Then the script turns each `'"'"'` back into `'` and folds blanks and
control characters into single spaces. If the prompt was not cut, the two must be equal (and the command no longer than 8 KB).
The prompt counts as cut only when its detail is exactly 80 characters long and ends in `…`, which is how the hook cuts one; the
child's command must then begin with the 60 characters shown. A shorter detail that ends in `…` is a command that ends in
`…`, compared whole. A command line of any other shape (no `&& eval '`, another tail, another number of arguments, a name that
is not a shell's, bytes that make it another text) gives no match. The only sibling this lets through is one running *the same
text after blanks are folded*, or, for a long command, the same first 60 characters, which the prompt cannot tell apart from the
real one. A command that holds a blank the hook folds but this script does not (a no-break space, U+00A0, or an ideographic
space, U+3000: the hook folds every Unicode separator, the script ASCII blanks and control characters) is never matched: its
prompt just stays `waiting`.

Why each is safe:

- **approved** needs positive evidence that the thing asked for is running: a process the Claude Code process started *after*
  the prompt, that is a Bash tool's shell, and whose command is the one in the prompt, all of it (or all that is shown). A
  hook, an MCP server, the shell that builds the snapshot, an earlier command still running and, above all, a *different*
  command that a parallel subagent or a sibling tool call runs with the same first word (`cd /repo && pytest` beside a prompt for
  `cd /repo && rm -rf build`) all fail one of those. With no evidence, or any doubt (a child that vanished while being read, a
  list that cannot be read or has more than 64 entries, no `/proc/uptime`, a command line of another shape), the session stays
  `waiting`. If a future Claude Code words its shell differently, the rule finds nothing and the prompt stays shown: it fails in
  the safe direction.
- **interrupted** relies on the fact that a Bash tool in flight always has its shell as a child of the process. It does not
  look for that shell by name: *any* running child of this turn (a hook, a background command, anything) counts as a sign of
  life, so a Claude Code that words its shell differently makes the rule stay quiet, not wrong. A child that is a shell and
  older than the turn could be a command in the background or a shell Claude Code keeps for its commands (then a command
  running in it would leave no child), so it also keeps the rule quiet. The 60 s are for the time the tool needs to show up: 30 to 300 ms normally, longer while a
  classifier or a slow PreToolUse hook decides (a hook's own process is a child, and counts). With subagents, a pending
  Stop or any other tool in flight the rule does not apply: a subagent can be writing for a long time, and a tool that
  runs inside the process leaves nothing to look for.
- **stale** changes no state, because there is no safe rule: a model can write silently for minutes (a long file in one
  tool call produces no event until it is complete), and an MCP call can take an hour. It only says that the hook
  has been silent that long and nothing of this turn runs, which is true whatever the cause. The widget dims the row.

**The hold.** The shell of an approved command is gone the moment the command ends, but the hook needs a few tens of
milliseconds to write what the end fires (PostToolUse). A poll in that gap would show the prompt again for a second or two (this
was seen once in a real run, polled every 0.25 s). So each time the rule sees the shell, `clawd-status` writes
`$CLAWD_STATE_DIR/approved/<session id>` (`<since of the prompt> <first seen> <last seen> <the prompt's command>`, epoch seconds,
mode 0600), and the verdict holds for 5 s from the last sight, for that prompt only: the same `since` **and** the same command,
because a subagent can ask while the state is still `waiting`, and its prompt then has the lead's `since`. Holding does
not renew itself, so an approved command that you interrupt shows `working` for at most 5 s more, then `waiting`. The files go
when their session's file is gone. This is the one thing the overlay writes; it never writes a session file. (It holds the
command text the session file already holds, in a file with the same mode, in the same folder. A link, a pipe or a folder in
the place of a memory file is neither read, written nor followed.)

Only the file's modification time says when the hook last wrote (every event rewrites the file, including the ones that
change nothing in it), so it costs one `stat` call for all the sessions, and only when a working session has been in its
state for longer than its limit (60 s for a Bash tool, 600 s for most of the rest, 3600 s for an MCP call or an agent).

What is looked at is the process's children as all its threads list them (`/proc/<pid>/task/*/children`: Claude Code starts
its commands from the main thread, and reading the others too costs about 0.2 ms), and each child's `stat`, and `cmdline` for a
shell that started late enough. All of it is read with shell builtins. A process with more than 64 children is not looked into at
all (nothing is said about it; a list of 716 characters or more is taken for more than 64 without being read on): the most that can be read costs about 22 ms, and a Claude Code process has some ten. Whatever
cannot be read, because a process exited between two reads or the file is not there, is no evidence: nothing is corrected.
After looking, the pid is checked once more against `pid_start`, so a pid that was reused meanwhile corrects nothing.

### The output

A corrected or marked session has these fields in addition to the usual ones; every other session has none of them.

| Field | Meaning |
|---|---|
| `state_source` | `"inferred"` when `state` is not what the hook wrote (approved or interrupted) |
| `hook_state` | what the hook wrote, with `state_source` |
| `inferred` | `"approved"` or `"interrupted"`, with `state_source` |
| `hook_since` | the hook's `since`, with `state_source` |
| `stale` | `true` when the hook has been silent for the time above and nothing of this turn runs |
| `stale_s` | seconds since the hook last wrote, with `stale` |

`state`, `activity`, `detail`, `rank` and `station` are the corrected ones, and the order, `most_urgent` and `waiting` follow
them: an approved prompt no longer counts as waiting and does not hold the panel icon at "needs you". For a corrected session
`since` and `age_s` count from when the evidence began, since the hook's `since` would put a minute of reading the prompt, or an
hour of work, into the new state: from the first sight of the approved command's shell, or from the hook's last write for an
interrupted tool (kept as `hook_since`). A `stale` session keeps the hook's. The widget puts a note in front of the detail line of a
corrected or stale session (`inferred: approved`, `inferred: interrupted`, `no activity for 12 m`) and dims it.

### What it still cannot see

- **An approval within about two seconds of the prompt.** A command whose shell starts less than 2 s after `since` is never
  taken for the approved one (the margin that keeps hooks that fire with the prompt out of it), and a prompt that something
  else approves at once, such as a `PermissionRequest` hook of another tool, starts its command within a fraction of a second.
  Such a prompt stays `waiting` for as long as its command runs, as it did before.
- **A prompt for any other tool.** Edit and Write end within milliseconds of the approval, so nothing is lost, but a
  WebFetch, an MCP call or an agent start that you approved leaves the session `waiting` until the tool ends; there is no
  child to look for. For an agent, the subagent's own events (which carry its `agent_id`) do not end the lead's prompt
  either, by the hook's rule above.
- **The same command in a sibling.** A prompt for `git status` is shown as approved while another agent's `git status` (the
  same text after blanks are folded), started at least 2 s after the prompt, runs; and for a command of more than 60 characters,
  while any command with the same first 60 characters runs, because that is all the prompt shows. Different commands, even
  with the same first word or the same beginning, are told apart.
- **A prompt you approve and then interrupt.** The command ends and nothing marks the approval, so the session is shown
  `waiting` again (the hook's word) until its next event. A prompt you dismiss with Esc looks the same as one still open.
- **An interrupt while Claude is writing, or while a tool that runs inside the process (an MCP call, an agent) is in
  flight.** There is nothing to look for; the session is only marked `stale` after 10 minutes (an hour for those tools).
- **Subagents.** One that ends without a SubagentStop stays listed up to two hours, and a Stop that waited for it keeps the
  session `working` ("waiting on 1 subagent") for as long: `stale` marks that after 10 minutes of silence, but the count and
  the meeting room stay.
- **A wall-clock step.** `since`, `turn_started` and the file times are wall-clock seconds, and start times are ticks since
  boot, so the two are lined up through the clock as it is now. If the clock was set forward after `since`, a command that
  began up to that many seconds *before* the prompt can pass for later than it (it still has to be the same command text),
  and a working session can look quiet for longer than it was, which can add a `stale` marker (no state is changed by that
  one). If it was set back, the evidence of an approved command is late, or never seen. No rule decides on one such reading
  alone: the `interrupted` rule still needs a minute of silence and no running child, and a running command's shell is one.
- **Claude Code versions that run commands another way.** What is above was seen with 2.1.353, zsh and bash, on Linux. A
  version that starts commands from a long-lived shell, or through another process, makes the approved rule find nothing
  (the prompt stays shown), and the interrupted rule is held back by its shell test; a wrapper that is not a shell and
  not a direct child could still make it report an interrupt for a command that runs. [VERIFY.md](VERIFY.md) says how to
  look at it again.

## Go to session

Clicking a Clawd, pressing Go to session in an opened row, or choosing a notification's "Go to session" action runs
`bin/clawd-go <session_id>`. (A click on the row itself only opens it.)

1. It asks the session's Konsole, over D-Bus, for the window's session list, and selects the tab with
   `setCurrentSession`. If the tab is in another window of the same Konsole, it finds that one.
2. A Wayland client cannot raise its own window, so it loads a short KWin script over D-Bus, runs it to raise the
   Konsole window with that process id, and unloads it again.

With several Konsole windows it may raise the wrong one. For sessions in VS Code or the Claude app it raises the window
with that class. For `other` there is nowhere to go. The error lines the widget shows are `unknown session`, `tab closed`,
`Konsole not running` and the like. Nothing is raised unless the tab is found, so a closed tab never focuses another
window.

## Services

The services are whatever `services.json` lists; no script and no QML file knows one by name. The data is
`bin/clawd-status services [--gpu]`; the buttons run `bin/clawd-service open|start|stop <id>`.

### services.json

`${CLAWD_CONFIG_DIR:-~/.config/clawd-panel}/services.json`: an object with a `services` list, read by `clawd-status` and
`clawd-service` with `jq`, on every call (an edit takes effect at the next poll or click). `install.sh` copies
`config/services.example.json` there when there is none and never overwrites a file.

| Key | Type | Read by | Meaning |
|---|---|---|---|
| `id` | string, `[a-z0-9][a-z0-9-]*`, at most 32 | both | What the scripts take as the target; unique |
| `name` | string, at most 60 | `clawd-status` | The row's title (the id when missing) |
| `unit` | string | both | Glob for the systemd user unit name: running, and what Stop stops |
| `start` | list of strings | `clawd-service start` | The program and its arguments, run in a new Konsole tab: `konsole --new-tab -e <start...>` |
| `konsole_profile` | string | `clawd-service start` | A Konsole profile name; when `$CLAWD_KONSOLE_DIR/<name>.profile` exists (default folder `~/.local/share/konsole`), the tab is `konsole --new-tab --profile <name>` instead of `start`. A name with a `/` or a leading `-` is ignored |
| `url` | string | `clawd-service open`, `clawd-status` | `http://` or `https://` address; Open goes to it (the fallback when `url_command` gives none) |
| `url_command` | list of strings | `clawd-service open` | Prints the address to open; run by `open` only, never while polling |
| `busy_command` | list of strings | `clawd-status` | Prints one non-negative integer: the jobs running or queued; run while the service runs |
| `status_command` | list of strings | `clawd-status` | Prints one line of status text; run while the service runs, or, with no `unit`, to tell whether it runs at all |
| `status_cache_seconds` | integer 0 to 3600 | `clawd-status` | Reuse the last good status line for that long (see below); anything else is 0 |
| `labels` | object `{running, stopped}` | `clawd-status` | One plain line (at most 40 characters) replacing the words Running and Stopped in the row text |
| `status_replaces_busy_text` | `true` | `clawd-status` | The status line takes the busy count's place in the row text |
| `ask_before_start_if_running` | list of ids | `clawd-service start` | Starting this service while one of those runs asks first (at most 8 ids) |
| `ask_before_start_reason` | string | `clawd-status` | One plain line (at most 80 characters) the widget adds to the start question; `clawd-service` still prints only `running <id>` |

The values are data. Both scripts read the file with one `jq` run that checks every value and prints one per line, and
nothing is ever `eval`ed or put through a shell: a `start` item reaches Konsole as one argument, whatever characters it
holds. Only a leading `~/` (or a lone `~`) in the lists of words is expanded, to `$HOME`. A value counts as not set when it
has the wrong type, is longer than 4096 characters or holds a control character (so no item can hold a line break), when a
list is empty, longer than 64 items or begins with an item that starts with `-`, and when a `unit` pattern contains anything
but letters, digits and the characters `- : _ . @ \ * ? [ ]` (or starts with `-`). An entry whose `id` is not valid, or is the
id of an earlier entry, is ignored, and so is every entry after the eighth valid one. A file that is missing, unreadable, not
JSON, or not a single JSON object counts as an empty one: no services.

### clawd-status services

```json
{"services": [{"id": "render", "name": "Render server", "running": true, "unit": "render-server-1.service", "busy": 3,
               "busy_known": true, "has_busy": true, "status": "", "can_start": true, "can_stop": true, "can_open": true,
               "url": "http://127.0.0.1:8000", "label_running": "", "label_stopped": "", "start_reason": "",
               "status_replaces_busy": false}], "gpu": null}
```

- **running:** a unit matching the entry's `unit` is active (one `systemctl --user list-units` call for all the patterns; a
  unit goes to the first entry whose pattern it fits). Without a `unit`, the entry runs while its `status_command` exits 0.
  `unit` is the active unit's name (what `clawd-service stop` stops), else `null`.
- **busy:** the count from the `busy_command` while the service runs, else `null`. `busy_known` is true exactly when there is
  a count; `has_busy` says whether there is a command at all, so "no command" (Stop never asks) differs from "the command
  gave no answer" (Stop asks `busy unknown`). Anything but the first line being an integer of at most 9 digits, with exit 0, is
  no answer.
- **status:** the first line of the `status_command` while the service runs, control characters removed, at most 120
  characters, `""` when there is none. It is untrusted text; the widget shows it as plain text.
- **can_start / can_stop / can_open / url:** there is a `start` or a profile / a `unit` / a valid `url` or a `url_command` (`can_open`) /
  the entry's own `url` (null when it has none; the address command is run by `clawd-service open`, not here).
- **label_running / label_stopped / start_reason:** the entry's `labels` and `ask_before_start_reason`, each one line, control
  characters removed, cut to 40 / 40 / 80 characters, `""` when missing or blank. **status_replaces_busy** is true only for `true`.
- **status cache:** with `status_cache_seconds` above 0, the first successful run of the `status_command` is written to
  `$CLAWD_STATE_DIR/cache/<id>.status` (a temp file and `mv`, so mode 600 in a folder of mode 700) as three lines: the epoch
  seconds, the command (its words joined by byte 0x1f) and the line. Later polls use the line while the file parses, holds
  this very command, is not from the future and is younger than the seconds (at most 3600); then the command is not run.
  A failed run is never written, so the kept line is not replaced by a failure, and when it has expired the failure shows as
  no status (and, for a service with no `unit`, as not running). A damaged file or a directory in its place is ignored. The
  busy count is never cached: a stale count would weaken the question that guards Stop.
- Every command of every service is started at once and cut off by `timeout` after `$CLAWD_COMMAND_TIMEOUT` seconds (default
  3; tests lower it) plus a 1 s grace, so a hung command costs one timeout, not one per service, and the whole run stays
  well under the 20 s `clawd-service` gives it (a test reads both scripts and checks the sum).
- The script makes no network call. A busy or status command might.

### clawd-service

| Action | What it does | Not possible |
|---|---|---|
| `open <id>` | `xdg-open <address>`: what the `url_command` prints (first line, run with a time limit of `$CLAWD_COMMAND_TIMEOUT`, default 3 s), else the `url` | no address: exit 3, `no address configured, edit <the file>` (or `the address command gave no address` when there is a command and no `url`); a first line that is not an `http(s)://` address of at most 2048 characters without blanks or control characters (blanks around it are ignored): exit 3, `the address command printed no web address`, and nothing is opened, even when there is a `url` (it is the fallback for a command that fails, hangs or prints nothing, not for a wrong answer) |
| `start <id>` | `konsole --new-tab -e <start...>` (or the profile), through `bin/clawd-launch` | no `start` and no installed profile: exit 3, `no start command configured, edit <the file>`; the program is missing: `start command not found: <program>`; the service runs: `already running` |
| `stop <id>` | `systemctl --user stop <the unit clawd-status reports>`, only when it matches the entry's own `unit` | not running: `not running`; no `unit`: `no unit pattern configured, edit <the file>`; the unit does not match: `not stopping a unit that is not one of the service's own` |

An id that is not `[a-z0-9][a-z0-9-]*` (at most 32) is a usage error (exit 2); a valid id that is not in the file is exit 3,
`unknown service`. The script re-reads the state itself (it asks the `clawd-status` beside it) and re-reads the file, so what
the widget showed a moment ago does not decide anything.

| Exit | Stdout | When |
|---|---|---|
| 0 | | done |
| 2 | | usage: one `usage:` line on stderr |
| 3 | | cannot: one line on stderr says why |
| 4 | `busy <n>` | `stop` without `--force` while the entry has a `busy_command` and it says `<n>` > 0 |
| 4 | `busy unknown` | `stop` without `--force` while the entry has a `busy_command` that fails, times out or prints anything but an integer |
| 4 | `running <id>` | `start` without `--force` while a service listed in `ask_before_start_if_running` runs (the first listed one that runs) |

`--force` passes the exit-4 checks; it does not start something that is already running. A service with no `busy_command`
is stopped without asking. A unit pattern that matches unrelated units is the user's to answer for: the scripts only
refuse to stop a unit that does not match the entry's own pattern.

| Not set | `clawd-service` | `clawd-status services` |
|---|---|---|
| `start` and no installed `konsole_profile` | `start` exits 3 | `can_start` false |
| `unit` | `stop` exits 3 | `running` from the status command, or false; `can_stop` false |
| `url` (and no `url_command`) | `open` exits 3 | `url` null, `can_open` false |
| `url_command` | | `can_open` false unless there is a `url` |
| `busy_command` | `stop` never asks | `has_busy` false |
| `status_command` | | `status` empty |
| `labels`, `ask_before_start_reason` | | the label and reason fields are `""`: the widget uses Running, Stopped and the plain question |
| no valid services at all | every id is `unknown service` | `{"services": [], ...}`; the widget shows no Services section |

The file name in those messages is shown with `~` for the home folder when it is under it. The widget shows the first line
of stderr in its error strip, so what is not configured is visible there.

### What the rows say and do

| Status text | When |
|---|---|
| `Stopped` | not running |
| `Running` | running, no busy command, no status text |
| `Running · 3 jobs`, `Running · 1 job`, `Running · idle` | running with a busy command that printed 3, 1, 0 |
| `Running · queue unknown` | running with a busy command that gave no count (never `idle`) |
| `Running · <status line>`, `Running · 3 jobs · <status line>` | running with a status command (after the count, when there is both; with `status_replaces_busy_text` the line alone, and the count again when there is no line) |
| the same with other first words | an entry's `labels` replace `Running` and `Stopped` |

Open shows while the service runs and has an address (`can_open`); Stop while it runs and has a `unit` (`can_stop`); Start while it is
stopped and `can_start`. If a poll fails, the services seen before show `Can't read the service state` and have no buttons,
so a button never acts on a guess. Before the first answer, and when there are no services, there is no Services section.

The rows are a `ListModel` in `Backend.qml` that is updated in place by id (insert, move, set what changed, remove), so a poll
that changes a text never rebuilds a row or takes the keyboard focus from a button. `serviceCommand` refuses an id that is
not valid or not in the last list before it runs anything.

**Confirmation bar.** When `clawd-service` exits with 4 it needs a second click: a bar under the rows asks, and the
confirm button runs the same command again with `--force`. There are three questions, with the names the rows show:
`Render server has 3 jobs queued. Stop it anyway?` (`1 job` for one), `Render server's queue can't be read. Stop it
anyway?` and `Render server is running. Start Model server anyway?` (or `Render server is running and <reason>. Start Model server
anyway?` when the service being started has an `ask_before_start_reason`; the widget builds it from its last polled list, and
`clawd-service` still prints only `running <id>`). The bar has two buttons: the confirm button, labelled
`Stop` for the first two questions and `Start` for the third, and `Cancel`. Cancel is the highlighted button and has the
keyboard focus, so a stray Enter declines; Escape declines too.

The bar goes away when the popup closes, and when a later poll shows other facts than the question states: the count
changed, became readable (or unreadable), the service stopped, or (for the third question) the other service stopped or this
one is already running. Click the button again to get the current question. A poll that began before the question was asked
cannot drop it.

The bar has a place of its own, as tall as the bar, that is empty while no question is open, so the popup does not change
height when a question appears and no row moves under the pointer (with no services there is no section and no place). A
click on a service's Open, Start or Stop within half a second of a question appearing is ignored (it was aimed before the bar
showed up: the second click of a double-click would otherwise land on another row); the bar's own buttons answer at once.

**A command that never answers.** The widget waits 150 seconds for a `clawd-service` command (its slowest path, a stop,
takes up to 126 s). After that it gives up: the buttons are enabled again and the error strip under the header says
`Render server: no answer after 150 s` (the service's name). A result that arrives later is ignored.

**How often the widget asks.** Sessions: every second while the popup is open, every 2 seconds while it is closed.
Services: every 5 seconds with the GPU while the popup is open, every 30 seconds without it while it is closed, every 60
seconds without it in quiet mode. Opening the popup polls at once. A Start or Stop is followed by another look after 3
seconds.

**GPU line.** In the popup's header, on the second line at the right (the session summary is on the left of that line, so
it has the room it needs), for example `412 W · 18.2 GB · 64 °C` (power draw, memory in use, temperature). It
is read every 5 seconds while the popup is open and not at all while it is closed or quiet mode is on. It stays empty when
`nvidia-smi` gives nothing.

## New session

The "New session ▾" button in the header lists the Konsole profiles named `Claude · …` (shown without the prefix), and
picking one opens a Konsole window with that profile (a tab of the running Konsole when Konsole's "Run all Konsole windows
in a single process" option is on; it is off by default). The work is `bin/clawd-new-session list|open <name>`. `list`
prints the profiles' names; `open` accepts only a name that `list` printed, and runs `konsole --new-tab --profile <stem>`,
where the stem is the profile file's name without `.profile`. Both the file name and the `Name=` line must start with
`Claude · `. The profile folder is `$CLAWD_KONSOLE_DIR`, by default `~/.local/share/konsole`.

It uses `konsole --profile` and not Konsole's D-Bus `newSession`, because a Konsole window that was open before a profile
was added does not know the profile over D-Bus and silently opens a plain shell instead.

## Programs the widget starts

A command the widget runs is a child of plasmashell, and a program started from it, even through `setsid`, stays in
plasmashell's cgroup (`plasma-plasmashell.service`): restarting or crashing plasmashell would kill it. So everything the
widget starts for you to keep using (the Konsole of New session and of a service's Start, and Code and
Dolphin from a row's Open in Code and Open folder) goes through one script, `bin/clawd-launch <program> [arguments...]`,
which runs

```
systemd-run --user --scope --collect --slice=app.slice --quiet -- <program> [arguments...]
```

detached (own session, no stdin or output). The program lands in a `run-….scope` under `app.slice`, like an application
started from the launcher, with the caller's environment, folder and umask. Without `systemd-run` it falls back to
`setsid -f <program>`; with it but with no user manager the program simply does not start. `xdg-open` (a service's Open) is not wrapped: on a desktop where this was read it runs `kde-open`, and the Firefox that was running sat in its
own `app-firefox@….service` unit, so a browser it starts is not in plasmashell's cgroup either (read from the script and
the cgroup; no page was opened to test it).

Programs started by a version of the widget that did not use `clawd-launch` are still in plasmashell's cgroup and close
with it.

To check where a program from the widget lives, find its pid and read `/proc/<pid>/cgroup`; it must name a `.scope` under
`app.slice`, not `plasma-plasmashell.service`. `bin/clawd-launch` was checked with a stand-in program (`sleep`); a real
Konsole, Code and Dolphin were not started for the check (see [VERIFY.md](VERIFY.md)).

## Agent teams and the meeting room

The meeting room covers **subagents only**. A session with `subagents` above 0 stands in the meeting room, with one small
Clawd per subagent (at most 3 are drawn).

Agent teams are not in it. Teams are off unless `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` is set, and the Claude Code docs
say teammates start only in an interactive session. In a test with Claude Code 2.1.353, a headless run (`claude -p`) with
the variable set started its "teammate" as an ordinary subagent, and none of `TeammateIdle`, `TaskCreated` or
`TaskCompleted` fired. So the events of a real team were never captured, and the hook does not count teammates. What the
docs say: an in-process teammate fires SubagentStart each time it handles a message, and the docs name no matching
SubagentStop (there is `TeammateIdle` instead). Counting those as subagents could leave a count that never goes down.
Split-pane teammates are separate Claude Code processes, so each would show as a session of its own.

## The office drawing

The room is one SVG on a 205 x 100 grid of 4 px cells (820 x 400 px). Its source is the `<svg>` in
`docs/reference/Office.dc.html`; `tools/extract_office_svg.py` checks it, takes the window's sky out (the widget paints
that from the time of day, see `skyparts.js`) and writes `package/contents/images/office.svg`. To change the room, edit
the reference and run the extractor (it writes the same bytes every time); do not edit `office.svg` or `skyparts.js`.

How a piece is drawn, so that new pieces agree with the old ones:

- **A front view with one vanishing point** at the middle of the room (x about 102). The floor recedes in bands that get
  lighter towards the viewer, and diagonal lines run towards the centre.
- **Light comes from the upper left.** A top face is the lightest tone, a face towards the light is a little darker than
  that, a front face is the middle tone, and a face away from the light (the right side of something left of the centre) is
  the darkest. Every surface has these tones from one family of colours: wood `#7a6552 #6b5748 #5a4a3c #4a3a2e #3b2f26`,
  purple (rug, couch) `#7a6c96 #6a5c86 #5a4d72 #4a3f5e #3b3350`, grey (metal, frames) `#c8ced4 #8a939d #6b7480 #4a5058`.
- **Top faces are trapezoids**, narrower at the back by a cell per side every two rows, with a lit front edge. Pieces left
  or right of the centre show one narrow side face, on the side that faces the centre.
- **A rug or a mat lies on the floor in perspective:** its edges follow the floor's lines, its front edge has a row of
  thickness and a fringe, and what stands on it casts a shadow on it.
- **Every piece stands on a contact shadow:** `#14171b` at 30 to 50 % opacity, one or two rows high, a little wider than the piece
  and shifted to the right, away from the light.
- **Whole cells only.** Everything is a `rect` on the grid; slanted edges are stairs of one-cell rects (the generator that
  made them was a throw-away script). The only polygons left are the room's own planes: the floor's lines, the side
  walls and the cones of the lamps. No gradients, blur or rotated shapes.
- **The Clawds' places are fixed** (`office.mjs`): a Clawd stands in front of its furniture, on the doormat at the door,
  at the head of the meeting table. Anything that moves furniture must keep those places valid, and the ceiling lamps
  where `tests/qml/tst_layout.qml` expects them (the station labels sit between them).

