# What is tested and what is not

For users who want to know how far to trust the widget, and for contributors who want to run or extend the checks. The
automated tests need no desktop session and never touch your home folder, your Claude Code settings or your running
services. Everything that needs a real Plasma desktop is listed at the end, under "Not verified on a real desktop".

## Running the tests

```
python3 -m unittest discover tests     # the scripts in bin/, the installer, and the widget's QML (see below)
node --test tests/                     # the widget's pure logic
tests/bench_hook.sh                    # median run time of the hook, also in a session with 20 live subagents; it must stay under 20 ms
tests/bench_status.sh                  # median run time of `clawd-status sessions`: steady state, 5 sessions with 6 agents each, three sessions corrected, 63 child shells, a 120 KB command; and of `clawd-status usage` (nothing new, an answer added to 5 sessions, the first look at 50 MB, switched off)
/usr/lib/qt6/bin/qmllint package/contents/ui/*.qml     # the Qt 6 linter; plain `qmllint` may be Qt 5
```

The Python suites need `jq`. The QML suite needs Qt 6's `qmltestrunner` and the plasma5support QML module and is
skipped when they are missing. The number of tests changes with the version, so look at the summary line: it must say `OK`,
and nothing you expected to run may be skipped.

Every test runs on temporary folders (`HOME`, `CLAWD_STATE_DIR`, `CLAWD_CONFIG_DIR` and `CLAWD_KONSOLE_DIR` all point into
a temporary folder). `PATH` holds stand-ins for `systemctl`, `systemd-run`, `qdbus6`, `konsole`, `xdg-open`,
`nvidia-smi` and `notify-send` (`tests/fakebin*`), which log their arguments and start nothing, so no test can
start a real Konsole, stop a real service or raise a real window. The busy and status commands of the services are small
scripts the tests write into the temporary folder.

## What the automated tests cover

