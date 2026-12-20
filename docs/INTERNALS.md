# Internals

The reference material behind the [README](../README.md): what the hook writes, how events turn into states, how the
status script and the widget read it, and the details of the buttons that start programs. You do not need any of this to
use the widget. It is here for when something looks wrong, or when you want to change the code.

Contents: [the hook](#the-hook), [the session file](#the-session-file), [events and states](#events-and-states),
[subagents and open prompts](#subagents-and-open-prompts), [what clawd-status adds](#what-clawd-status-sessions-adds),
[History](#history), [Go to session](#go-to-session), [Services](#services), [New session](#new-session),
[Programs the widget starts](#programs-the-widget-starts), [Agent teams](#agent-teams-and-the-meeting-room),
[The office drawing](#the-office-drawing).

## The hook

`bin/clawd-hook` reads one hook event from Claude Code on stdin and writes one file per session, through a temporary file
and a rename. It always exits 0 and prints nothing, because the output of some hook events goes back into the session. It
makes no network call. A run takes about 10 ms (`tests/bench_hook.sh` prints the median; the limit is 20 ms). Events of one
session are serialised with a lock, so two hooks that overlap do not undo each other. `SessionEnd` deletes the file. On each
change of state (and at the end of a session) it also appends one line to the session's [history](#history), in the same
single `jq` call and without starting another program.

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
event, so it stays shown until the next one; an `idle_prompt` does not end a `waiting` state. Whether Claude Code fires
`idle_prompt` while a prompt is open was not captured, and the hook is built to be right either way.

**Subagents that never stop.** A subagent that ends without a SubagentStop (an interrupted one) would hold the session in
`working` for good, so every event drops the subagents whose time is more than two hours old; a subagent that keeps working
renews its time with every tool event. If that empties the list, a pending Stop is over: a SubagentStop makes the session
`done` as above, and any other event (a tool, a prompt) simply ends the wait, because the session is evidently working.

The two hours are only checked when the session sends an event. A session that goes quiet right after such a Stop keeps
showing `working` until its next event; a new prompt clears the wait, but the id stays listed until the two hours are up.
Subagents counted without an `agent_id` have no start time and never expire; a SessionStart (`/clear`, resume) clears them.

## What clawd-status sessions adds

`bin/clawd-status sessions` is what the widget polls. It prints one line:

```json
{"sessions":[…],"quiet":false,"history":true,"most_urgent":"waiting","waiting":1}
```

Each session is its file plus:

- `station`: where the office puts it. A working session's `activity`, or `meeting` while `subagents` is above 0;
  otherwise the state (`waiting`, `done`, `error`, `ready`, `idle`).
- `rank` and the order: `waiting` 5, `error` 4, `working` 3, `done` 2, `ready` 1, `idle` 0; within a rank the session that
  has been in its state longest comes first.
- `state` becomes `idle` when a session has been `done` for 10 minutes, counted from `since`, the last change of state.
  The hook does not know this; only `clawd-status` does.
- `age_s`: seconds since `since`.

Sessions whose process is gone are dropped, and their files are deleted. A file that is not a session (half written, wrong
shape) is skipped and left alone. `quiet` says whether the quiet file exists, and `history` is false while the file
`no-history` exists (see [History](#history)): the widget keeps room for the timeline and the Recently finished line only while
it is true, so it knows that before the popup has ever been opened. A script without the key means true. When it drops a
session whose process is gone, it also writes that session's end into its history; see below.

`bin/clawd-status services [--gpu]` prints one line with the keys `services` (a list, one entry per service of
`services.json`) and `gpu` (see [Services](#services)). Every probe has a time limit and gives empty values when it fails,
so the command still exits 0.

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
files are not deleted), and appends the end. So the once-a-second poll costs what it did.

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

