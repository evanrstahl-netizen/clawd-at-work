# Internals

The reference material behind the [README](../README.md): what the hook writes, how events turn into states, how the
status script and the widget read it, and the details of the buttons that start programs. You do not need any of this to
use the widget. It is here for when something looks wrong, or when you want to change the code.

Contents: [the hook](#the-hook), [the session file](#the-session-file), [events and states](#events-and-states),
[subagents and open prompts](#subagents-and-open-prompts), [what clawd-status adds](#what-clawd-status-sessions-adds),
[what the process tree adds](#what-the-process-tree-adds), [History](#history), [Tokens and context](#tokens-and-context),
[Go to session](#go-to-session),
[Services](#services), [New session](#new-session),
[Programs the widget starts](#programs-the-widget-starts), [Agent teams](#agent-teams-and-the-meeting-room),
[The office: styles, figures and placement](#the-office-styles-figures-and-placement), [The office drawing](#the-office-drawing).

## The hook

`bin/clawd-hook` reads one hook event from Claude Code on stdin and writes one file per session, through a temporary file
and a rename. It always exits 0 and prints nothing, because the output of some hook events goes back into the session. It
makes no network call. A run takes about 12 to 15 ms, also in a session with 20 live subagents (`tests/bench_hook.sh` prints the
median for both; the limit is 20 ms). Most of it is `jq` reading its program. Events of one
session are serialised with a lock, so two hooks that overlap do not undo each other. `SessionEnd` deletes the file. On each
change of state (and at the end of a session) it also appends one line to the session's [history](#history), in the same
single `jq` call and without starting another program.

The hook is registered for these 13 events: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure,
PermissionRequest, PermissionDenied, Notification, SubagentStart, SubagentStop, Stop, StopFailure and SessionEnd.

For [Tokens and context](#tokens-and-context) it also copies three values of the payload into the session file: the
transcript's path (at most 1024 characters), the model (at most 64) and the context window's size (a number); a longer string, a value of
another kind and a previous `usage` that is not an object are not recorded and cannot slow or stop the run (a 100 KB model once made the
hook 1.7 s slow and the session file too big for `clawd-status sessions` to read). It never opens the transcript. They cost 0.4 to 0.9 ms of
the 14 (two measurements, one by the author and one by a reviewer; `jq` compiles its program on every run, so every added filter costs).
Of the payload's `context_window` only `context_window_size` is ever there (the tokens in use are not in any payload), and it
comes with `model` in the payloads of the tool events, Stop and SubagentStop.

Every string the hook copies out of a payload is cut or refused, so that no value can slow it or make the session file too big for `clawd-status
sessions` to read (a 100 KB `cwd` once took 6.9 s and wrote 200 KB): the tool name, the arguments, messages and details are cut to 400 characters before
they are cut to 80, agent ids and types to 64, the `cwd` over 4096 characters counts as absent (the previous one is kept; `project` is a part of it) and the
transcript path and model are bounded as below. The tests put 100 KB into each of them.

The tool commands in `detail` are untrusted text. The hook folds control characters out of them, cuts them to 80 characters
and escapes them for notifications. They are still your commands in a file: the state folder is owner-only.

## The session file

`~/.local/state/clawd-panel/sessions/<session_id>.json`, one line of JSON, mode 0600. For example:

```json
{"session_id":"0d2f…","cwd":"/home/user/projects/demo","project":"demo","state":"working","activity":"write",
 "detail":"Edit · sampler.py","since":1797700000,"turn_started":1797699950,"subagents":0,
 "subagent_ids":[],"subagent_started":[],"agents":[],"stop_pending":false,"waiting_agent":null,"pid":12345,"pid_start":"75653800",
 "host":"konsole",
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
| `subagents` | Subagents running now: the size of `agents`, plus the ones that were counted without an id (below) |
| `agents` | One record for each running subagent, oldest start first, at most 64 (the newest are kept): `{id, type, activity, detail, since, started}`. `id` is its `agent_id` (cut to 64 characters), `type` its `agent_type` (`general-purpose`, `Explore`, ...; `""` when no payload said), `activity` is `brief` from its start until its first tool and then the activity of its last tool event as for the lead (`think`, `read`, `write`, `bash`, `web`), `detail` the same one line the lead's detail would be (`Read · note1.txt`, `Briefing`, `Thinking`, the question of a permission request), `since` when `activity` last changed, `started` the time of its start or of its last event of its own, which the two-hour expiry counts from. See "What each subagent is doing" below |
| `subagent_ids`, `subagent_started` | The `id`s and the `started` times of `agents`, in the same order. They are written from the records, for the previous version of the hook, which read them (a hook that is put back finds its subagents), and are not read while there are records. A file without `agents` (that hook's) is read from them: each id becomes a record that is thinking since its time, and the next event writes the records |
| `stop_pending` | `true` after a Stop that fired while subagents were running: the turn is not over yet (see below) |
| `waiting_agent` | While `state` is `waiting`: the `agent_id` of the subagent whose prompt is open, or `""` when the lead asked. `null` in every other state, and in files that have no such field (see below) |
| `pid`, `pid_start` | The Claude Code process, and field 22 of its `/proc/<pid>/stat`. Together they tell a live session from a recycled pid |
| `host` | `konsole`, `code` (VS Code), `desktop` (the Claude app) or `other` |
| `konsole` | `service`, `window` and `session` from Konsole's `KONSOLE_DBUS_*` variables, for `host` `konsole`; otherwise `null` |
| `account` | `label` and `color` from `accounts.json` |
| `usage` | `{transcript, model, context_limit}`: the payload's `transcript_path` (a string of 1 to 1024 characters), `model` (1 to 64) and `context_window.context_window_size` (a number), `null` for what the payload had not or had in another form (the reader checks the ranges). The lead's events set `model` and `context_limit` together, a subagent's event (it has an `agent_id`) changes neither, and an event without a model (a prompt, a start) keeps them. The key is missing while the file `no-usage` exists. `clawd-status sessions` does not pass it on, but says `"usage": false` while `no-usage` exists (see below). See [Tokens and context](#tokens-and-context) |

## Events and states

| Event | State | Detail |
|---|---|---|
| SessionStart | `ready` | New session (a compaction in the middle of a turn keeps everything) |
| UserPromptSubmit | `working` | Thinking |
| PreToolUse | `working` | the tool and its main argument; `activity` is `read`, `write`, `web`, or `bash` for any other tool. While a prompt of another agent is open (below) it changes nothing. **From a subagent** (the event carries its `agent_id`) it is that agent's record that gets the tool and the activity, and the session keeps the lead's own activity and detail (see "What each subagent is doing") |
| PostToolUse, PostToolUseFailure, PermissionDenied | `working` | Thinking. Same exception; from a subagent: its record says `think`, `Thinking` |
| PermissionRequest, Notification `permission_prompt` | `waiting` | Wants to run Bash: … (`waiting_agent` says who asked). The question is also in the asking agent's record |
| Notification `elicitation_dialog` | `waiting` | Has a question for you |
| Notification `idle_prompt` | `done` | Waiting for your reply. It never changes a session that is `waiting`, and never ends a Stop that is waiting for subagents that still run (`stop_pending`, with subagents still listed): in both cases it changes nothing |
| Stop | `done` | Finished · and the turn's length. With subagents still running it stays `working` with the detail `waiting on 2 subagents` (the number follows the live count) and sets `stop_pending`. A Stop on a session that is already `done` changes nothing, and sends no second notification |
| StopFailure | `error` | the error, short |
| SubagentStart, SubagentStop | unchanged | only `subagents` and the records change: a start adds the agent's record (`brief`, `Briefing`, its `agent_type`), a stop removes it. The SubagentStop that empties the list while `stop_pending` is set makes the session `done`, as the Stop would have (and sends the notification then). The SubagentStop of the subagent whose prompt is open ends that prompt: `working`, or `done` when it was the last one a Stop waited for |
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
other event of the lead (a tool, a prompt) replaces it (a subagent's own tool events do not), and if the wait ends without a
SubagentStop finishing it, the detail reads `Thinking`.

**What each subagent is doing.** Subagents run in the lead's session: their tool events carry the lead's `session_id`, and
also their own `agent_id` and `agent_type` (the lead's events have neither). The hook keeps a record for each subagent it
saw start (`agents` in the session file) and a tool event that carries a listed agent's id updates that record and nothing
of the lead's: a subagent's `Bash · npm test` is not what the lead is doing.

| Event of a listed subagent | Its record |
|---|---|
| SubagentStart | added at the end: `brief`, `Briefing`, `since` and `started` now, `type` from the event. A repeated start of a listed id starts its record again (and moves it to the end); a start that names no type keeps the one the record has |
| PreToolUse | `activity` and `detail` of the tool, as the lead's would be (`read`, `Read · note1.txt`) |
| PostToolUse, PostToolUseFailure, PermissionDenied | `think`, `Thinking` |
| PermissionRequest | the activity of the tool it wants, and the question as `detail` (`write`, `Wants to use Write: out.txt`), the same text as the session's detail. A Notification of a listed agent that makes the session `waiting` puts its text in `detail` |
| SubagentStop | removed |

Each of them (except the stop) also renews `started`; `since` changes when `activity` changes, not when only the detail does. A
record with no `type` takes it from its next tool event. The history is not written for any of this: a line is appended when
the *session's* state changes, as before.

What the session itself does with a subagent's tool event: it is `working`; when it already is, nothing else changes, so the
lead's detail stays the lead's own (and while a Stop waits, `waiting on 2 subagents` stays what the row says, instead of
being replaced by whatever the last subagent ran). When the event is what ends a prompt (the asker's own next event) or wakes
a session that was `done`, `ready` or in `error`, the session is `working` with `think` and `Thinking`, or with the wait text
when a Stop is pending, without naming the tool. The prompt of the asker, the pending Stop, the count and the expiry follow
the rules below as ever. Also while a prompt is open: a *sibling's* tool event leaves the session as it is but does update the
sibling's record, because it goes on working.

**An event from an agent that is not listed** (its start was never seen, it was dropped after two hours of silence, it fell off
the end of the 64): it does not bring a record back, and the session is `working` as for any subagent event but the lead's
detail does not get its tool either: after the expiry the lead's row would otherwise show `Bash · …` that nobody can tell
from the lead's own. A PermissionRequest of such an agent is still the session's question, with its id as `waiting_agent`.
Agents counted without an id have no record at all.

**Whose prompt it is.** Subagents run in the lead's session: their tool events carry the lead's `session_id`, and also
their own `agent_id` (the lead's events have none; in captured runs a subagent's PreToolUse, PostToolUse and
PermissionRequest all carry it). So while a prompt is open (`waiting`), a tool event from any other agent than the one that
asked leaves it as it is, and a busy sibling cannot hide the question. The asker's own next event clears it (a tool event
or its SubagentStop), and so do a new prompt, a StopFailure, a new session, and the lead's Stop when the lead asked (or the
asker is no longer in `agents`). The session is then `working` (`Thinking`, or `waiting on N subagents` while a Stop still
waits for the others: the tool the asker went on to run is in its record; a SubagentStop that ends the asker's prompt says the same). A lead's Stop while a listed subagent's prompt is open only sets `stop_pending`. A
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
Subagents counted without an `agent_id` have no record and no start time and never expire; a SessionStart (`/clear`, resume) clears them.

## What clawd-status sessions adds

`bin/clawd-status sessions` is what the widget polls. It prints one line:

```json
{"sessions":[…],"quiet":false,"history":true,"most_urgent":"waiting","waiting":1}
```

Each session is its file (without `usage`, which only `clawd-status usage` reads) plus the keys below; the sort order, `most_urgent`
and `waiting` are worked out after the process tree's corrections (next section).

- `station`: where the office puts it. A working session is in the `meeting` room while one of its `agents` has the activity
  `brief` (a subagent that started and has not yet run a tool), and otherwise at the station of its own `activity` (`think`,
  `read`, `write`, `bash`, `web`; anything else is `think`), whether it has subagents or not. Any other session: the state
  (`waiting`, `done`, `error`, `ready`, `idle`). Subagents that were only counted (no record) do not make a meeting.
- `agents`: what each subagent of the session is doing, in start order and at most 64, as the widget gets it:
  `[{"id":"a1b2…","type":"general-purpose","activity":"read","detail":"Read · sampler.py","waiting":false,"since":1797700100}]`.
  It is the file's `agents` cleaned: every text is one plain line (control characters and separators folded to single spaces,
  `id` and `type` at most 64 characters and `detail` 80, cut with an `…`), `activity` is one of `brief`, `think`, `read`, `write`,
  `bash`, `web` (any other word is `think`), `since` a whole number of seconds, and a record without an id is left out.
  `waiting` is true for the agent whose question is open: the session is `waiting` and the file's `waiting_agent` is this
  agent's id. A session whose file has no `agents` (the previous hook's) has `"agents": []`; `subagents` stays the count. The
  keys of a record in the file that are not in this list (`started`) are not passed on.
- `rank` and the order: `waiting` 5, `error` 4, `working` 3, `done` 2, `ready` 1, `idle` 0; within a rank the session that
  has been in its state longest comes first.
- `state` becomes `idle` when a session has been `done` for 10 minutes, counted from `since`, the last change of state.
  The hook does not know this; only `clawd-status` does. (This one is not marked: it is a rule about time, not a guess.)
- `age_s`: seconds since `since`.
- When the process tree shows that the hook's picture is wrong, `state` (and with it `activity`, `detail`, `station` and
  `rank`) is the corrected one and `state_source`, `hook_state` and `inferred` say so; a session that has gone quiet gets
  `stale` and `stale_s`. See [what the process tree adds](#what-the-process-tree-adds).

Sessions whose process is gone are dropped, and their files are deleted. A file that is not a session (half written, wrong
shape) is skipped and left alone. `quiet` says whether the quiet file exists, and `history` is false while the file
`no-history` exists (see [History](#history)): the widget keeps room for the timeline and the Recently finished line only while
it is true, so it knows that before the popup has ever been opened. A script without the key means true. When it drops a
session whose process is gone, it also writes that session's end into its history; see below.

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
`…`, compared whole; a detail of exactly 80 characters that ends in `…` is taken for a cut one even when it is a command of 61
characters that really ends in `…`, and is then compared on its first 60 characters like one. A command line of any other shape (no `&& eval '`, another tail, another number of arguments, a name that
is not a shell's, bytes that make it another text) gives no match. The only sibling this lets through is one running *the same
text after blanks are folded*, or, for a long command, the same first 60 characters, which the prompt cannot tell apart from the
real one. The two do not fold the same characters: the hook folds every Unicode control, format and separator character
(`\p{C}` and `\p{Z}`: no-break and zero-width spaces, line and paragraph separators, the byte order mark, ...), the script what
bash's `[[:space:]]` and `[[:cntrl:]]` match in the locale it runs in (the ASCII blanks and control characters; in a UTF-8 locale
also the C1 controls and the Unicode spaces such as U+2028 and U+3000, but not U+00A0 or the format characters; checked over
every code point up to U+2FFFF in the C and C.UTF-8 locales: nothing the script folds is outside the hook's set). A command that holds
a character the hook folds and the script does not (a no-break space, say) is never matched: its prompt just stays `waiting`,
and so does any other difference between the two, which can only make the texts unequal.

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
when their session's file is gone, and with a session that `sessions` finds dead (in the same step that ends its history, and
not for one that turned out to have been resumed meanwhile: its files stay, and so does this one). This is the one thing the overlay writes; it never writes a session file. (It holds the
command text the session file already holds, in a file with the same mode, in the same folder. A link, a pipe or a folder in
the place of a memory file is neither read, written nor followed, and neither is a link in the place of the `approved` folder
itself: nothing behind it is read, written or deleted, not even by the clean-up of the memories of sessions that are gone.)

Only the file's modification time says when the hook last wrote (every event rewrites the file, including the ones that
change nothing in it), so it costs one `stat` call for all the sessions, and only when a working session has been in its
state for longer than its limit (60 s for a Bash tool, 600 s for most of the rest, 3600 s for an MCP call or an agent).

What is looked at is the process's children as all its threads list them (`/proc/<pid>/task/*/children`: Claude Code starts
its commands from the main thread, and reading the others too costs about 0.2 ms), and each child's `stat`, and `cmdline` for a
shell that started late enough. All of it is read with shell builtins. A process with more than 64 children is not looked into at
all (nothing is said about it; a list of 716 characters or more is taken for more than 64 without being read on): the most that can be read costs about 22 ms, and a Claude Code process has some ten. Whatever
cannot be read, because a process exited between two reads or the file is not there, is no evidence: nothing is corrected.
After looking, the pid is checked once more against `pid_start`, so a pid that was reused meanwhile corrects nothing.

### The rules and the subagents' records

A subagent's tool events no longer write the lead's `activity` and `detail`, so what the rules read there is now always the
lead's own. Each rule was looked at again for that:

- **approved** reads the session's detail `Wants to run Bash: <command>`, which a subagent's prompt still sets (the question
  is the session's too, so that notifications and the door work), and a Bash tool's shell is a child of the same process
  whichever agent ran it. It means what it meant. When it corrects a prompt the session is `working` and none of its agents is
  `waiting` any more (the correction clears `waiting` on the records, like the state), and the station is the usual rule's.
- **interrupted** needs the lead's last tool to be Bash and no subagents and no pending Stop. The condition is the same, and
  so is its reason: a subagent can be writing for a long time without a sound, and an Esc on the lead's Bash says nothing about
  it. What changed is what the lead's `Bash · …` is: it used to be the last Bash of anyone in the session, and is now the lead's
  own. For a session without subagents nothing changed at all.
- **stale** takes its limit from the lead's detail: an hour when the tool in flight is neither Bash nor a quick one (an MCP call,
  an agent), 10 minutes otherwise. A lead that waits for a foreground subagent now shows its own `Agent · …` for as long as the
  subagent works, and so gets the hour (the subagent's own events still rewrite the file, so the hook has to be silent for the
  whole hour). Before, the subagent's first tool replaced that detail and the limit followed that tool, mostly the ten minutes of a quick one.
  It marks, it does not change a state, and it never touches `agents`.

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

**The history does not see the correction.** The timeline of an opened row and the Recently finished line come from the hook's
own history lines (see [History](#history)), which hold the hook's states only: nothing is written to them for an inferred
state. So a row can say `inferred: approved · Running Bash: ...` with `Working 6 s` while its timeline still shows the prompt
as an open `waiting` stretch, which keeps growing (and the line under it counts that time as waiting), until the hook records the
end of the command. For an interrupted tool the timeline's last segment is `working` and goes on. The two do not say the same on
purpose: one is what the hook reported, the other what the process says now.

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
  its record in `agents` stay.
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

## History

The session file is only the present. So that the popup can show a timeline of a session and what ended while you were away,
`clawd-hook` also keeps a history, and `clawd-status history` reads it.

### The history file

`~/.local/state/clawd-panel/history/<session_id>.jsonl`: one file for each session, mode 0600, in a folder of mode 0700, one
compact JSON object on each line, oldest first. The hook appends a line when the session's `state` changes (a new session
counts: it has no earlier state), and when a session ends. It does not append for an event that leaves the state alone: a tool
call that keeps the session `working`, a subagent that starts or stops, an `idle_prompt` on a session that is `done`, a
compaction in the middle of a turn. The append is `printf >>` in the shell, under the session lock the hook already holds, so
overlapping hooks append whole lines in the order in which they changed the session file.

```json
{"t":1797700123,"state":"waiting","activity":"none","detail":"Wants to run Bash: git push","project":"docs-site",
 "account":{"label":"Personal","color":"#ffe08a"},"prev_detail":"Edit · index.md"}
```

| Field | Meaning |
|---|---|
| `t` | Epoch seconds of the change |
| `state` | The new state: `ready`, `working`, `waiting`, `done` or `error`; or `ended` for the end of a session |
| `activity`, `detail` | What the session file said at that moment (`none` and `Session ended` for an end). `detail` is one line of at most 80 characters, as in the session file |
| `project` | The last part of the working folder (`Home` for your home folder): the session file's `project`, never the path |
| `account` | `label` and `color`, as in the session file |
| `prev_detail` | The detail the previous state ended with: `Edit · index.md` for a `working` that ends in `waiting`. Missing on the first line of a session. It is what names a working stretch (the last tool it used) |
| `lost` | `true` on an `ended` line that the hook did not write (see below) |

**Privacy.** A line holds the same kinds of fields as the session file, and in the same form: no folder path (only its last part,
folded to one line and cut to 80 characters), no session id (the file name has it), no prompt text, and the details are the same
cut, one-line tool commands. What the session file does not do is forget: it holds only the present, while the history keeps
the past details too, up to 500 changes of state for as long as the session lives and 24 hours after it ended. A command that
was once in a session file can therefore be in the history long after the session file changed. Nothing is sent anywhere.

**Turning it off.** An empty file `~/.local/state/clawd-panel/no-history` (`$CLAWD_STATE_DIR/no-history`) makes the hook append
nothing and `clawd-status sessions` write no end, `clawd-status sessions` say `"history": false`, and `clawd-status history`
answer `{"enabled": false, ...}` with nothing in it; the widget then shows no timeline and no Recently finished line. Removing
the file turns it on again. The switch stops the recording and the showing, not the expiry: a full `history` look (the popup
asks once whenever it opens) still deletes the files that are past their time and cuts the long ones, so what was recorded
before is gone 24 hours after its session ended and is not made permanent by switching the history off. It adds no line. Nothing
is deleted at once when the file is created; `rm -r ~/.local/state/clawd-panel/history` does that.

**What the end of a session looks like.** `SessionEnd` appends `{"state":"ended","detail":"Session ended",...}` and then
deletes the session file. A session whose process died without a SessionEnd (a killed terminal, a crash) is dropped by
`clawd-status sessions`, which then appends `{"state":"ended","detail":"Session closed without ending","lost":true,...}`
(only when it has a history file that does not already end with an `ended` line, and with the history on). `clawd-status history`
does the same for a file whose session has no session file at all and no end. A session id that is used again (a resumed
session) goes on in the same file after its `ended` line: the newest life, the lines after the last `ended` line, is what is
shown for a live session.

### clawd-status history

`bin/clawd-status history [--since <epoch>] [<session_id>]` prints one line. The widget runs it when the popup opens and every
15 s while it is open, and never while it is closed. `sessions` reads a history file in one case only: when it drops a session
whose process is gone and that session has a history, it reads that whole file with a shell builtin (at most about 500 lines) to
see whether its last non-blank line is already an end, takes the session's lock, looks again at the end of the file and at the
session file (a session id that started again meanwhile, a resume, has a different process in its file: it gets no end, and its
files are not deleted; a link, a pipe or a folder in the place of the file is never read and is treated the same way), and appends the end. So the once-a-second poll costs what it did.

```json
{"enabled":true,"now":1797700500,"since":1797614100,
 "live":[{"session_id":"0d2f…","project":"docs-site","account":{"label":"Personal","color":"#ffe08a"},"started_at":1797697500,
          "clipped":false,
          "segments":[{"state":"ready","from":1797697500,"to":1797697540,"detail":"New session"},
                      {"state":"working","from":1797697540,"to":1797699000,"detail":"Edit · index.md"},
                      {"state":"waiting","from":1797699000,"to":null,"detail":"Wants to run Bash: npm publish"}],
          "totals":{"ready":40,"working":1460,"waiting":1500,"done":0,"error":0}}],
 "ended":[{"session_id":"7c1e…","project":"blog","account":{"label":"Personal","color":"#ffe08a"},"final_state":"done",
           "detail":"Finished · 12 m 3 s","ended_at":1797700020,"started_at":1797697560,"duration_s":2460,"working_s":1500,
           "waiting_s":120,"lost":false}],
 "ended_count":1}
```

- **enabled:** false while `no-history` exists; then `live` and `ended` are empty. Only the expiry below still happens (and
  with a session id nothing at all).
- **now, since:** the script's clock, and the start of the window: `--since`, by default 24 h before now
  (`$CLAWD_HISTORY_TTL` seconds, 86400).
- **live:** every session that has a session file and a history that does not end with an `ended` line and has at least one
  state line, oldest start first. (A live session with no history file is not there.) Of its newest life:
  - **segments:** the consecutive stretches of one state, `{state, from, to, detail}`, from `since` on (one that began before
    it is cut to start there). `to` is `null` for the one that goes on. Neighbours of one state are one segment. A `working`
    segment's `detail` is the last thing it did (the `prev_detail` of the line that ended it), every other one's the detail it
    began with, in plain text, one line, at most 80 characters. At most `$CLAWD_HISTORY_MAX_SEGMENTS` (48, never below 2)
    segments are returned: when there are more, the oldest ones become one `{"state":"mixed","from","to","detail":"<n> earlier
    changes","n":<n>}`.
  - **totals:** seconds spent in each state over the same window, counted before that merge, up to `now` for the open one.
  - **clipped:** the life began before `since`.
- **ended:** the sessions whose newest life ended at or after `since`, newest first, at most 50 (`ended_count` is how many there
  are). `final_state` is the state before the end, `detail` that state's text, `duration_s` the time from the first line of the
  life to the end, `working_s` and `waiting_s` the time in those states, `lost` whether the hook never wrote the end.
- **A session id:** with `<session_id>` only that session is looked at, and nothing is written (no clean-up, no end marker; a
  file with no session and no end is reported as ended but not changed). An id that is not `[A-Za-z0-9_-]{1,128}`, a `--since`
  that is not a whole number, or another argument is a usage error (exit 2). The data can never make it fail: it exits 0 and
  prints one line, with an empty document when `jq` could not run.

### Retention and clean-up

A full look (no session id) does the housekeeping, so that the files stay small:

| What | When | What happens |
|---|---|---|
| An ended session | its newest `ended` line is more than 24 h old (`$CLAWD_HISTORY_TTL`) and it has no session file | the file is deleted |
| No session file and no `ended` line | its newest state line is more than 24 h old | the file is deleted |
| The same, younger | | the file gets an `ended` line with `lost: true` at `now`, and the session shows as ended |
| Nothing readable | no line that parses as a state, and no session file | the file is deleted (one that a live session owns stays) |
| An empty file | zero bytes, and no session file (a session may be about to write its first line) | the file is deleted |
| A leftover of a trim | `.<session id>.<pid>.tmp` of exactly that shape, a plain file, more than 60 s old | deleted (a younger one may be another look's trim at work) |
| An over-long file | more than 500 lines (`$CLAWD_HISTORY_MAX_LINES`), blank and damaged ones counting | cut to its last 500, through a temporary file and `mv`, while holding the session's lock (the hook's); if the lock is held for more than 2 s the cut waits for the next look |
| Anything else in the folder | a name that is not `<session id>.jsonl`, a link, a folder | never touched |

All of that also happens while the history is off (see "Turning it off"), except for the one thing that adds a line: a file
with no session and no end is not given its end.

A line that does not parse as a JSON object with a number `t` and one of the five states (or `ended`) is skipped, a time that
goes back is raised to the one before it, a time after now is read as now (so a clock that was set back, or a wrong line, does
not pin the lines after it, or an end, to the future), and an `ended` line right after another one is dropped (the same end
written twice when the hook's SessionEnd and the end `sessions` writes for a dead process meet; both writers look at the end of
the file again after they get the session's lock, so it is rare). A damaged file or a clock that moved gives a shorter timeline, never an error. A
live session keeps its file however old it is: only the last 500 lines are kept. Because the trim is by line, the start of a
very long session can be lost: its duration is then counted from the oldest line that is left.

### The widget

`Backend.qml` runs `clawd-status history` when the popup opens (whatever Quiet mode says), then every 15 seconds while it is open
and Quiet mode is off, and never while it is closed. A history that says `enabled: false`, or a sessions poll that says
`"history": false`, stops that timer (the opening's read still happens: it is what expires old files), and the popup makes no
room for the history unless either of them says it is off; the sessions poll says so from the start, before the popup is first
opened. A sessions poll that turns the history on while the popup is open reads it at once. `package/contents/code/history.mjs` does the rest (it has the tests in `tests/history.test.mjs`):

- **The strip** (`Timeline.qml`): the segments laid out over the row's width in whole pixels, each as wide as its share of the
  time and at least 3 pixels (`sizes.timelineMin`); what the narrow ones take extra comes off the widest. The open segment ends
  at the document's `now`. The strip is 8 pixels high (`sizes.timeline`) in the state colours of the theme (a `mixed` segment in
  `cardBorder`), without animation. Its line of text is `Working 12 m · waiting 1 m · finished 4 m ago`: the script's totals
  for working, waiting and error, and `finished … ago` while the session is done. The tooltip of the segment under the pointer is
  `Working 14:02–14:14 · Edit · index.md` (local time, `–now` for the open one, the seconds for one shorter than a minute).
- **Recently finished** (`Recent.qml`): `<n> sessions ended in the last 24 h`, always one line of 32 px while the history is on,
  so the Services section does not move as sessions end; opened, one row of 32 px for each, at most four visible. The rows are
  a ListModel updated in place by session id.
- **While you were away:** `Backend.closedAt` is the time (the widget's own memory, no file) the popup was last closed. Opened
  more than 600 seconds later, the answer to the opening's history read is turned into `1 needs you · 2 finished · 1 ended since
  you last looked` (`awaySummary`) and shown in the header's second line for 15 seconds. It counts sessions: `needs you` those
  that are waiting now and began to wait after the time you left, `error` and `finished` those that entered that state
  after it, `ended` those whose end is after it.
- A row has the same height with or without a timeline to show (the strip and its line are reserved while the history is on), so
  an answer that arrives after the row was opened moves nothing. With the history off the row has neither.

## Tokens and context

`clawd-status usage` says how full each live session's context is and how many tokens it has used, and adds them up for each account.
The widget asks for it when the popup opens and every 15 seconds while it is open (never while it is closed, in Quiet mode only on
opening) and the `sessions` poll never does. The README has what a user needs ("Tokens and context"); this is the reference.

### Where the numbers are

Looked at on Claude Code 2.1.353, with a throw-away headless run per question (`claude -p` with a logging hook, `--setting-sources
project`, `--no-session-persistence`); field names only were kept.

| Source | What it carries | Used |
|---|---|---|
| Hook payloads | Every event: `transcript_path`. PreToolUse, PostToolUse, PostToolUseFailure, Stop and SubagentStop: also `model`, `effort` and `context_window`, whose only field is `context_window_size`. Not UserPromptSubmit, SessionStart, SessionEnd or PreCompact (`trigger`, `custom_instructions`). SubagentStop also has `agent_transcript_path`. **No payload carries the tokens in use** | The model and the window's size (the limit), by the hook; the path |
| The transcript, `transcript_path` | A line for each content block of an answer: `type` `assistant`, `isSidechain`, `message.id`, `message.model` and `message.usage` (`input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, `output_tokens`, and more), the same `usage` on every line of one answer. A compaction is a `system` line with `subtype` `compact_boundary`. It is also the file with all the text | The numbers, read as below |
| Subagent transcripts, `<transcript minus .jsonl>/subagents/agent-<id>.jsonl` | The same lines, with `isSidechain` true | Added to the session's total |
| A status line | `context_window` (`current_usage`, `used_percentage`, `total_input_tokens`) and `cost`, handed to the command the user configures | Not used: only for those who configure one, and it is theirs |

The context window's size therefore comes from the hook and the tokens from the transcript; that is the least text exposure there is (a status line would
need a setting of the user's, and the payloads do not have the numbers). A transcript can be tens of megabytes (the measured real case: one of 73 MB with 52
subagent transcripts of 162 MB; ones of several hundred megabytes exist), so it is read
once from the start and after that only from where the last look ended.

### What is read

`clawd-status usage` opens, in this order: the session files (for each one's `pid`, `pid_start`, `account` and `usage`; the rest of the file,
detail line included, is parsed along and dropped), the cache files, `prices.json` (a plain file of at most 64 KB), and for each
live session its transcript and the files of its subagents. Nothing is opened while `no-usage` exists.

A transcript is read as `tail -c +<offset> | head -c <length> | grep -a -F -e '"type":"assistant"' -e '"subtype":"compact_boundary"' | jq`.
The shell script never holds any of it: the bytes go from program to program through pipes, and the script reads back one line of
numbers. `grep` lets through the lines that contain either string: answers, compactions, **and any line that merely contains one of the
strings in nested JSON**; the other lines are never parsed. `jq` parses every line that gets through completely, in memory (the text, the thinking
and the tool inputs of an answer included), holds it as one variable until the next line, and keeps from it only: `message.id` (kept when it is
`[A-Za-z0-9_-]{1,64}`, else it is no id), `message.model` (cut to 64 characters, anything outside `[A-Za-z0-9._:/@+[]-]` removed),
`isSidechain`, and `message.usage`'s four counts (each a number from 0 to 1e15, else 0); from a compaction only that it happened. Its
output is a state of numbers, model names and one id, which is what goes to the cache. Nothing else of any line reaches a variable of
the script, an output, a log or a file. The tests plant a marker in every kind of text of a transcript, in ids and model names (with
`$(...)`, line breaks, 500 characters, after the 64th character), and search the answer, the cache and stderr for it, and sample the
arguments and the environment of every program a look starts while it reads 60 MB; the marker is nowhere.

An answer is counted once however many lines it has: the line that repeats the id of the last one replaces it. `<synthetic>`
answers (what an interrupted request leaves, with no usage) are skipped. In the lead's file an answer with `isSidechain` true is
skipped (a subagent's own file has it); in a subagent's file every answer counts. A line that does not parse, or a number that is not
one, is skipped or zero, and nothing makes the command fail.

### The numbers

- **Context** is `input_tokens + cache_creation_input_tokens + cache_read_input_tokens` of the last answer of the lead that had any (what the request
  sent, cached tokens included; the output is not in it). A compaction sets it to unknown until the next answer. It is not a total, and
  after a compaction it is smaller.
- **Limit** (`context_limit`): the `context_window_size` the hook recorded, when the recorded model is the model of the last answer (a
  `[1m]`-style suffix in brackets is ignored); else the user's `context_limit` for that model in `prices.json`; else absent. A
  model changed in the middle of a session therefore shows no percentage until the next tool event or Stop brings the new model's
  window. No table of real models is kept here.
- **Tokens** are `input + output + cache_write` summed over every answer of the lead and of every subagent file; `total_tokens` is the split
  of all four (cache reads included); `agent_tokens` is the part of `tokens` that came from subagents. A model change keeps the
  totals for each model apart (at most 16 models, the rest in `other`) so the estimate is right.
- **Cost** (`cost_estimate`, only with a price table in which every model the session used has all four prices): the sum, over models, of
  each count times the model's price per million, rounded to 6 decimals. A session with an unpriced model has none, and an account's
  `cost_estimate` is the sum over those of its sessions that have one, with `cost_sessions` saying how many; the widget writes it in
  the line only when `cost_sessions` equals `sessions`.

### The answer

```json
{"enabled":true,"now":1797700500,"priced":true,"currency":"$",
 "sessions":[{"session_id":"0d2f…","account":{"label":"Personal","color":"#ffe08a"},"model":"example-model-large",
              "context_tokens":124000,"context_limit":200000,"tokens":1594000,
              "total_tokens":{"input":1200000,"output":84000,"cache_read":9100000,"cache_write":310000},
              "agent_tokens":0,"cost_estimate":1.2,"complete":true}],
 "accounts":[{"label":"Personal","color":"#ffe08a","sessions":1,"tokens":1594000,
              "total_tokens":{"input":1200000,"output":84000,"cache_read":9100000,"cache_write":310000},
              "cost_estimate":1.2,"cost_sessions":1,"ended":{"sessions":2,"tokens":420000,"cost_estimate":0.3}}]}
```

- `enabled` false (the file `no-usage`): `{"enabled":false,"now":…,"priced":false,"sessions":[],"accounts":[]}`, nothing opened.
- `priced` and `currency` (at most 3 characters, `$` by default): a price table with at least one complete model exists.
- A session is there when the file it was last told about has been looked at (or its cache says so): a live session whose `usage`
  has no usable transcript path (not absolute, not `.jsonl`, a `..`, a control character, a link, not a plain file of yours, or not
  there) has none. A field that is not known is absent: `model`, `context_tokens` (nothing answered yet, or a compaction), `context_limit`, `cost_estimate`.
- `complete` is false while the transcript has not been read to its end (the budget below) or the session has more subagent files than the cap.
- `accounts` are sorted by tokens, the biggest first. `sessions` counts the live ones with numbers. `ended` adds up the sessions whose cache is
  there and whose process is gone, as of their last look (a session that ended between two looks is only as new as the last one).

### The cache

`~/.local/state/clawd-panel/usage/<session id>.json`, mode 0600 in a folder of 0700, one line, through a temporary file (`.<id>.<pid>.tmp`)
and `mv`. A link or a folder in the place of the folder or of a file is neither read, written nor followed.

```json
{"v":1,"t":1797700500,"account":{"label":"Personal","color":"#ffe08a"},
 "m":{"ino":131072,"off":73100000,"st":{"t":{"example-model-large":{"i":3206,"o":2755955,"r":464309181,"w":10528541}},
                                      "last":{"id":"msg_01…","m":"example-model-large","i":2,"o":1128,"r":209549,"w":912},
                                      "ctx":{"tokens":210463,"m":"example-model-large"},"model":"example-model-large"}},
 "a":{"agent-a1b2":{"ino":131075,"off":1877144,"st":{"t":{…},"last":{…},"ctx":null,"model":null}}}}
```

`m` is the lead's transcript and `a` the subagents' (by file name, at most 512), each with its inode, the offset it was read to (always just
after a newline: a line still being written is left for the next look) and its state. `t` is the totals for each model (`i` input, `o` output,
`r` cache read, `w` cache write), `last` the last answer (its id lets the next look replace a response whose lines
were split over two looks), `ctx` the context after the last answer (null after a compaction), `model` the last answer's model.
It holds numbers, model names, one id for each file, the account's label and colour (the session file's), and nothing from a conversation.

A look reads a file again from its start when its inode changed (a replaced file), it is shorter than the offset (a truncated one), or, before it reads on, the byte before the offset is not a newline (a file emptied and written again under the same inode: a rewrite that happens to put a newline exactly there, or one regrown to exactly its old length, is not seen).
It reads at most `CLAWD_USAGE_MAX_SCAN` bytes (default 128 MiB) in all, the lead's file first; a longer transcript is read on in steps over the
next looks, and cuts the budget at a newline. A single line longer than the budget is read whole, to its own newline and no further, so the budget is
exceeded by that line and no more (a line whose newline is not written yet is waited for); nothing is given up, and the numbers stay right. A cache is written when something was read, when
there was none, and at least every 5 minutes; one that is damaged is started again. A cache whose session is gone is kept for
`CLAWD_USAGE_TTL` (24 h) from its last write, then deleted; a damaged one of a gone session is deleted at once. With `no-usage` the files and
the folder are deleted by the next `clawd-status usage` or `clawd-status sessions` (the second does it with one test for the folder). The cost of a look: about 20 ms with nothing new (a `stat` of the files, two `jq` runs), about 60 ms with an answer
added to each of 5 sessions, and for the first look at a transcript 0.1 s (73 MB, 25 % of it answers), 0.3 s (50 MB, 38 % of it
answers), 1.5 s for 256 MiB of the densest synthetic shape, which is why the budget is 128 MiB. `tests/bench_status.sh` prints them.

### The widget

`clawd-status sessions` carries `"usage": bool` (false while `no-usage` exists) as it carries `"history"`: `UsageStore.hint` is set from it at each poll, so that the meters' column (in every row, empty where the context is not known) and the totals line (while there is a session) are either there from the first frame or never, and the first numbers move nothing. `UsageStore.qml` (the `usage` property of `Backend.qml`) runs the command, keeps the last good answer (an unchanged one leaves everything alone;
three failed polls in a row forget it) and stops its timer for an answer that says `enabled: false`. `code/usage.mjs` makes the texts (tests
in `tests/usage.test.mjs`): `124k`, `1.8M`, `62%`, `≈ $1.20`, the meter's colour from the theme's `thresholds` (above 80 and 95 whole percent), the tooltips and
the accounts' segments; every text of the answer (model, labels, currency) is cut to one plain line and drawn as plain text. `ContextMeter.qml`
is in each row's header (its own column, `Theme.sizes.colContext`; no meter, no room), `UsageSplit.qml` under an opened row's timeline (the row is
that line taller, only when it has numbers) and `UsageFooter.qml` under the session list (there only when an account has numbers).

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
The history: once when the popup opens, then every 15 seconds while it is open and Quiet mode is off, never while it is closed
(see [History](#history)).

**A poll that never answers.** A sessions poll silent for 10 s, a services or history poll silent for 20 s is dropped (forgotten,
and the engine told to let go of it) and asked again. The engine keeps a source for a moment after that, and the same command
text asked at once, or on the next tick, is answered by the process that is still hanging (a probe: 20 ms later it starts a new
one). So the retry is asked under a text of its own, the plain one with a ` #<n>` shell comment, which makes the engine start it
through `/bin/sh`. Every other poll keeps the plain text and the direct start: a shell in front of `clawd-status` measured 0.5 to 0.8
ms more per start, which the once-a-second sessions poll would pay for ever (`Backend.dropPoll`, `retryText`).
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

The meeting room covers **subagents only**. A session whose subagent has just started (it has used no tool yet) stands in the
meeting room, and that subagent sits at the table; every other subagent is a Clawd at the station of what it does (see
[The office: styles, figures and placement](#the-office-styles-figures-and-placement)).
A session whose subagents were only counted (no `agent_id` in the payload: `agents` is empty while `subagents` is not) has no
subagent Clawds: there is no record to say where one would stand, and it never stands in the meeting room.

Agent teams are not in it. Teams are off unless `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` is set, and the Claude Code docs
say teammates start only in an interactive session. In a test with Claude Code 2.1.353, a headless run (`claude -p`) with
the variable set started its "teammate" as an ordinary subagent, and none of `TeammateIdle`, `TaskCreated` or
`TaskCompleted` fired. So the events of a real team were never captured, and the hook does not count teammates. What the
docs say: an in-process teammate fires SubagentStart each time it handles a message, and the docs name no matching
SubagentStop (there is `TeammateIdle` instead). Counting those as subagents could leave a count that never goes down.
Split-pane teammates are separate Claude Code processes, so each would show as a session of its own.

## The office: styles, figures and placement

What the popup's office draws is four pure modules in `package/contents/code/` and one QML file that binds them
(`Office.qml`). Nothing here reads a file or runs a command.

**The `agents` list the widget consumes** is the one `clawd-status sessions` gives each session (see "What clawd-status sessions
adds" above for its fields and the rule for `station`): one record for each subagent in start order, at most 64, with `activity`
`brief` from its start until its first tool. The widget does not trust it more than any other text from a hook payload:
ids are cut to 64 characters, types to 24 and details to 80, an `activity` it does not know is `think`, `waiting` counts only when
it is `true`, entries that are not objects (a `null`, a number, text) are skipped, a repeated or empty id gets a suffix so each agent
has a Clawd of its own, and everything is drawn as plain text (`textFormat: Text.PlainText`), never as rich text. The
placement's input key is built from the cleaned list, so a list of 10,000 nulls costs nothing and breaks nothing. `agents` that is
present, even empty, wins over the count: a session whose subagents were only counted (`agents` empty, `subagents` not) has no
subagent Clawds. Only when the key is absent altogether (a `clawd-status` older than the records) a `subagents` count above 0 makes
that many subagents, all being briefed, at the meeting table, tagged `a1`, `a2` ... (`figures.mjs`: `normalizeAgents`.)

**Figures** (`figures.mjs`, `figuresOf(sessions, book)`). One figure per session (its lead) and one per agent:
`{ key, kind: 'lead' | 'sub', sid, agentId, station, pose, scarf, label, project, letter, accent }`. A lead's station is the
`station` of its session, with one rule: a *working* lead stands in the meeting room while any of its agents is `brief`, and
otherwise at the station of its own activity (a script that says `meeting` while nobody is being briefed gets `think`, or the
activity when it names one); a lead that waits, errs or has finished stays where it is. A subagent's station is the one of its
activity (`think`, `read`, `write`, `bash`, `web`; `brief` is `meeting`), or `waiting` (the door) when it asks for a
permission. Poses: a lead's follows its station (`working`, `briefing` in the meeting room, `waiting`, `ready`, `done`, `error`,
`sleeping`); a subagent is `working`, `ready` at the table or `waiting` at the door. The coffee machine, the couch, the error
spot and the entrance (`done`, `idle`, `error`, `ready`) are only for leads. The label of a lead is its project cut to 12
characters; a subagent's is its number, `a1`.

**The book** (`track(book, sessions)`): the widget's memory between polls, kept by the office. A session gets the lowest free
letter when it is first seen, keeps it until it ends and gives it back (letter 0 is A; the chip's accent is
`accents[letter % 6]` of `theme.mjs`; past Z a chip is a number). A session's agents are numbered `a1`, `a2` ... in the
order they are first seen and keep their number until they end; a number that is free again goes to the next agent that starts
(the lowest free one), so the numbers of a session never run past the number of its agents at one time, and they start again at
`a1` once a session has no agent. Keys in the book are prefixed, so an id like `__proto__` is still an id; a figure's key is
`L:<session>` or `S:<session>:<agent>` with `:` and `%` in the ids escaped (`%3A`, `%25`), so two ids never make one key.

**Styles** (`styles.mjs`): an office style is data:

| Field | Meaning |
|---|---|
| `id`, `name`, `summary` | the key kept in the configuration (`officeStyle`), the picker's name and its one line |
| `width`, `height`, `room` | the scene in px (on the 4 px grid) and its picture in `package/contents/images/` |
| `windows` | the openings the sky is painted into: `{ kind: 'tall' \| 'ribbon', x, y, w, h }` in px; a `tall` one is the shipped window (`skyparts.js`, moved), a `ribbon` is drawn by `ribbonRects(w, h, sky)` of `office.mjs` |
| `lamps`, `labels` | the ceiling lamps' boxes, and the station names `{ x, y, text }` (a label must keep 4 px from a lamp and from the next label) |
| `door`, `badge` | where a finished subagent walks to, `{ cx, feet }`; where the `+N more` badge is |
| `maxFigures` | how many Clawds the scene draws (40) |
| `bands` | the floors (`{ min, max }`: the highest and lowest a figure's feet may be) a crowd may spread over; Two floors has two |
| `lift` | optional, `{ cx, feet: [one per band] }`: the lift between the floors. A Clawd that changes floor walks to it, rides it and walks out (`route()` of `office.mjs`) |
| `zones` | station -> `{ lead, sub }`, each a zone |

A **zone** is `{ grow, rows }`; a row is `{ cx, feet, px, dx, dy, n }`: `n` places, the k-th at `(cx + k dx, feet + k dy)`, where
`cx` is the middle of the Clawd and `feet` its feet (a sprite of 24 x 16 cells at `px` px per cell has its left at `cx - 12 px`
and its top at `feet - 15 px`, so `px` is the depth row: a row further back is drawn smaller). A zone's capacity is the sum of
its rows' `n`. `grow` (+1 down, -1 up) is the way a crowd takes more rows. Leads are drawn at 3 or 4 px per cell, subagents at 2
or 3. The four styles' sizes and capacities:

| Style | Scene | Lead places | Subagent places |
|---|---|---|---|
| `open` | 1040 x 560 | think 3, read 3, bash 3, web 3, write 3, meeting 1, waiting 2, ready 2, done 2, error 1, idle 1 | think 5, read 10, bash 9, web 3, write 5, meeting 4, waiting 3 |
| `classic` | 820 x 400 | think, read, write, bash and web 2 each, the front row 1 each | think 3, read 3, write 3, bash 1, web 1, meeting 4, waiting 2 |
| `wide` | 1280 x 400 | as classic | think 2, read 5, write 17, bash 3, web 4, meeting 4, waiting 3 |
| `floors` | 872 x 672 | as classic, on the ground floor | think 3, read 7, write 30, bash 4, web 4, meeting 4, waiting 3 |

**Placement** (`office.mjs`, `place(figures, style, { zoom })`; it returns `{ figures, overflow, overflowLeads, overflowSubs, chipOnly }`). It is
pure and deterministic, and bounded: the worst crowds (40 leads at one station or at the door, a lead with 39 subagents, eight leads
with four briefed subagents each, three leads with twelve subagents that all ask) cost under 2 ms in node and 13 ms in the QML
engine at zoom 1 (17 ms at worst at zoom 0.5, where a refused figure scans more; `tests/office_round2.test.mjs` counts the spots measured and holds them to the budgets below; `tests/office.test.mjs` holds node under 15 ms; `CLAWD_TIMINGS=1` prints the times).

1. The order is the stack order, the first on top (it gets the highest `z`): the leads in the order given (most urgent first),
   then the subagents of a session that asks for a permission, then the other subagents. The first `maxFigures` are candidates;
   the rest are `overflow`.
2. The k-th figure of a zone takes the zone's k-th place (after the last one, the last row carries on in its own step), kept
   inside the scene. **A figure is drawn only where a third of its sprite and a third of its whole click box (sprite plus the
   strip of its tag, the box `Office.qml`'s `MouseArea` has: `2 + 14 / zoom` px, so 16 at zoom 1 and 30 at 0.5, because the tag is drawn at its own size) stay uncovered by the click boxes of the figures before it**,
   which also means no two share a spot. If its place does not do, it takes the nearest spot that does: sideways toward the middle
   of the scene in 4 px steps (up to 40 each way), then to the next row, half a sprite lower or higher (`grow`), up to eight rows,
   inside the figure's floor band. The search has a budget (200 spots for a lead, 160 for a subagent): a figure for which it finds
   no spot is **not drawn and is counted** in `overflow` (`overflowLeads`: sessions, `overflowSubs`: subagents). Leads are placed
   first, so they are left out only when the leads alone fill the room, and a subagent that asks is placed before the others, so
   it is left out last. **A figure that needs the user is drawn in preference to any that does not:** a subagent that asks is first
   tried at the door; if the door has no spot, at the zone of its own activity (`workAt`, kept with its waiting pose); and if that has
   none either, the subagent placed last that does not ask (never a lead) is taken out, one after another, until the asking one finds
   the spot that left (it then stands last in `figures`, underneath). These retries and evictions share a budget of 1,280 spots per
   call (`RETRY_BUDGET`); `placeStats()` returns what the last call spent. Below zoom 1 every tag is its chip alone, drawn at its own
   size, so the strip and the tags in the collision tests are taller and wider in scene units. The overlap is measured with flat lists and no allocation per spot, with early exits (a box that covers
   two thirds settles it).
3. A subagent also steers clear of tags and labels: among the spots that keep the rule, one whose tag (estimated at the widest
   it can be) would touch a tag placed before it (2 px apart at least) or a station label is passed over for one that does not.
   A lead is not moved for its tag: its places are the room's (the shipped room's leads stand where they always did, pinned by
   `tests/helpers/classic_leads_golden.json`, made with the public branch's `place()`), and its tag gives way instead.
4. When more than 14 figures are candidates (`office.crowdThreshold` of `theme.mjs`) a subagent's tag is its chip alone
   (`tagMode: 'chip'`).
5. Each figure gets `tagMax`, how wide its tag may be: a lead's at most 98 px (its chip and 12 letters), a subagent's at most
   what its label needs (44), a chip 14, and no more than the room its neighbours leave on the same line (two tags of one kind
   each the distance between their middles less 2 px, a lead what a subagent's tag leaves it, and a subagent beside a lead too near
   for that a chip alone), so that no two tags touch in any scene. The tag is as wide as its text needs, up to `tagMax`.

`tests/styles.test.mjs` holds every style to the guarantee, measured exactly on the real boxes and independently of `office.mjs`:
each zone's capacity at its own places, a full house, the normal and the stress scenes, 40 figures and more, 150 seeded random
mixes, and adversarial scenes (40 at one station for every station and kind, 12 leads at the door, three times the capacity of
every zone together and zone by zone, 60 seeded mixes biased to one or two places with up to 12 sessions and 12 subagents each), in
every one of which every drawn figure keeps its third, every other figure is counted, and `place()` takes under 15 ms.

**Office.qml** binds it: a `ListModel` of figures keyed by `key`, updated in place so a Clawd that changes station walks. **While the
popup is closed nothing is placed** (the panel icon needs no positions; the letters and numbers of the book are kept all the same):
the sessions that moved meanwhile are placed once, where they belong with no walk, when it opens. The office considers the first `figures.MAX_SESSIONS` (40) sessions of the list (it is in order of urgency; each has at most 64 agents), so a poll's work does not grow with its input; the sessions past that are counted in the badge. A change of zoom places every figure again (the click box depends on it). (`placeClosed` places anyway: the
tests and the docs' pictures draw the office settled.) A walk is 1.4 s (`walkMs`), only while the popup is open and quiet mode is
off, an animation of `x` and `y` that Office.qml drives itself: a straight line, or, in a style with a `lift` and between its
floors, `route()`: to the lift on the Clawd's floor, a ride in its shaft (`rideMs`, 0.6 s), and out to its spot; no timer is
involved. A figure that is no longer there but whose session is walks to the style's `door` (by the lift if it is on the other
floor), in the `done` pose, and is taken out `leaveMs` after it set off, each at its own time (a tick of `office.sweepMs`, 250 ms, that runs only while
one is on its way); at most `office.maxLeaving` (12) are on their way at once, the one that left longest ago goes first when there are more; with the
popup closed or quiet they are taken out at once, and so is everything when a style changes (a switch re-places every figure with
no walk). A subagent's tooltip is `project · a2 · explore — Read · README.md`. All of the scene is on one item (`world`) at the
style's own size, scaled by `zoom` (1, 0.75 or 0.5) in compact mode; the name tags (chips alone below 1), the labels that fit
(`labelsAt()`: all at 1, those that do not touch at 0.75, none at 0.5) and the badge are undone against the zoom so they are text
at its own size on top of the scaled art.

**Compact mode** (`compact.mjs`, `pickLevel(spec, avail)`): the popup's height at each of five levels (full; a list of three
rows and Services folded; the same with the office at 0.75; at 0.5; at 0.5 with two rows, which exists for a small screen with the
tokens line reserved) is worked out from the heights of its parts, the tokens line (`UsageFooter`) among them while usage is on and there are sessions, and not when it is off (`Popup.qml`'s
`levelSpec`), and the first level that fits the screen's available area less a 40 px frame margin, **with room for an opened
session row** (200 px at full size, 80 in compact mode), is taken; on a small screen where none has that room, the first that fits
with every row closed; else the smallest. With no level roomy the most compact level that fits is taken (scanning from the last), so that more room never gives a more compact level; `tests/compact.test.mjs` sweeps heights and widths per style, usage on and off. The tokens line is reserved in the spec whenever usage is on, with or without sessions, so the level does not change when the first session appears. **The level is chosen from the screen and the style only**: the spec takes the list at its
full row count and the Recently finished line closed whatever they hold, so opening a row, the Recently finished list or the
Services section, or a different number of sessions, never changes the zoom (the lists scroll: in compact mode the Recently
finished list shows two rows, and an open session row gets the room that is left). An opened row scrolls into view (`revealSelected`): all of it when it fits the list, its end, with the buttons, when it is taller. The popup's content is at least
`sizes.popupMin` (700 px) wide: the header at its full labels and a usable detail column need that, and an office smaller than that
(0.75 or 0.5) is centred on a band of the scene's colour. `main.qml` passes in the area: `Plasmoid.availableScreenRect`, or the
screen's `desktopAvailableWidth` and `desktopAvailableHeight` where that is missing. A level changes nothing but the office's
zoom, the list's row cap, whether the Services section is folded and the list's height while a row is open. (The error strip
under the header, five seconds at most, is not in the spec.)

**The configuration** is `officeStyle` in `package/contents/config/main.xml` (a string, default `open`). `main.qml` reads it through
`styleOf()`, so a value that no style has (a configuration written by another version) is the default style, and writes it when the
popup's Office style menu emits `officeStyleChosen`.

## The office drawing

The original room (the Classic style) is one SVG on a 205 x 100 grid of 4 px cells (820 x 400 px). Its source is the `<svg>`
in `docs/reference/Office.dc.html`; `tools/extract_office_svg.py` checks it, takes the window's sky out (the widget paints
that from the time of day, see `skyparts.js`) and writes `package/contents/images/office.svg`. To change the room, edit
the reference and run the extractor (it writes the same bytes every time); do not edit `office.svg` or `skyparts.js`.

The other three rooms (Open plan 260 x 140 cells, Wide 320 x 100, Two floors 218 x 168) are drawn by `tools/office_art/`:
`rooms.py` builds each from the original room's own furniture (`pieces.py` cuts it out of `office.svg` by paint order; `shell()`
in `furniture.py` redraws its walls, floor and lamps, and `tests/test_office_art.py` checks that the two together reproduce
`office.svg` pixel for pixel) and the generators of `furniture.py` (bookcase, bench, console, rug, window ribbon ...), `validate.py`
holds the rules below as checks, and `python3 tools/office_art/build.py` writes `package/contents/images/office-<id>.svg`, the
same bytes every time (`--check` writes nothing and fails when a file differs; `--metadata` prints sizes, windows and lamps,
which the tests compare with `styles.mjs`). Edit the generators, not the SVGs. The windows of those rooms have no sky in the
picture: a tall window is `skyparts.js` moved, a ribbon window is `ribbonRects()` of `office.mjs`.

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
- **The Clawds' places are fixed** (the zones of `styles.mjs`): a Clawd stands in front of its furniture, on the doormat at
  the door, at the head of the meeting table. Anything that moves furniture must keep those places valid, and the ceiling
  lamps where the style's `lamps` say (the station labels sit between them, and `tests/qml/tst_layout.qml` measures that for
  every style).