| Suite | What it checks |
|---|---|
| `tests/test_hook.py`, `tests/test_hook_notify.py` | `bin/clawd-hook`: every hook event (payload shapes in `tests/fixtures/`) to the session file, the state machine (subagents, open prompts, a Stop that waits for subagents), the account lookup, awkward input (bad JSON, odd ids, huge payloads, two hooks running at once), and the notifications: when one is sent, the rate limit, the text, that the hook never waits for it |
| `tests/test_hook_agents.py` | The record the hook keeps for each subagent (`agents` in the session file): what each event does to the record and to the lead (a start adds `brief`, a subagent's tool events change its record and leave the lead's activity and detail alone, a stop removes it, the lead's own events touch no record), a missing or unusable `agent_id`, an id that is not listed (not revived, not written into the lead's detail), the two-hour expiry and its renewal by the agent's own events, the cap of 64 and the size of a full file, a file of the previous hook healed without losing a subagent (and the previous hook reading ours: the old arrays are written beside the records; `tests/frozen/clawd-hook-b4170cd` is a frozen copy of that hook, run on files of this one and this one on its files, through a tool event, a stop and a pending Stop), damaged records, a compaction keeping the records and a new session clearing them, a subagent's PermissionRequest, PermissionDenied and notifications with a sibling working on, `stop_pending` and the text `waiting on N subagents` with records, no history line for agent activity, hostile text (line breaks, U+2028, control characters, markup, 3,000 characters, NUL) in `agent_id`, `agent_type`, the tool and its input, 30 overlapping events for 6 agents leaving whole consistent records, exactly one `jq` run for every event with 20 agents listed, silence, and garbage on stdin leaving the file and the history alone |
| `tests/test_hook_history.py` | The hook's history lines: one only on a change of state (and none for tool calls, subagent events, an idle prompt on a finished session, a compaction), the fields and that they hold nothing the session file does not (no path, no session id), `prev_detail`, an `ended` line for SessionEnd (and none for a session the hook never saw), a resumed session continuing its file, one-line details of at most 80 characters, mode 0600 in a folder of 0700, garbage and hostile ids appending and creating nothing, a history folder that cannot be made not stopping the session file, the `no-history` switch, overlapping hooks appending whole lines with no state twice in a row, one `jq` call per run and no other program for the append, a very long or line-broken folder name cut to one line of 80 characters in the history (the session file keeps its own), and that every recorded payload still leaves the hook silent |
| `tests/test_status.py` | `bin/clawd-status`: sort order and stations of sessions, the 10-minute `idle` rule, pruning of dead sessions and stale lock files, what `sessions` starts (only `jq` in the steady state), the process-tree overlay (below), and `services`: the entries of `services.json` in order (invalid, repeated and ninth entries ignored), which units run, busy counts for every kind of output (an integer, garbage, a failing or hanging command), status lines (extra lines, control characters, HTML, 500 characters), labels and start reasons, the status cache (hit, expiry, a changed command, a failed run, damaged files, the cap, the busy count never cached), a service with only a url and a status command, that the commands of all the services run at the same time and are cut off, the GPU reading, and a missing or broken file |
| `tests/test_hook_usage.py` | (Class `EveryString`: 100 KB in `cwd`, the tool name and each argument, every message, the error, agent ids and types, and the other fields of every kind of event: no time lost, a small file, the session still listed by `clawd-status sessions`.) What the hook copies for `clawd-status usage` (`usage` in the session file), and that values that are too big or of the wrong kind (a 100 KB model or path, a window of every wrong kind, a previous `usage` of every wrong type) are not recorded and never stop or slow the hook or make the file too big to read: the transcript's path, the model and the window from a lead's tool event, Stop and the rest; kept by an event that has none (a prompt, a start); a subagent's event changing neither; a new model bringing its own window or none; odd values (numbers, lists, nothing) never stopping the file being written; the one key being all the file gains; that no text of a payload (a prompt, an answer, a tool result) reaches the session file or the history; the `no-usage` switch (no key, and gone from the file at the next event; history untouched) |
| `tests/test_status_usage.py` (helpers in `tests/usage_helpers.py`) | `clawd-status usage` on invented transcripts: context and totals (a response written as 1 to 14 lines counted once, the same id apart, synthetic and empty responses, a subagent's lines in the lead's file, numbers that are not numbers, responses missing a part), compaction (context unknown until the next answer, two in a row, one and the answer after it in one look), models and limits (the last answer's model, each model's tokens priced apart, the hook's window only for the model that answered, a bracket suffix, the user's limit as a fallback, a window that is not a sensible number, a model name that is cut and plain), the incremental read (a look that reads only what was appended: proved by damaging what was read; a response split over two looks; a line still being written; a file replaced, shortened, or emptied and written again under its inode; looks at every stage adding up to one look at the end; the budget in steps; a line longer than the budget read whole, to its newline, and one still being written waited for), damage (non-JSON, binary, invalid UTF-8, JSON that is not an object, empty files, a damaged cache or session file), unreadable transcripts (missing, mode 0, a link, a folder, a pipe, `..`, a line break, a relative or too long path, a dead or reused pid, a session with no `usage`), odd folder names (spaces, `[`, `]`, `*`, `$`, quotes, backticks, accents), privacy (a marker planted in every kind of text, and in ids and model names with `$(...)`, line breaks, 500 characters and after the 64th, must be in no answer, cache or stderr; the arguments and environment of every program of a look are sampled while it reads 60 MB; the cache holds only numbers, names and one id), the off switch (no program started and no file opened: every program a look could use is replaced by a stand-in that logs and fails, and a pipe stands where a file would be read; the cache deleted by `usage` and by `sessions`, links left alone), the cache (modes, name checks, links, expiry after a day, unknown files and young temporary files left alone), subagents (added to the total, not to the context; read incrementally; a new file found; other files in the folder, links and folders left alone; the cap), prices (the arithmetic, the currency, a missing price or model, wrong kinds, a damaged, huge or non-plain table, the sum over sessions with how many were priced) and the shipped example (valid, invented names only), accounts (totals, colours and labels made safe, ended sessions counted until they expire), four looks at once leaving a whole cache, usage errors, and that `sessions` neither carries the `usage` key nor changes its keys |
| `tests/test_status_agents.py` | The `agents` of `clawd-status sessions` and what depends on them: the mapping of a record (exact keys, order, the cap of 64, activities that are not one of the six, texts cleaned to one line and capped, who is `waiting`, `since` for damaged values), sessions without records (the previous hook's) and lists of every wrong shape, the meeting-room rule of `station` for every state and activity (only while an agent is `brief`), the hook and the script together, the overlay rules with records (an approved prompt of a subagent clears its `waiting`, `interrupted` and `stale` with subagents) and that a poll of 5 sessions with 6 agents each starts only `jq` |
| `tests/test_status_history.py` | `clawd-status history` (classes `Shape`, `Segments`, `Window`, `OneSession`, `Ended`, `Pruning`, `Trimming`, `Malformed`, `TurnedOff`, `TheStartsAreCheap`, `DiedWithoutAnEnd`, `TheEndIsWrittenOnce`, `FutureLines`, `EmptyFiles`, `StaleTemporaries`, `WithTheHook`): the document's shape, the timeline of a live session (segment details, the open segment, totals, merging of the oldest segments past the cap, a clock that went back, a resumed session showing only its newest life), `--since` and the 24 h window, one session id (and that it writes nothing), the ended list (order, the window, final state, totals, the cap of 50), clean-up (ended files deleted after 24 h, a file with no session ended with `lost`, junk and links left alone, files trimmed to 500 lines under the session's lock), damaged lines and unreadable files, the `no-history` switch, usage errors, which programs it starts, `sessions` writing the end of a session whose process died (once, never without a history file or with the history off), and the hook and the script together |
| `tests/test_actions.py` | `bin/clawd-go` (the D-Bus calls, the KWin script it writes, every refusal) and `bin/clawd-service` (open, start and stop of the services of `services.json` with their exit codes; the confirmation answers `busy <n>`, `busy unknown` and `running <id>`; that only a unit matching the entry's own pattern is stopped; the exact command line Start runs; an unknown, invalid or ninth id; an address from a `url_command` (first line only, fallback to the `url`, every kind of untrusted output); a `services.json` with awkward characters in it, or none at all) |
| `tests/test_launch.py`, `tests/test_new_session.py` | `bin/clawd-launch` (the exact `systemd-run` arguments, arguments passed through intact, the caller's folder and umask kept, the fallback without `systemd-run`) and `bin/clawd-new-session` (lists only `Claude · ` profiles, opens only a listed one) |
| `tests/test_settings_merge.py` | `tools/settings_merge.py`, `install.sh` and `uninstall.sh`: the hook is added beside other hooks, nothing else in `settings.json` changes, a second run changes nothing, backups are made, links are kept, and `services.json` and `accounts.json` are written only when absent |
| `tests/test_widget_qml.py` | Stages a copy of the widget with fake scripts and runs `tests/qml/tst_*.qml` under `qmltestrunner` on the offscreen platform, with the real `Backend.qml` and `Popup.qml` and real clicks (QtTest `mouseClick`): rows follow the data (a poll never rebuilds a row or takes its keyboard focus; with no services there is no section), the buttons run the right commands, an exit 4 shows the confirmation bar and Cancel declines, Escape declines, the bar goes away when its facts no longer hold, a command that never answers is given up on after 150 s, the poll intervals, the GPU line, the New session menu |
| `tests/qml/tst_history.qml` (run by the same test) | The history in the popup, on the real `Backend.qml` and `Popup.qml` with a fake `clawd-status history`: when it is asked for (on opening, every interval while open, only on opening in Quiet mode, never while closed, never by the sessions poll), the strip of an opened row (whole pixels, the state colours, the caption, the tooltip as plain text, the same row height before and after the answer), the three-second wait, the history switched off or failing, the room for it made (or not made) before the first answer so that nothing jumps, the history switched on while the popup is open read at once (and not read when it is closed), a history poll that never answers dropped after the timeout and asked again as a new process (as are the sessions and services polls, tested in `tst_services.qml` with hanging fakes; the retry has a text of its own and the next poll is plain again), the Recently finished line (closed by default, four rows then a scroll, rows updated in place, the Services section not moving while it is closed) and the note after a long absence (10 minutes exactly is not long, one second more is) |
| `tests/qml/tst_usage.qml` (run by the same test) | Tokens and context in the popup, on the real `Backend.qml` and `Popup.qml` with a fake `clawd-status usage`: when it is asked (on opening, every interval while open, only on opening in Quiet mode, never while closed, never by the sessions poll), an answer that says it is off stopping the timer and the next opening asking again, failed polls (one keeps what was known, three forget it, answers that are not documents), a poll that never answers dropped and asked again as a new process, the meter's texts and colours at the levels, its tooltip (shown on hover, plain text, an estimate only with a price table), the opened row's split line, the totals in the accounts' colours (a label that looks like markup shown as it is), a session that is not in the list costing nothing, the rows keeping their height, the sessions poll's `usage` flag known (and acted on) before any answer, and the first numbers moving nothing (the meters' column and the totals line's height are reserved while usage is on, and go with it) |
| `tests/qml/tst_layout.qml` (run by the same test) | The popup's layout, measured on what is drawn: no station label overlaps another or a ceiling lamp, in every office style, at the system font and at each of Noto Sans, DejaVu Sans, Liberation Sans and Cantarell that is installed; no Clawd's name tag covers a label or another tag in the normal and stress scenes of every style; a tag is a chip and a text inside the room its Clawd leaves; the subagents' tags are chips alone in a crowd; the agent lines of an opened row (under the timeline, above the buttons, `needs you`, `and N more`, the row's height with and without them); the strings of an agent are plain text everywhere; the tooltip of a subagent; a click on a subagent opens its session; the `+N` badge; a finished subagent walking to the door and going (at once when the popup is closed); no timer running in the office while the popup is closed; a closed popup places nothing and an opening places everything at once, with no walk; an `agents` list with a `null` in it, or ten thousand of them, leaving the office alive; leaving Clawds going each at its own time under steady churn and at most twelve at once; the agent count at one x in every row; a name of 12 letters beside its chip in every style; a Clawd changing floor in Two floors going by the lift (sampled through the trip); the header's summary is never cut, even with all five states and the GPU line, and neither is the note "while you were away"; the timeline of an opened row is inside the row's padding, on whole pixels and above the buttons; the Recently finished line is always one height and its rows share the session list's columns; every button is the same height and shape; session rows and Services rows share their columns; the office's art stays on whole pixels |
| `tests/history.test.mjs` | `history.mjs`: durations and times, cleaning the segments of an untrusted document, the strip's widths (whole pixels, adding up to the width in 300 random layouts, the three-second wait kept visible), the tooltip and the line under the strip, the Recently finished rows and their texts, and the "while you were away" counts and when the note is due |
| `tests/usage.test.mjs` | `usage.mjs`: `124k`, `1.8M`, `2G` and the carries between them (999.5k is 1M), what is not a count, the percentage and `<1%`, the colour of the meter at 80, 81, 95 and 96 (whole percent, from the theme), the bar's fill, the row's text with and without a window, the tooltips (with and without an estimate, a window, subagents, a transcript still being read), the split line, estimates (`≈ $1.20`, `< $0.01`, the currency), the accounts' segments (the estimate only when every session has one, what ended today in the tip, colours and labels made safe), and documents of every wrong shape |
| `tests/format.test.mjs`, `tests/services.test.mjs`, `tests/theme.test.mjs` | The helpers in `format.mjs` (quoting for `/bin/sh`, ages, the header summary, state names and colours) and `services.mjs` (row texts and buttons for every service state, the GPU line, the poll plan, the `clawd-service` command line, what each exit code means, when a question goes stale), and `theme.mjs` (the shared colours, sizes, columns and tooltip delays, and the contrast of every text colour on every surface it is drawn on), and the notes in front of a corrected or stale session's detail line (`stateNote`, `detailLine`) |
| `tests/office.test.mjs` | `office.mjs`: every lead station's position in the classic style, stacking order, tag mode, a cap of 40 figures with the rest counted, crowds (no two Clawds on one spot, every Clawd inside the scene, at least a third of each Clawd's sprite and of its click box stays uncovered, 300 seeded random mixes), that a second Clawd's tag keeps off a label, the time `place()` takes for 40 figures, the sky for every minute of the day, and the sky of a ribbon window |
| `tests/qml/tst_styles.qml` (combined) | One row with agents AND numbers, opened, in every style at the natural, 1080p and 768p sizes: the header's parts side by side with none over another and the detail at least 180 px, then the timeline, the token split, the agent lines and the buttons one under the other inside the row, and the buttons inside what the list shows |
| `tests/office_round2.test.mjs` | The guarantee at zoom 1, 0.75 and 0.5 on the real click box of each zoom, in every style (stress, 40 at one station, the door, three times the capacity, seeded mixes); that no asking subagent is counted while another subagent is drawn (N asking against M others, the saturated door, the eviction); the work bounds (`placeStats()`) and the cap on the sessions considered (`capSessions`) |
| `tests/figures.test.mjs` | `figures.mjs`: an agent's untrusted strings cut and cleaned, 64 agents at most, unique ids, the fallback for a script with only a `subagents` count, session letters (lowest free, kept, given back, past Z), subagent numbers (kept while the agent lives, per session, reset when none is left), the briefing rule for the lead, where each activity goes, a hostile id such as `__proto__` |
| `tests/styles.test.mjs` | `styles.mjs`, for each of the four styles: the data is complete (size on the grid, the picture exists, windows, lamps, labels and the door inside the scene, a zone for every station and kind, places on the floor), every zone holds its declared capacity at its own places and keeps the third-uncovered guarantee, a full house, the normal scene (4 sessions, 9 subagents) and the stress scene (6, 24), exactly 40 figures and more than 40, 150 seeded random mixes, and that no Clawd's box covers a station label |
| `tests/compact.test.mjs` | `compact.mjs`: the order in which the popup gives things up (a short list and folded Services, then 0.75, then 0.5), the room for an opened row, the width limit, a popup with no services, a small screen where nothing has room for an opened row, and that every style ends up fitting 1920 x 1080 and 1366 x 768 |
| `tests/test_office_art.py` | `tools/office_art`: the pictures in `package/contents/images/office-*.svg` are what `build.py` draws (same bytes, twice), they pass the drawing rules (whole cells on the 4 px grid, no gradient, only the room's planes as polygons; the validator catches each kind of mistake), what `styles.mjs` says of each room's size, windows and lamps is what the drawing has, and the generator redraws the shipped room pixel for pixel (needs `rsvg-convert` and Pillow) |
| `tests/qml/tst_styles.qml`, `tests/qml/tst_office.qml` (run by the same test) | The Office style button and menu (names, the style in use marked, keyboard: Space, Up and Down, Enter, Escape, a click outside), that a choice reaches the configuration property and the office is drawn in that style at once and without a walk, the popup's size for each style, a value the widget does not know being the default, a popup never narrower than the header needs, with a smaller office centred on a band; the zoom never following what the popup holds (a row, the Recently finished list, Services, the number of sessions); the Recently finished list showing two rows in compact mode; the tags and labels at a zoom below 1 being text at their own size; the keyboard focus returning to the style button when its menu closes; compact mode at 1920 x 1080 and at 1366 x 768 in every style (the popup fits with a row open too, the list is three rows, the Services line is folded, says what runs and opens on a click, folds when the popup closes and opens for a question), the office scaled only when it has to be; and, on the real `Backend.qml` with the fake `clawd-status`, that the `agents` of a session become Clawds and list lines, that a script without `agents` puts its subagents at the meeting table, and that session letters stay with their session and are given back |
| `tests/sprite.test.mjs` | `sprite.mjs` against the design reference's own sprite code (`docs/reference/Clawd.dc.html`), pose by pose and tick by tick |

`tools/extract_office_svg.py` is not a test, but it validates the original office drawing (grid size, the window's sky block,
nothing else touching the window opening) and writes the same bytes on every run; `tools/office_art/build.py --check` does the
same for the other three rooms.

The QML suite has a guard for something Qt does quietly: a broken binding or a failed callback prints a warning and the
run still exits 0, so the suite fails on any line that names the widget's files, `Binding loop`, `Unable to assign` or a
`QWARN`.

## What was checked by hand, and how to repeat it

- **The popup renders.** `python3 tools/make_screenshots.py` renders the real QML offscreen with invented data and writes
  the pictures in `docs/images/`. Look at them after a change to the widget. The history pictures (`history.png`, the
  fourth strip of `header.png`, the collapsed line and the opened row in `popup.png`) were looked at after each change: the
  strip, its caption, the three-second wait as a thin orange tick, the list's columns and its scroll bar.
- **The history on real sessions was not recorded for long.** The hook and `clawd-status history` ran together on throwaway
  state folders (`tests/test_status_history.py`, `WithTheHook`) and the benches show the cost: the hook takes about 12.5 ms
  whether or not it appends a line, `clawd-status sessions` about 10 ms as before, and `clawd-status history` about 50 ms for ten
  files of 200 lines (it runs when the popup opens and every 15 s, not every second).
- **What the records of subagents cost.** Measured on the development machine, the old and the new script one after the other
  (medians of 50 and 30 runs): the hook 13.0 ms before and 14.8 ms after for an event of a session with no subagent (the
  bigger `jq` program is about 1.2 ms of that: `jq` compiles it on every run), and 12.9 before (a session with 20 subagents
  listed by id) and 15.4 ms after with 20 records, for a tool event of one of them; `clawd-status sessions` 12.9 to 13.3 ms
  before and 13.4 after in the steady state, 19.8 before and 21 to 22 ms after for the three corrected sessions, and 16 to
  18 ms for 5 sessions with 6 agents each (about a tenth of a millisecond for each record: its texts are cleaned again).
  The machine was busier at the end than at the start of the work, so only the pairs are comparable.
- **The office styles render.** `python3 tools/make_screenshots.py styles compact` renders each style under the normal and the
  stress load, and the popup at 1920 x 1080. Each picture was looked at, at its size and enlarged on the busiest rows: the
  chips and tags, the rings, overlapping Clawds under stress, the labels, the windows' skies (by day), the walk to the door in
  `office.gif`. The stress pictures are crowded on purpose: in Classic and in the wing of Wide the Clawds overlap by up to two
  thirds, and each can still be read and clicked.
- **What `place()` costs.** Timed in node (`CLAWD_TIMINGS=1 node --test tests/office.test.mjs`) and, because the widget runs it in
  Qt's JavaScript engine, in a small offscreen QML file that imports `office.mjs` and times it in `Date.now()` ticks. The worst
  crowds (40 leads at one station or at the door, one lead with 39 subagents at one station, eight leads with four briefed
  subagents each, three leads with twelve subagents that all ask) took at most 2 ms in node and 13 ms in the QML engine, in all four
  styles at zoom 1 (before the work budget and the cheaper overlap test: up to 600 ms in the QML engine); at zoom 0.5, where the tag strip is
  taller, the worst is 17 ms (Classic, 40 leads at one station). With the popup closed it takes none.
- **`qmllint`** is clean (command above, apart from the `paths.js` that `install.sh` writes).
- **Tokens and context: where the numbers are, measured on Claude Code 2.1.353.** Headless runs (`claude -p --model <a small model>` with a logging
  hook in a scratch settings file, `--setting-sources project`, `--no-session-persistence`, a few cents) captured the payloads of
  every event: only `transcript_path` is in all of them; `model`, `effort` and `context_window` (with `context_window_size` and nothing else) are in
  the tool events, Stop and SubagentStop; PreCompact has `trigger` and `custom_instructions` and no window. No payload carries the tokens in
  use, which is why the transcript is read. `--no-session-persistence` leaves no transcript, so its shape was learned from one real session
  (73 MB, 21 compactions, 3,444 assistant lines of 1,591 answers, 52 subagent transcripts of 162 MB) with `jq` printing only structure and
  numbers: one line for each content block of an answer, all with the same `message.usage` (1 to 14 lines per answer, never apart); a
  `compact_boundary` system line for each compaction; subagent files with the same line shape and `isSidechain` true, and none of a
  subagent's answers in the lead's file. The reader was run on that one session (its cache in a scratch folder) and the totals of
  all 52 subagent transcripts agreed to the token with a separate `jq` sum (36,592,788 new tokens, 9,148 input among them), the lead's
  with the per-model sums, and the context was unknown, as it must be for a file that ends in a compaction. Nothing of its text was
  printed or copied; the tests use invented transcripts only. First look at that session (73 MB and 162 MB): 0.9 s; the next one, with 52 subagent files to compare: 38 ms.
- **What the usage code costs** (the old and the new script one after the other, medians of 300 interleaved runs): the hook gains 0.4 to 0.9 ms of
  14 (3 to 6 %; interleaved runs of 300 by the author gave 0.3 to 0.6, a review's measurements 0.4 to 0.9; `jq` compiles the program on every run, so every added filter costs,
  and a first version without length checks cost only 0.2 ms but let a 100 KB `model` make the hook 1.7 s slow); `clawd-status sessions` is unchanged (12.1 and 12.0 ms in the steady state); `clawd-status history` is unchanged (the usage code is
  below the history's in the file, so a history look never parses it). `clawd-status usage`: 20 ms with nothing new, 60 ms with an answer added to each of 5 sessions,
  0.1 s for the first look at a 50 MB transcript that is 5 % answers, 0.3 s at 38 %, and 1.5 s for each 256 MiB of the dense shape (a 940 MB file was read
  in four looks; the default budget is now 128 MiB a look).
- **`qmllint`** is clean (command above).
- **A program started from the widget is out of plasmashell's cgroup.** `bin/clawd-launch sleep 30` was run for real:
  `cat /proc/<pid>/cgroup` named a `.scope` under `app.slice`, the process was its own session leader, and `kill` by its pid
  ended it. To check it with a real Konsole, Code or Dolphin, start one from the widget (New session, a service's Start, a
  row's Open in Code) and run `cat /proc/$(pgrep -n -x konsole)/cgroup` (or `-x code`, `-x dolphin`). The line must name a
  `.scope` under `app.slice` and must not name `plasma-plasmashell.service`. To see the point of it,
  `systemctl --user restart plasma-plasmashell`: the new session stays open.
- **Subagent events carry an `agent_id`**, the basis of the hook's `waiting_agent` and of its records of subagents. Headless
  runs with `claude -p` and a logging hook showed that a subagent's `PreToolUse`, `PostToolUse` and `PermissionRequest` carry
  `agent_id` and `agent_type` and the lead's tool events do not. The captured payloads are `tests/fixtures/*_subagent.json`.
  For the records the payloads were captured again with Claude Code 2.1.353 (`claude -p --model <a small model>` with a logging hook
  in a scratch settings file and `--setting-sources project`, one subagent that read a file and ran `echo hi`): SubagentStart
  carries `agent_id` and `agent_type` (besides the session fields); SubagentStop carries those two and `agent_transcript_path`,
  `last_assistant_message`, `stop_hook_active` and the usual fields; the subagent's `PreToolUse` and `PostToolUse` carry both,
  the lead's carry neither (the lead's PreToolUse of the Agent tool has `description` and `prompt` as its input). The run
  also showed the Agent tool returning at once (its PostToolUse came right after SubagentStart, and the lead's Stop before the
  subagent's first tool), the case the hook's pending Stop is for. The fixtures are scrubbed (placeholder paths and ids, no
  prompt text).
- **The overlay on a real Claude Code (2.1.353), end to end.** `claude -p` runs in a scratch folder, with only a scratch settings file
  (`--setting-sources project --settings <json>`), this repo's `bin/clawd-hook` and a scratch `CLAWD_STATE_DIR`, so the real state
  folder, the real settings and the desktop were not involved. A permission prompt cannot be clicked there, so a permission-prompt
  MCP tool (`--permission-prompt-tool`) answers it after 8 s; Claude Code fires PermissionRequest for it as for a dialog, and runs the
  approved tool afterwards in the same way. `bin/clawd-status sessions` was polled every 0.25 s beside it:
  - a Bash command asking permission: `waiting` (the hook's) for the 8 s of the prompt, then, 0.5 s after the approval, `working`
    with `state_source: inferred` and the detail `Running Bash: ...` for the 14 s the command ran, then the hook's own `working`
    (its PostToolUse), then the session ended with the process;
  - a Bash command (`sleep 300`, no prompt) interrupted 4 s in with the SDK's `interrupt` request: `working` from the hook until
    the hook's last event was 60 s old, then `idle` with `inferred: interrupted`, and the session ended with the process;
  - a Bash command of 80 s that was not interrupted: `working` from the hook throughout, with no `inferred` and no `stale` at the
    60 s mark or after.
  The same runs showed the process tree the rules rest on (INTERNALS): the Bash tool's shell as a direct child, with zsh and with
  bash (`SHELL=/bin/bash`); the `eval '<command>'` form; nothing started by a Write; hooks as short-lived children; and no event of
  any kind after an interrupt.
- **The widget runs inside `plasmawindowed` and polls.** With the package installed under another id in a scratch
  `XDG_DATA_HOME` and run with `QT_QPA_PLATFORM=offscreen`, the first commands started within a fraction of a second, then
  sessions were polled every second and `services --gpu` every 5 seconds while the popup was open.
- **The popup under Plasma's own components.** An early version of the popup (before the Services section) was opened with
  `plasmawindowed local.clawdpanel` on a live desktop and screenshotted: the header, the office with three Clawds at their
  stations in their accounts' scarf colours, and the three session rows, as designed. A later attempt in a session with no
  screen painted only the first frame, so the later versions were checked offscreen.
- **Idle cost.** With the popup closed, plasmashell's CPU use over a minute was no higher with the widget in the panel than
  without it (about 0.1 % of one core in both cases). The panel auto-hid during that run and the sessions were all
  `working`, so it was not the quietest possible case.

## plasmashell caches the QML it has loaded

After the first load, a changed QML file did not take effect when the package was upgraded
(`kpackagetool6 -t Plasma/Applet --upgrade package`) and the widget was removed and added again: plasmashell keeps running
the QML it loaded when the widget was first added until it is restarted (`systemctl --user restart plasma-plasmashell`, or
log out and in). The scripts in `bin/` are not cached: the widget runs them by their path, so a change to one of them is
live at once.

This also makes "no QML errors in the journal" weak evidence: plasmashell writes little about a widget that works, and
nothing showed that it would log a QML warning from this one. The offscreen runs and `plasmawindowed` (which loads the
files fresh each time) printed none.

## Not verified on a real desktop

These were not checked, because they need a real panel, a real prompt or a real program, and starting those from a test
would act on a real desktop. Please look at them, and report what you see.

- **The popup opened from the panel icon:** Plasma's own popup frame around the card (852 to 1312 px wide, by style), its
  position, and that its height follows the content, and a change of size when another office style is picked. The same
  content was checked in a plain window only.
- **Compact mode on a real screen:** the room the popup is given comes from `Plasmoid.availableScreenRect` (or, where that is
  not there, the screen's `desktopAvailableWidth` and `desktopAvailableHeight`) read in `main.qml`; the 40 px for Plasma's popup
  frame is a guess. The tests set the room by hand (1920 x 1080 less a 44 px panel, and 1366 x 768 less one). Not seen: that
  Plasma gives the widget the screen it is on, that a panel on the side or at the top is subtracted, and that the popup then
  sits inside the screen. The office at 0.75 and 0.5 is scaled, not redrawn; its tags, labels and badge are text at their own size on top (checked offscreen at 1366 x 768 in every style, by pictures and by the layout tests), and how that text is rasterised under Plasma's own font settings and scale factor was not seen.
- **A change of office style under Plasma:** that the popup's frame follows the new width and height at once. The widget gives
  Plasma a new preferred size; whether the dialog resizes in place or needs a second open was not seen.
- **The agents of a real session.** `clawd-hook` and `clawd-status` are changed by someone else for the `agents` list; the
  widget was tested against that contract with a fake script (`tests/qml/tst_office.qml`) and with invented sessions, never with a
  real Claude Code run that starts subagents. How often an agent's activity changes in a real run, and what the walks look
  like then, was not seen.
- **Two floors' lift:** a Clawd that changes floor walks to the lift, rides it (a straight move in the shaft) and walks out, by
  an animation Office.qml drives itself (`tst_layout.qml` samples a Clawd's place every 50 ms through such a trip, up and down,
  and checks that it is on a floor or in the shaft every time). The walk was measured offscreen, not watched on a desktop.
- **The panel icon itself:** its size (`floor(height / 16)` whole pixels of the panel's height), the hover and open
  highlight, the badge. It was only rendered offscreen, at 44 and 60 px panel heights.
- **The panel showing itself on a permission prompt** and hiding again after the session moves on
  (`Plasmoid.status = NeedsAttentionStatus` while a session waits). This needs a real prompt and an auto-hiding panel.
- **Go to session on a real window:** a click on a Clawd or on Go to session taking you to the Konsole tab and raising its
  window. The QML side and `clawd-go`'s D-Bus calls and failure lines are tested against fakes; the success path would have
  raised real windows, so it was not run. The same goes for the KWin script that raises the window, and for several Konsole
  windows (it may raise the wrong one).
- **Real notifications:** the tests use a fake `notify-send`. How a notification looks, and its "Go to session" action, on a
  real desktop were not part of these checks.
- **Open in Code and Open folder** really starting Code and Dolphin (through `bin/clawd-launch`).
- **New session opening a real Konsole.** Not run: it would start a Claude session. Also not verified:
  `konsole --new-tab --profile "<file name without .profile>"` opens a tab in a running Konsole only when Konsole's "Run all
  Konsole windows in a single process" option is on (it is off by default: then it opens a window), and that a Konsole
  started through `bin/clawd-launch` is out of plasmashell's cgroup (the check is above).
- **Stop and Start of a real service** through the widget, end to end (the services in the tests and in the pictures are
  invented, run against stand-in `systemctl` and `konsole`), and the `busy unknown` question with a real busy command that
  hangs; it is covered by the fake-backed tests only.
- **A subagent's tooltip and the tooltip of the `+N` badge** are the same kind of `ToolTip`; the same is true of them.
- **The Clawd's tooltip** is a standalone `ToolTip` with a plain `Text` in it; its look under Plasma's style (colours,
  background) was not seen on screen, only that it shows on hover offscreen and holds literal text.
- **Walking and the hover tooltip:** the animation was measured offscreen, not watched on a desktop.
- **The Quiet button in the real popup** (it writes or removes `~/.local/state/clawd-panel/quiet`): tested only against a
  scratch state folder.
- **Keyboard focus rings and the arrow keys in the New session menu** were tested by property (`activeFocus`), not seen.
- **The popup's height:** the confirmation bar's place is always there, so the popup is that much taller than it would be
  without it. Not seen in a real panel.
- **Fonts:** the pictures in `docs/images/` use Noto Sans. Under another font the labels in the office, which are placed by
  hand, may be a little wider or narrower than there.
- **The overlay in the terminal.** Not driven: a real permission dialog answered with the keyboard, and a real Esc (the interrupt
  was sent as the SDK's `interrupt` request, and the approval came from a permission-prompt tool). Not seen either: whether
  Claude Code fires `idle_prompt` about a minute after an Esc, which the hook turns into `done` and would make the `interrupted`
  rule redundant in that case (the hook ignores `idle_prompt` while a Stop waits for subagents, so those sessions are not helped);
  fish and other shells as the shell of the Bash tool (zsh and bash were); sessions in VS Code and in the Claude app (the same
  process tree is assumed); and how often the 10 minute `stale` note appears on a session that is working normally (a long
  file written in one tool call is silent for as long as it takes). **To look at it again after a Claude Code update:** start a
  session, ask it to run `sleep 300`, and in another terminal list the children of its process:
  `for c in $(cat /proc/<pid>/task/<pid>/children); do tr '\0' ' ' < /proc/$c/cmdline | cut -c1-300; echo; done`, where `<pid>` is
  the `pid` in `~/.local/state/clawd-panel/sessions/<session id>.json`. A child whose command line holds `eval '<your command>'`
  means the rules still apply; if the command is run some other way, the approved rule finds nothing (the prompt stays shown),
  and the interrupted rule must be looked at again, since it relies on a running command having *some* child.
- **The records of subagents in a real interactive session.** The captured payloads are from headless runs with one subagent. A
  real session with several subagents (and agent types other than `general-purpose`), the order of the events when many run at
  once, and a SubagentStart that is fired again for the same id (what the docs say an in-process teammate does) were not seen;
  the hook treats a repeated start as the start of that agent's record again. The widget does not read `agents` on this
  branch: it uses `station`, which `clawd-status` derives from them (what it does with `agents` itself is a later change's).
- **Interactive prompts of a subagent.** The `PermissionRequest` capture is from `claude -p`, where a prompt is denied at
  once. The order of events in a real interactive prompt, and whether `idle_prompt` fires while one is open, was not
  captured. The hook does not depend on either.
- **The timeline strip, the tooltip over a segment and the Recently finished list in the real popup.** They were rendered and
  measured offscreen (`docs/images/history.png`, `tests/qml/tst_history.qml`, `tests/qml/tst_layout.qml`). How the tooltip looks
  under Plasma's style, the pointer cursor and hover over a 3 px segment, and the scroll bar of the list were not seen on a
  desktop; a grab of the popup does not include tooltips, so no picture shows one.
- **"While you were away" on a real desktop:** the note's text and timing are tested with a fake clock and a fake
  `clawd-status`, and the header line was rendered offscreen. Opening the real popup from the panel after a real absence was
  not done.
- **The history of real Claude Code sessions over a long time:** its size (500 lines at about 200 bytes is 100 kB for a session
  that never ends), the trim of a file in use by a running hook, and a Claude Code that fires hook events in an order the
  fixtures do not show were not observed; the hook's state machine is the same one as before and only its output is new.
- **Tokens and context on a long real session.** The reader was run once on one real, finished session and on invented transcripts (a
  synthetic 940 MB one for the budget). Not seen: a live session being read while Claude Code appends to it every few seconds for hours
  (the half-written line and the response split over two looks are tested with invented files, in the same order the writer would
  produce them); a resumed session that Claude Code continues in a new file, or a `/clear` (a new session id, so a new cache, which is what the
  code assumes); Claude Code writing another shape of line than the one captured (the numbers would then be absent, never wrong: only lines with
  exactly `"type":"assistant"` and `usage` are counted); answers that Claude Code bills to another model inside one request (an advisor, say:
  `usage.iterations` entries that are not `message` are not counted); subagent transcripts found anywhere but in the folder beside the transcript
  (`<transcript minus .jsonl>/subagents/agent-<id>.jsonl`, where the payload's `agent_transcript_path` of a headless run and the real session put them; the hook does
  not record that path, so an event costs nothing more) would not be counted, and `agent_tokens` would say 0; a request that is made and not recorded as an answer (the model call that
  writes a compaction's summary: the cost-state line at the end of the real transcript, which Claude Code wrote itself, was higher than the answers
  summed, so some is not in the answers); the window's size when the 1M-context opt-out is used; Claude Code's own auto-compaction point, which may be
  lower than the window the percentage is of.
- **How the meter and the totals line look in the real popup:** rendered offscreen only (`docs/images/usage.png`); a tooltip is not in a grab, and the
  hover was tested with `mouseMove` in the offscreen QML test, not seen under Plasma's style.
- **Estimates against a bill.** An estimate is tokens times the prices the user wrote; it was checked as arithmetic only, against no invoice.
- **X11.** The widget was written and checked on Wayland.
- **Agent teams.** The office counts subagents only; the events of a real agent team were never captured (see
  [INTERNALS.md](INTERNALS.md)).
