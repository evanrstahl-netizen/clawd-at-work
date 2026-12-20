# Clawd panel

Clawd panel is a KDE Plasma 6 panel widget for Claude Code. Every session you have open becomes a small pixel-art Clawd
in an office, so you can see which session is working, which one needs you and which one has finished, and go to it with
one click.

![The popup in the Open plan office: six sessions and their subagents, at the door, in the meeting room, at the whiteboard, the library, the desks, the coffee machine and the couch; then the session list with one row opened and its agents listed, then the Services section](docs/images/popup.png)

![The office, animated: subagents walk from the meeting table to the library and the terminal as they get to work, and one that has finished leaves through the door](docs/images/office.gif)

This is an unofficial fan project. It is not affiliated with, endorsed by or supported by Anthropic. Claude, Claude Code
and the Clawd character belong to Anthropic. The code is under the MIT licence (see [LICENSE](LICENSE)).

## What you get

- **A panel icon:** one Clawd that shows the most urgent state of all your sessions, with a badge counting the sessions
  that wait for you.
- **An office popup:** each session is a Clawd with a scarf in its account's colour, and each of its subagents is a smaller
  Clawd of its own. They walk to a place that fits what they are doing: whiteboard, bookshelf, desks, terminal, window,
  meeting room, door, coffee machine or couch. Pick one of four offices: Open plan, the original room, Wide or Two floors.
- **A session list** under the office, with the state, a detail line and the age of each session. Open a row and press
  Go to session to jump to its terminal tab, or click the Clawd in the office. An opened row also shows the session's
  timeline: how long it worked, waited and sat finished.
- **A short history:** a "Recently finished" line under the list for the sessions that ended in the last 24 hours, and a
  note in the header, when you open the popup after being away, of what changed meanwhile. See "History".
- **Tokens and context:** a small meter in each session row (`62% ctx`, turning orange above 80 % and red above 95 %), the split of
  an opened row's tokens, and each account's total under the list (`Personal 3.1M · Work 870k`). It can be switched off. See
  "Tokens and context".
- **Desktop notifications** when a session needs you, hits an error, or finishes a long turn.
- **A Services section** with a row for each background program you list in a small config file (a render server, a model
  server, a docs preview, ...), with Open, Start and Stop buttons. Stop asks first when it could cost you work. With no
  services listed the section is not shown.
- **A New session menu** that opens a Konsole profile for a new Claude Code session.
- **A header** with the title, the New session menu, the Office style menu, a Keep open switch for the popup and a Quiet
  switch for GPU runs, and under them the summary of your sessions (`1 needs you · 3 working`) and a GPU line.

Claude Code tells the panel what it is doing through hooks. The panel reads no conversation text and makes no network
call at all. (Only a command you name in `services.json` as a busy or status command might make one.) The one place it opens
a transcript is for the token counts in it: see "Tokens and context", which says exactly what is read and how to turn it off.

More documents:

- [docs/ACCOUNTS.md](docs/ACCOUNTS.md): two Anthropic accounts, the scarf colours, Konsole profiles for a second account.
- [docs/INTERNALS.md](docs/INTERNALS.md): the reference: the session file, every event and what it does to the state, the
  details of Go to session, Services and the programs the widget starts.
- [docs/VERIFY.md](docs/VERIFY.md): what is tested and how to run it, what was checked by hand, and what was not
  verified on a real desktop.

## Requirements

- **KDE Plasma 6 on Wayland.** That is the setup the widget was written and checked on; X11 was not tested. It needs the
  QML module `org.kde.plasma.plasma5support`, which is part of Plasma 6.
- **Claude Code.** The panel learns about your sessions from its hooks.
- **Konsole,** for the parts that reach into a terminal: Go to session, notifications and New session. A session in
  another terminal still shows up in the office and the list, but Go to session has nowhere to go and it sends no
  notification. Sessions in VS Code and in the Claude app also show up; Go to session raises their window.
- **These tools on `PATH`:** `bash` 5, `jq`, `python3`, `flock`, `notify-send`, `kpackagetool6`, `qdbus6`, `systemctl`,
  `xdg-open`, `setsid`, `timeout`.
- **Optional:** `systemd-run` (so that programs the widget starts survive a restart of plasmashell), `nvidia-smi` (the GPU
  line), `code` and `dolphin` (the row buttons Open in Code and Open folder).

No `sudo` is needed for anything here.

## Install

Get the files, then run the installer from the folder:

```
git clone https://github.com/evanrstahl-netizen/clawd-at-work.git
cd clawd-at-work
./install.sh
```

It is safe to run again. It does five things:

1. Makes the state folder `~/.local/state/clawd-panel/sessions` (mode 0700) and the config folder
   `~/.config/clawd-panel`.
2. Writes `~/.config/clawd-panel/accounts.json` when there is none. See [docs/ACCOUNTS.md](docs/ACCOUNTS.md).
3. Writes `~/.config/clawd-panel/services.json` when there is none: a copy of `config/services.example.json`, whose
   launchers are examples. See "Services" below. An existing file is never touched.
4. Adds `bin/clawd-hook` to `~/.claude/settings.json` for the 13 events it listens to, beside the hooks that are already
   there. The settings file is copied to `backups/` in this folder first.
5. Installs the Plasma widget (`kpackagetool6`) and writes `package/contents/code/paths.js`, which holds the path of this
   folder's `bin/`.

Then add the widget to a panel: right-click the panel, choose Edit Mode, then Add Widgets, and pick "Clawd panel".
Sessions that start after the install report in. If a session that was already open does not appear, restart it. The
Services section needs one more step: edit `services.json` so that it names your own launchers.

The hook events are SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, PermissionRequest,
PermissionDenied, Notification, SubagentStart, SubagentStop, Stop, StopFailure and SessionEnd.

`./install.sh --config-dir DIR` registers the hook in another config folder's `settings.json`. When a second folder's
`settings.json` is a link to the main one it is not needed, because one install covers both. See
[docs/ACCOUNTS.md](docs/ACCOUNTS.md).

### After upgrading

plasmashell keeps the widget's QML that it has already loaded. After `./install.sh` upgrades the package, restart
plasmashell, or log out and in, before the new version shows:

```
systemctl --user restart plasma-plasmashell
```

A restart does not close the programs the widget started for you (a Claude session opened from New session, the terminals
of the services you started, Code and Dolphin). They run in scopes of their own.

### If you move the folder

The hook entries in `settings.json` hold the absolute path of `bin/clawd-hook`, and the widget holds the path of `bin/` in
`paths.js`. After a move both point at nothing, and no session reports any more. Re-run `./install.sh` from the new place.
It adds the new path but does not remove the old entries, so take those out too, from the new place:

```
python3 tools/settings_merge.py remove --settings ~/.claude/settings.json --hook /old/folder/bin/clawd-hook
```

`--hook` is the old absolute path. Add `--backup-dir` only if you want the copy of `settings.json` somewhere other than
`backups/`. Then restart plasmashell (see above): the running widget has loaded the old `paths.js` and keeps using it.

## Uninstall

```
./uninstall.sh
```

It removes the hook's entries from `settings.json` (every other hook stays; the file is copied to `backups/` first),
removes the widget and deletes `paths.js`. It leaves `accounts.json`, `services.json` and the state folder, which you can
delete by hand.

## Using it

### The panel icon

![The panel icon in six states: no sessions, ready, working, needs you with a badge, finished and error, enlarged](docs/images/panel-icon.png)

The icon in the panel is one Clawd. Its pose is the state of your most urgent session. The order, most urgent first, is:
needs you, error, working, finished, ready, idle. The picture is enlarged to twice its size. In a panel 44 pixels high the
Clawd is 48 by 32 pixels, and it grows in whole steps with the panel's height.

| Pose | When |
|---|---|
| Sleeping | No sessions, or only idle ones (a session that finished 10 minutes ago or more) |
| Ready | A session has just started and waits for its first prompt |
| Working | A session is working |
| Waving, with a badge | A session waits for you (the badge counts them) |
| Done, with a tick | A session finished its turn |
| Flat, with a cross | A session hit an error |

![The working and the waiting icon, animated](docs/images/panel-icon.gif)

Only the working and the waiting icon move. Hover over the icon to read a summary such as `1 needs you · 2 working`.
Click it to open the popup. While a session waits for you the widget sets its status to "needs attention", which is meant
to bring an auto-hiding panel into view. That was not checked on a real panel (see [docs/VERIFY.md](docs/VERIFY.md)).

### The office

![The office with one Clawd at each of the eleven places](docs/images/stations.png)

Each session is a Clawd. The scarf is its account's colour, and the tag under it is a chip (see "Subagents" below) and the
project's folder name (cut to 12 characters, and to the width of its Clawd). A Clawd stands where its session's state says:

| State of the session | Where its Clawd is |
|---|---|
| Thinking, between tools | At the whiteboard |
| Reading or searching (Read, Grep, Glob) | At the bookshelf (the library) |
| Writing or editing files | At the desks |
| Running a command (Bash, and any tool not listed here) | At the terminal |
| Searching or fetching on the web | At the window |
| Briefing subagents that have just started | In the meeting room, until each of them has used its first tool |
| Waiting for you: a permission or a question | At the door |
| Ready: a new session | On the floor near the door |
| Finished its turn | At the coffee machine, with a hop and a tick |
| Error | Flat on the floor, between the coffee machine and the couch |
| Idle: finished 10 minutes ago or more | Asleep on the couch |

When a session changes state its Clawd walks to the new place, which takes about a second and a half. Several Clawds at
one place stand side by side, or in a second row. A Clawd is drawn only where at least a third of it, and of its tag, stays
uncovered by the Clawds in front of it, so it can still be seen, hovered and clicked: when a place is so crowded that there is
no such spot left, the Clawd is not drawn and is counted in a `+N more` badge (see "Subagents" below), and the session list has
every session. Hover over a Clawd to read its detail line, for example `Edit · index.md`, and click it to go to that session.

**Subagents.** The detail line, and the place, of the session's own Clawd are the session's own: what a subagent runs
(`Bash · npm test`) is not shown as what the session is doing. The session goes to the meeting room when it starts subagents and
stays there until each of them has begun to work, then goes back to its own station, and while it waits for its subagents it
says `waiting on 2 subagents`. The hook keeps a record of each subagent (its type and what it is doing now); `clawd-status
sessions` works out the session's place from them (the meeting room only while a subagent is being briefed) and gives the
widget the session's `agents` ([docs/INTERNALS.md](docs/INTERNALS.md#subagents-and-open-prompts)), from which the office draws
a Clawd for each subagent (next).

The window shows the time of day on your computer: dawn from 05:30, day from 08:00, dusk from 17:00 and night from 20:00.

![The office window at dawn, day, dusk and night](docs/images/sky.png)

Clawd has seven poses:

![Clawd's seven poses: ready, working, waiting, briefing, done, error and sleeping](docs/images/poses.png)

Nothing moves while the popup is closed or Quiet mode is on. A Clawd that changed place in the meantime is simply there
when you open the popup.

#### Subagents

Every subagent is a Clawd of its own, smaller than the lead (2 or 3 pixels to a sprite cell, the lead's 3 or 4), in its
lead's scarf colour. It goes to the place of what it is doing, like a lead does: thinking, the whiteboard; reading, the
library; writing, the desks; a command, the terminal; the web, the window. One that has just started and has not used a
tool yet is being briefed and sits at the meeting-room table, and its lead stands in the meeting room, briefing, until the
last of its subagents has left it; then the lead goes back to the place of its own work. A subagent that asks for a permission
goes to the door and waves, next to its lead's tag. A subagent that finishes walks to the door and goes. (With the popup
closed or Quiet mode on it just goes.) The finished and idle places, the coffee machine and the couch, are for leads only.

Which Clawd belongs to which session is told by three cues. The scarf is the account. A **chip** in the name tag and a
**ring** on the floor under the feet are the session: the widget gives each session the first free letter (A, B, C ...) when
it first sees it, keeps it for as long as the session lives and gives it back when it ends, and a letter has one of six
accent colours (pink, mint, violet, lime, cyan, white; the seventh session gets G in the first colour again). A lead's tag is
its chip and its project's name. A subagent's tag is its chip and a short tag, `a1`, `a2` ... numbered in the order its session
started them, while the office holds up to 14 Clawds. Beyond that the tag is the chip alone, to keep the tags apart; hover
over the Clawd for the rest: `docs-site · a2 · explore — Read · README.md` (the project, the number, the type of agent and
what it does). Click a subagent to go to its session and open that row. The session list shows the same chip and a count
(`3 agents`) on each row, and an opened row lists its agents, one line each under the timeline: the tag in the session's
accent, the type, what it does, and `needs you` when it asks.

An office draws up to 40 Clawds. Leads come first, then the subagents that wait for you, then the rest; a Clawd that has no
spot left where a third of it stays uncovered is left out, a lead only when the leads alone fill the room. What is not drawn
is counted in a `+N more · see the list` badge near the door (hover over it for how many sessions and subagents), and the
session list always shows every session.

If your `clawd-status` does not report the agents of a session (an older script), a session's `subagents` count gives that
many subagents at the meeting table, tagged `a1`, `a2` ... so nothing is lost.

#### Office styles

The **Office style** button in the header opens a menu of four rooms, with the one in use marked. The choice is kept in the
widget's configuration (`officeStyle`), takes effect at once and puts every Clawd where it belongs in the new room, without
a walk. Use the keyboard too: Tab to the button, Space to open the menu, Up and Down, Enter, Escape.

![The Office style menu open under its button in the popup](docs/images/style-picker.png)

| Style | Size | What it is |
|---|---|---|
| **Open plan** (the default) | 1040 x 560 | One deep room, three depth rows. The stations are zones that leads and subagents share: the whiteboard, a library corner with two bookcases and a reading rug, a row of three terminals with a pad in front of each, the window, a desk island, and at the front the door lobby, the meeting room, the coffee corner and the couch. A subagent that reads stands in the same library as its lead. Room for about 30 subagents at work stations without crowding. |
| **Classic** | 820 x 400 | The original room, as it was before the styles. Subagents stand in the free floor between the two rows and at the meeting table. The smallest and the most crowded. |
| **Wide** | 1280 x 400 | The original room unchanged, a pillar, and a 460 px wing with a window, a library, a bank of terminals, two benches of laptops for the writers and a floor easel for thinking. Room for about 30 subagents at work stations (the wing's wall row fills first). |
| **Two floors** | 872 x 672 | The original room on the ground floor for the leads, the meeting room and the door; a low loft above it for the subagents (a window, three bookcases, a board, a bank of terminals, four benches of laptops), and a lift tower beside them: a Clawd that changes floor goes by the lift. Room for about 45 subagents at work stations (the loft's wall row fills first). |

Each picture is the office with 4 sessions and 9 subagents (the normal load), and again with 6 sessions and 24 subagents
(the stress load, where the subagents' tags are chips alone and the rows are as full as they get):

| | Normal load | Stress load |
|---|---|---|
| Open plan | ![Open plan, 4 sessions and 9 subagents](docs/images/office-open.png) | ![Open plan, 6 sessions and 24 subagents](docs/images/office-open-stress.png) |
| Classic | ![Classic, 4 sessions and 9 subagents](docs/images/office-classic.png) | ![Classic, 6 sessions and 24 subagents](docs/images/office-classic-stress.png) |
| Wide | ![Wide, 4 sessions and 9 subagents](docs/images/office-wide.png) | ![Wide, 6 sessions and 24 subagents](docs/images/office-wide-stress.png) |
| Two floors | ![Two floors, 4 sessions and 9 subagents](docs/images/office-floors.png) | ![Two floors, 6 sessions and 24 subagents](docs/images/office-floors-stress.png) |

Subagents walk to their places as they start to work (the animated picture at the top shows it in the default room), and a finished one walks to the door and goes.

#### Small screens: compact mode

The popup is as wide as its office plus 16 px of margin on each side (852 px for Classic, 1312 for Wide), and tall. When it
would not fit what your screen leaves (the screen less its panels), the popup goes compact, giving up as little as it can:

1. the session list shows three rows before it scrolls (not six), and the Services section folds into one line, `Services
   2 running · 1 stopped`, that opens when you click it and folds again when the popup closes;
2. if that is still too tall (or too wide), the office is drawn at 0.75 of its size;
3. and at 0.5 as a last resort. The pictures are scaled as a whole, nearest-neighbour, so they stay pixel art, but the text is
   not: the name tags (chips alone below full size), the station labels that fit (none at 0.5) and the `+N` badge are drawn at
   their own size on top of the scaled art. The popup is never narrower than 700 px, the least that holds the header and a
   usable detail column: a smaller office is centred on a band of that width.

How small the office is drawn depends on the screen and the room only, never on what the popup holds: opening a row, the
Recently finished list or the Services section does not change it (the lists scroll, and the popup keeps room for a row that is
opened). Measured with four sessions and three services and the tokens line (usage on), on a 1920 x 1080 screen with a 44 px
panel: Classic 852 x 777 and Wide 1312 x 777 stay at their size and only get the short list and the folded Services line; Open plan
(812 x 797) and Two floors (732 x 881) go to 0.75, because with the tokens line reserved neither has room for an opened row at full size;
their natural heights, with six rows and Services open, are 1168, 1008, 1008 and 1280. On a 1366 x 768 screen every room is drawn at
0.5, in a popup 732 px wide (Open plan 611 tall and Two floors 667, each with two rows in the list: the last resort; Classic 577 and
Wide 577); an opened row scrolls into view in the room that is left, its buttons showing. In a row, at the narrowest popup (700 px)
the columns are the project 150 (with its chip), the account 66, the detail 186 (what is left; 182 with the scroll bar showing), the agent count 56, the context
meter 64 and the state 72; wider popups give the detail the rest (Classic 302 px, Two floors 354, Open plan 522, Wide 762).

![The default style on a 1920 x 1080 screen: the office at 0.75, a short list and a folded Services line](docs/images/compact.png)
![Two floors on a 1920 x 1080 screen: the office at 0.75](docs/images/compact-floors.png)

On a 1366 x 768 screen, in each style (the office at 0.5 on its band; the tags are chips alone, the station labels are left out, the
`+N` badge and the text are at their own size):

| Open plan | Classic | Wide | Two floors |
|---|---|---|---|
| ![Open plan at 1366 x 768](docs/images/compact-768-open.png) | ![Classic at 1366 x 768](docs/images/compact-768-classic.png) | ![Wide at 1366 x 768](docs/images/compact-768-wide.png) | ![Two floors at 1366 x 768](docs/images/compact-768-floors.png) |

### The session list and Go to session

The list under the office has a row for each session: a dot in the state's colour, the project with the session's chip, the
account label in its colour, the detail line (and `3 agents` when the session has subagents), and the state with its age (`just now`, `42 s`, `5 m`, `2 h 5 m`, `3 d`). It shows six rows and
scrolls when there are more (three in compact mode). Sessions that need you come first, then errors, working, finished, ready and idle.

Three notes can stand in front of the detail line, which is then dimmed. They mean that what you see is not just what Claude
Code's hook reported:

- `inferred: approved`: you approved a Bash command and it is running, so the session shows as working, not waiting.
- `inferred: interrupted`: a Bash command stopped (Esc) and nothing else is running, so the session shows as idle.
- `no activity for 12 m`: the session says it is working but has sent no event for that long, and nothing of this turn runs.
  Its state is not changed, because Claude can write silently for minutes.

The timeline of an opened row records what the hook reported, so it can still show the prompt as waiting while the row says the
command runs. For the first two notes, the age in the row counts from when the evidence began (the first sight of the command, or the last
event before the silence), not from the hook's last change of state. How these are worked out, and what they cannot see,
is in [docs/INTERNALS.md](docs/INTERNALS.md#what-the-process-tree-adds).

Click a row to open it. It then shows three buttons:

- **Go to session** selects the session's tab in Konsole and brings that window to the front. In VS Code or the Claude app
  it brings their window to the front.
- **Open in Code** opens the session's folder in VS Code.
- **Open folder** opens it in Dolphin.

Clicking a Clawd in the office does the same as Go to session, and opens its row. If Go to session cannot find the
session, a red line under the header says why: `unknown session`, `tab closed`, `Konsole not running` and the like. With
several Konsole windows open it may raise the wrong one.

### Notifications

For a session in a Konsole tab, the hook sends a desktop notification (`notify-send`, app name "Claude Code") when:

- the session starts waiting for you (`docs-site needs you`),
- the session hits an error (`docs-site hit an error`), or
- a turn of 60 seconds or more finishes (`docs-site finished`). A short turn stays silent.

A session gets at most one notification per 10 seconds. The notification has a "Go to session" action, and `notify-send`
is given 10 minutes to be answered before it is stopped. For a session that needs you or hit an error, the text is the
detail line the list shows, so a notification can show the command a session wants to run. The finished notification says
how long the turn took. Sessions in VS Code or the Claude app send none.

### History

![The session list with the first row opened, showing its timeline, and under the list the Recently finished list opened](docs/images/history.png)

The hook also keeps a small history of every session, so that the popup can tell what happened and not only what is
happening. There are three places to see it:

- **A timeline in the opened row.** A thin strip of coloured segments, one for each stretch the session spent in one state,
  as wide as the stretch lasted: blue for working, orange for waiting for you, green for finished, red for an error, grey for
  ready. A short wait is never narrower than 3 pixels, so it is still there. Under it one line says how long the session
  worked and waited and, when it is finished, how long ago: `Working 46 m · waiting 3 m`. Point at a segment to see what it
  was: `Working 14:02–14:14 · Edit · index.md`. The strip covers the session's life, or the last 24 hours (`last 24 h` is
  then written at its right) for a session that is older.
- **Recently finished,** a line under the session list: `5 sessions ended in the last 24 h`. Click it to open one row for each
  session: project, account in its colour, how it ended (`Finished`, `Error`, or `Closed while working` for a session whose
  window was closed in the middle of something), when, and how long it lasted. It shows four rows and scrolls beyond that.
  Closed, it is one line of a fixed height, so the Services section under it does not move when a session ends. It is
  closed each time the popup is.
- **While you were away.** When you open the popup after it has been closed for more than 10 minutes, the second line of the
  header says for 15 seconds what changed meanwhile: `1 needs you · 2 finished · 1 ended since you last looked`. It counts
  sessions, not events: a session that finished three turns is one finished. Sessions that were already waiting when you
  left are not counted again. The time you last closed the popup is kept in the widget's memory, not in a file, so there is
  no note on the first opening after plasmashell starts.

The history is read when the popup opens and every 15 seconds while it is open, never while it is closed, and in Quiet mode
only when the popup opens. The ordinary session poll, once a second, does not read it; the one exception is that when it drops
a session whose process has gone, it writes that session's end into its history.

**What is stored.** Each session has one file, `~/.local/state/clawd-panel/history/<session_id>.jsonl` (mode 0600, in a
folder of mode 0700), with one line for each change of state, and one when a session starts or ends: the time, the state, the
activity, the detail line, the project (the last part of the folder, never the whole path) and the account label and colour.
These are the same kinds of fields the session file holds, but the session file only holds the present and the history keeps the
past details too: up to 500 changes for as long as the session lives, and for 24 hours after it ended. A session keeps its last
500 lines, and the files of sessions that ended more than 24 hours ago are deleted the next time the popup is opened. Nothing
leaves your computer.

**To turn it off,** create an empty file: `touch ~/.local/state/clawd-panel/no-history`. The hook then appends nothing, the
popup shows no timeline and no Recently finished line. `rm` the file to turn it on again. Switching it off does not make what was
recorded permanent: the popup still deletes the files that are past their 24 hours whenever it opens, it just adds nothing. To
delete everything at once: `rm -r ~/.local/state/clawd-panel/history`. The format, the command that
reads it and the details of the clean-up are in [docs/INTERNALS.md](docs/INTERNALS.md#history).

### Tokens and context

![The session list with a context meter in each row and each account's tokens under it, and the same list with the first row opened: its timeline, then how its tokens split](docs/images/usage.png)

Three things show how much of Claude Code's context a session has used and how many tokens it has used:

- **A meter in each row,** between the detail and the state: `62% ctx` over a thin bar, in the muted colour, in the waiting colour
  above 80 % and in the error colour above 95 %. Where Claude Code has not said how big the window is, it is only the size
  (`124k ctx`); right after a compaction, or before a session's first answer, there is no meter. Point at it for the numbers:
  `Context 124k of 200k (62%) · 1.8M tokens this session · model example-model-large`, and `≈ $1.20` at the end when you have a price
  table (below).
- **A line in the opened row,** under the timeline, that splits the session's tokens: `in 1.2M · out 84k · cache read 9.1M · cache write 310k`.
- **A line under the session list** with each account's total in the account's colour: `Tokens  Personal 3.1M · Work 870k`. Point at
  an account for its split and for what its sessions that ended in the last 24 hours used. It is not there when usage is off or nothing is known.

**What the numbers are.**

- *Context* is the size of what the session's last request sent, cached tokens included: the input, cache-read and cache-creation
  tokens of the last answer. It is not a running total, so it falls after a compaction. The window (the 200k above) is what Claude
  Code reports for the model, so the percentage is of the whole window; Claude Code may compact before it is full.
- *Tokens* are the input, output and cache-write tokens of every answer in the session, **its subagents' included** (the tooltip says how many
  came from them). Cache reads are in the opened row's split but not in this number: they read the same context again and are
  many times the rest. The number is read from the session's transcript file, so a session you resumed in a new file counts from
  that file's start, and a request that Claude Code makes without recording it as an answer in the transcript (the one that writes the summary of a compaction, for
  one) may not be in it.
- A line that says `so far` instead of `this session` means a very long transcript is still being read (a look reads about 128 MB at most: more only when a single line is longer than that, which is then read whole, and its end is where the look stops).

**What is read, and what never is.** The numbers are in each open session's *transcript*, the `.jsonl` file under `~/.claude/projects`
that also holds the whole conversation, and in the transcripts of its subagents (the folder beside it), so these are the files the
panel opens besides its own. The reading is `clawd-status usage`, a shell script that never holds any of it: it starts four programs
joined by pipes, `tail | head | grep | jq`, and reads back from the last one one short line of numbers. Transcript bytes also pass
through two helper pipelines that only answer a question about the file's end and send back one count: `tail | head | wc -l` (is the byte
before an offset a newline?) and `tail | head | tail -n 1 | wc -c` or `tail | head -n 1 | wc -c` (how long is the line that is not finished,
or is longer than the look's budget?).

- **Which lines are parsed, in memory.** `grep` lets through only the lines that contain the text `"type":"assistant"` or
  `"subtype":"compact_boundary"`: the answers, the compactions, and any other line that merely contains one of those two strings
  inside something else. Every other line (your prompts, tool results, attachments) is never parsed. `jq` parses each line that gets
  through completely, in its memory, **including the text, the thinking and the tool inputs of an answer**, holds it until the next
  line comes, and keeps from it only the fields below.
- **Which fields are kept.** From an answer: `message.id` (only if it is a plain id of up to 64 letters, digits, `_` and `-`),
  `message.model` (cut to 64 characters, any character that does not belong in a model name removed), `isSidechain`, and the four
  counts of `message.usage` (`input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`), each only
  when it is a number. From a compaction: only that there was one.
- **What is written to disk.** `~/.local/state/clawd-panel/usage/<session id>.json` (mode 0600 in a folder of 0700): how far each
  transcript was read and its inode, the totals for each model, the size of the last answer, the model names, the id of the last answer
  of each file, and the account's label and colour. It is kept a day after its session ended. Nothing else is written: no line of a
  transcript, no message, prompt, thinking, tool input or tool output is written to any file, printed, shown or logged.
- **The hook** does not open a transcript. It copies three values of the event it is handed into the session file: the transcript's
  path, the model's name and the context window's size (the one number Claude Code puts in its payloads about context). It runs about
  0.4 to 0.9 ms longer than before (of about 14).
- **Also read:** the session files (for the process, the account and those three values), and `prices.json` if you made one.

The popup asks when it opens and every 15 seconds while it is open, never while it is closed, and in Quiet mode only when it opens.
A look parses only what was added since the last one (about 20 ms with nothing new, 0.1 to 0.4 s the first time for a transcript of 50 MB).

**Limits of the numbers.** A session that has been compacted may be undercounted: the request that writes a compaction's summary may not be
recorded as an answer in the transcript, so it is not counted (the tooltip's "tokens this session" means the answers the transcript
holds). A file that is emptied and written again keeps being read from where it was unless its byte at that place is not the end of a line
(which it nearly always is not); one rewritten to exactly its old length is not noticed. A file that is now shorter than the offset saved
for it is always read again from the start. A last line that has no newline yet (Claude Code is writing it) is not counted until its
newline arrives, then it is counted once.

**To turn it off,** create an empty file: `touch ~/.local/state/clawd-panel/no-usage`. The hook then records nothing, `clawd-status usage`
opens nothing (no session file, no transcript, no price table), and the popup shows no meter and no totals (the room for them goes too).
`rm` the file to turn it on again. What was kept in `usage/` is deleted the next time `clawd-status sessions` or `clawd-status usage` runs,
which is within a second or two while the widget runs; with the widget stopped, run either by hand, or `rm -r ~/.local/state/clawd-panel/usage`
to remove it at once.

**Cost, only if you want it.** A subscription is not billed by the token, so the panel shows no dollar figure unless you give it
prices, and then always as an estimate (`≈ $1.20`). Copy [config/prices.example.json](config/prices.example.json) to
`~/.config/clawd-panel/prices.json` and replace its invented model names and numbers with yours:

```json
{
  "currency": "$",
  "models": {
    "example-model-large": {"input": 1.0, "output": 2.0, "cache_read": 3.0, "cache_write": 4.0, "context_limit": 200000}
  }
}
```

The prices are for a million tokens, for the model names that appear in your tooltips. A model needs all four prices; a session that used
a model without them has no estimate, and an account's total shows one only when every one of its sessions has. The panel ships no
real price: they change, so they are yours to keep right. `context_limit` is optional and is used only for a model whose window Claude Code did not report.

Claude Code can also show these numbers itself, in a status line you configure (it hands the command `context_window` and `cost`). The panel does not use
that and does not touch your status line setting.

### Two accounts

If you use two Claude Code accounts, the scarf tells them apart: yellow for `Personal` and blue for `Work`, and the label
in the list has the same colour. An account that is not in `accounts.json` shows as `Other` in grey. The panel never shows
an email address. [docs/ACCOUNTS.md](docs/ACCOUNTS.md) shows how to set up the second account and its Konsole profile.

### Services

![The Services section with the question "Render server has 3 jobs queued. Stop it anyway?"](docs/images/confirm.png)

The Services section lists the background programs you tell the widget about, in the order you list them, at most eight.
Each has a dot (green when running, grey when stopped or unknown), its name, a status text and its buttons. With no
services listed (no `services.json`, or an empty list) the section is not shown at all. The widget does not know any
program by name: the names in the picture (a render server with a job queue, a model server, a docs preview) are an example.

| What the row says | When |
|---|---|
| `Stopped` | the service is not running |
| `Running` | it runs, and there is nothing more to say |
| `Running · 3 jobs`, `Running · 1 job`, `Running · idle` | it runs and has a busy command that printed a count |
| `Running · queue unknown` | it runs and has a busy command, but the command gave no count |
| `Running · 2 pages changed` | it runs and has a status command; its first line follows the dot. With both: `Running · 3 jobs · 2 pages changed` |

Buttons: **Open** (only while the service runs, and only when it has a `url` or a `url_command`), **Stop** (while it runs, when it has a
`unit` pattern) and **Start** (while it is stopped, when it has a `start` command or a Konsole profile). A service with
only a `url` and a status command, such as a docs preview, is valid: it shows its status and Open, and no Start or Stop.

Some buttons ask before they act. If you press Stop while a service with a busy command has jobs running or queued, or
while its count cannot be read, a bar asks, for example, `Render server has 3 jobs queued. Stop it anyway?` or `Render
server's queue can't be read. Stop it anyway?`. If you press Start on a service that lists another service in
`ask_before_start_if_running` while that one runs, it asks `Render server is running. Start Model server anyway?` (two
services that both want the same GPU, say); with an `ask_before_start_reason` the question says why: `Render server is
running and both want the same GPU. Start Model server anyway?`. The bar has two buttons: the one that goes ahead (Stop or Start) and
Cancel. Cancel is highlighted and has the keyboard focus, so a stray Enter declines, and so does Escape. The bar goes away by
itself when the popup closes or when the facts it states are no longer true; press the button again for the current
question. A service without a busy command is stopped without asking.

#### Telling the widget which services you have

That is in `~/.config/clawd-panel/services.json` (`$CLAWD_CONFIG_DIR/services.json` when that variable is set), which
`./install.sh` creates from [config/services.example.json](config/services.example.json) when there is none. The example
holds three invented services; its paths are placeholders: edit them, delete the entries you do not need and add your own.

```json
{
  "services": [
    {
      "id": "render",
      "name": "Render server",
      "unit": "render-server-*.service",
      "start": ["~/apps/render-server/run.sh"],
      "konsole_profile": "",
      "url": "http://127.0.0.1:8000",
      "busy_command": ["~/apps/render-server/queue-length.sh"],
      "status_command": ["~/apps/render-server/queue-summary.sh"],
      "status_replaces_busy_text": true
    },
    {
      "id": "model",
      "name": "Model server",
      "unit": "model-server-*",
      "start": ["~/apps/model-server/run-server.sh", "--model", "~/models/your-model.bin"],
      "ask_before_start_if_running": ["render"],
      "ask_before_start_reason": "both want the same GPU"
    },
    {
      "id": "docs",
      "name": "Docs preview",
      "url": "http://127.0.0.1:8001",
      "url_command": ["~/apps/docs-preview/address.sh"],
      "status_command": ["~/apps/docs-preview/changes.sh"],
      "status_cache_seconds": 300,
      "labels": {"running": "Preview up", "stopped": "Preview down"}
    }
  ]
}
```

| Key | What it is |
|---|---|
| `id` | Required. Letters `a-z`, digits and `-`, starting with a letter or digit, at most 32 characters, and unique: it is what the scripts take as the target (`clawd-service stop render`). An entry with a missing, invalid or repeated id is ignored (the first of a repeated id counts), and so is every entry after the eighth. |
| `name` | The row's title, as plain text (at most 60 characters; the id is shown when it is missing). |
| `unit` | A pattern for the name of the systemd user unit the service runs as, with `*`, `?` and `[...]` for the parts that change, for example `render-server-*.service`. The service counts as running when a unit with a matching name is active, and Stop stops only a unit that matches. Keep it specific. Without a `unit`, the service counts as running while its `status_command` succeeds (and with neither it is never running). |
| `start` | The command Start runs in a new Konsole tab: a list with the program first and then each argument as its own item. Put the whole command line here, model file included. Nothing is run through a shell, so spaces, quotes and `$` in an item are plain text. For a `cd` or a pipe, make the program `bash` with `"-c"` and your command line as the next item. |
| `konsole_profile` | Optional. The name of a Konsole profile (without `.profile`). When that profile is installed, Start opens it and ignores `start`. |
| `url` | Optional. Open (while the service runs) goes there. It must start with `http://` or `https://`. |
| `url_command` | Optional. A command (a list) that prints the address to open, run when you press Open (cut off after 3 seconds). Its first line is used, if it is an `http://` or `https://` address without blanks or control characters (surrounding blanks are ignored); anything else is an error, and nothing is opened. If it fails, hangs or prints nothing, `url` is the fallback; with neither, Open fails with a red line. Use it for an address that changes, such as one with a key in it. |
| `busy_command` | Optional. A command (a list, as `start`) that prints one non-negative integer: the number of jobs running or queued. It is run only while the service runs. A count above 0 makes Stop ask first. If it fails, takes longer than 3 seconds or prints anything else, the count is "unknown" and Stop asks as well. |
| `status_command` | Optional. A command (a list) that prints one line of status text, shown after `Running · `. Only its first line is used, with control characters removed and cut to 120 characters, and it is shown as plain text, whatever it contains. |
| `status_cache_seconds` | Optional, a whole number from 0 to 3600 (default 0: run the status command on every poll). The widget reuses the last line that the command printed successfully for that many seconds, so a slow command runs now and then. A failed run does not replace the kept line, which still expires on time. A changed command forgets the kept line. Without a `unit`, the "running" that the command's success means is kept with the line. There is no such option for `busy_command`: a stale count would weaken the question that guards Stop, so it is asked on every poll. |
| `labels` | Optional, for example `{"running": "Preview up", "stopped": "Preview down"}`: the words that replace `Running` and `Stopped` at the start of the row's status text (a dashboard can say `Preview up`). Each is one plain line of at most 40 characters; a missing or empty one leaves the default. |
| `status_replaces_busy_text` | Optional, `true`: with both a `busy_command` and a `status_command`, the row reads `Running · <status line>` instead of `Running · 3 jobs · <status line>`. The count still decides whether Stop asks. A service that printed no status line shows its count. |
| `ask_before_start_if_running` | Optional. A list of ids of other services. Starting this one while one of them runs asks first. |
| `ask_before_start_reason` | Optional. One plain line of at most 80 characters, for example `both want the same GPU`: the question then reads `<Other name> is running and <reason>. Start <Name> anyway?`. |

Five options are for rows that need a little more, and each can be left out: `url_command` for an address that changes
(one with a key in it, say), `status_cache_seconds` so that a slow status command runs now and then, `labels` for other words
than Running and Stopped, `ask_before_start_reason` to say why starting asks, and `status_replaces_busy_text` to show the
status line instead of the job count. The example above uses each of them once.

A leading `~/` in any item of `start`, `busy_command`, `status_command` and `url_command` is your home folder; nothing else is expanded
(`$HOME` and `~user` stay as they are). A value of the wrong kind, an item with a line break in it, a program name that
starts with `-`, a unit pattern with other characters than unit names allow, and a file that is not valid JSON are treated
as not set (a broken file means no services), and the widget never shows an error for them. What is not set does this: with
no `start` (and no installed profile) Start fails with the red line `no start command configured, edit
~/.config/clawd-panel/services.json` under the header, and with no `url` Open does; without a `unit` the service has no
Stop button. The busy and status commands run on every poll (every 5 seconds while the popup is open, every 30 while it is
closed, every 60 in Quiet mode; a status command with `status_cache_seconds` less often), all at the same time and each cut off
after 3 seconds: keep them cheap. They are the
only things that can reach a network: the widget makes no network call of its own.

A service you started by hand in a terminal is not seen as running unless something is watching it: run it with
`systemd-run --user --unit=<name>` so that its unit matches your pattern, or give it a status command that tells whether it
is up.

**Example: a render server with a job queue.** Say you run a server that renders images, and it keeps a queue of jobs in a
folder. Write `~/apps/render-server/queue-length.sh`, one line of shell that prints how many files are in that folder
(`ls ~/render-queue | wc -l`), make it executable, and list it as the entry's `busy_command` as above. Run the server
through `systemd-run --user --unit=render-server-1 ~/apps/render-server/run.sh` (or any unit name that matches
`render-server-*.service`). Now the row shows `Running · 3 jobs`, and Stop asks `Render server has 3 jobs queued. Stop it
anyway?` unless the queue is empty. A second server that needs the same GPU lists `"ask_before_start_if_running": ["render"]`.

If a command does not answer within 150 seconds, the widget gives up, enables the buttons again and shows
`Render server: no answer after 150 s` (the service's name) in the red line under the header.

The GPU line in the header, for example `412 W · 18.2 GB · 64 °C` (power, memory in use, temperature), comes from one
`nvidia-smi` query every 5 seconds while the popup is open. It stays empty when `nvidia-smi` gives nothing.

### New session

![The New session menu open, listing the profiles Home, docs-site, api-server and Home · Work](docs/images/new-session.png)

"New session ▾" in the header lists your Konsole profiles whose names start with `Claude · `, shown without that prefix.
Pick one and Konsole opens a window with it (a tab of the running Konsole when Konsole's "Run all Konsole windows in a
single process" option is on; that option is off by default).

You make the profiles yourself, in Konsole under Settings, Manage Profiles:

1. Name the profile `Claude · docs-site`: the word Claude, a space, a middle dot, a space and a name. Konsole's file for it
   in `~/.local/share/konsole` must start with the same words.
2. Set its command to `claude` (or `fish -C claude`) and its directory to the project folder.
3. For a second account, put `env CLAUDE_CONFIG_DIR=$HOME/.claude-work` in front of `claude`. See
   [docs/ACCOUNTS.md](docs/ACCOUNTS.md).

With no such profile the menu says `No Claude profiles installed`.

### Keep open and Quiet mode

![The popup's header normally, with Keep open and Quiet switched on, and with every state at once and the GPU line](docs/images/header.png)

**Keep open** keeps the popup up when you click elsewhere or another window takes the focus. Press it again, or click the
panel icon, to let it close. The choice is stored in the widget's configuration, so it survives a restart.

**Quiet** is for GPU measurement runs. It creates the file `~/.local/state/clawd-panel/quiet`; pressing it again removes the
file. While the file exists:

- nothing animates (the panel icon, the office, the sprites);
- the GPU line is hidden and the widget stops asking for the GPU;
- the Services section is polled every 60 seconds instead of every 5 (popup open) or 30 (popup closed);
- the history is read when the popup opens and not again until it is next opened (otherwise: every 15 seconds while open), and so are
  the tokens and the context.

Sessions are polled as before. Nothing turns Quiet mode on by itself. From a shell, `touch ~/.local/state/clawd-panel/quiet`
and `rm ~/.local/state/clawd-panel/quiet` do the same.

## Troubleshooting

**The panel shows no sessions.** Look at what the hook wrote and what the widget would read:

```
ls ~/.local/state/clawd-panel/sessions/
bin/clawd-status sessions | jq .
```

An empty list with Claude Code running means the hook has not run. Check that `settings.json` has it:
`grep -c clawd-hook ~/.claude/settings.json` should print 13. Then start a new session.

**Try the hook by hand,** with a throw-away state folder:

```
echo '{"session_id":"test","hook_event_name":"SessionStart","cwd":"/tmp","source":"startup"}' \
  | CLAWD_STATE_DIR=/tmp/clawd-try bin/clawd-hook
cat /tmp/clawd-try/sessions/test.json
```

It prints nothing and exits 0 whatever it gets. The `pid` in that file is your shell, so `clawd-status` drops the file
when the shell exits. To see the order and the stations, run `CLAWD_STATE_DIR=/tmp/clawd-try bin/clawd-status sessions | jq`.

**The widget is not in the list of widgets, or does not load.**

```
kpackagetool6 -t Plasma/Applet --list | grep clawd
journalctl --user -b | grep -iE 'clawdpanel|local.clawd'
```

No journal lines is normal: plasmashell logs little about a widget that works. A widget that loaded but looks old needs the
plasmashell restart described under "After upgrading".

**No notification.** The session must be in a Konsole tab, `notify-send` must be on `PATH`, and the last notification for
that session must be 10 seconds old or more. A turn under 60 seconds does not notify when it finishes.

**The scarf or the label is wrong.** See [docs/ACCOUNTS.md](docs/ACCOUNTS.md): the label comes from `CLAUDE_CONFIG_DIR` and
`accounts.json`.

**New session says `No Claude profiles installed`.** The profile's name and its file in `~/.local/share/konsole` must both
start with `Claude · `.

**A Services button shows a red line.** The line says what is missing: most often a start command or a launcher that
`services.json` does not name. See "Telling the widget which services you have" under Services.

**There is no Services section.** `services.json` is missing, is not valid JSON or lists no valid service (an entry needs an
`id` of letters, digits and dashes). Run `bin/clawd-status services | jq .` to see what the widget reads.

**There is no meter, or no totals line.** The numbers need a session that has told the hook its transcript, which a session does
at its next event after an upgrade (one that was open before it has none until then), and a file `~/.local/state/clawd-panel/no-usage` turns them
off. `bin/clawd-status usage | jq .` shows what the widget would read: `"enabled": false` for the switch, an empty `sessions` list for no
numbers yet. A session whose first answer has not come yet, or that has just compacted, has no context to show.

**Start over.** Close the Claude Code sessions, then `rm ~/.local/state/clawd-panel/sessions/*`. A session that is still
open writes its file again at its next event.

## Known limits

- **`waiting` stays shown while a long command you approved runs, unless it is a Bash command.** Claude Code fires no
  event when you approve. For a Bash command `clawd-status` sees its shell start (a child of the Claude Code process whose
  command is the one in the prompt, all of it) within a second or two and shows the session as `working`
  (`inferred: approved`). For any other tool (a web fetch, an MCP call, an agent) there is nothing to see, so the session stays
  `waiting` until the tool ends; Edit and Write end within milliseconds anyway. A command that starts within about two seconds
  of the prompt (approved at once by another hook) is not seen either. If you interrupt the approved command, the session goes
  back to `waiting` (the hook's word) until its next event. A parallel command with the same text (blanks folded), or for a long command
  the same first 60 characters, would pass for it.
- **An Esc interrupt fires no Stop.** If a Bash command was running, `clawd-status` notices a minute later that its shell is
  gone and shows the session as `idle` (`inferred: interrupted`). An interrupt at any other time (Claude writing, an MCP
  call, subagents) leaves nothing to see, so the session keeps showing `working` and is only dimmed with
  `no activity for 12 m` after 10 minutes (an hour while an MCP call or an agent is in flight).
- **A subagent that ends without a SubagentStop stays counted for two hours after its last event.** Until then a Stop leaves
  the session `working` ("waiting on 1 subagent") instead of `done`, and the agent stays in the session's `agents` (after 10
  minutes of silence the row says `no activity for 12 m`). The time is only
  checked when the session sends an event, so a session that goes quiet right after such a Stop keeps showing `working`
  until its next event. Subagents counted without an `agent_id` never expire; a SessionStart (`/clear`, resume) clears them.
- **A prompt ends at the asking agent's next event, whichever tool that is.** If one agent runs two tool calls at once and
  one of them asks, the other's end clears the prompt although it is still open. Two prompts open at once are tracked as
  one, the latest.
- **A prompt you dismissed with Esc stays shown** until the next event, because dismissing it fires no event and an idle
  prompt does not end a waiting state.
- **Agent teams are not shown** in the office, only subagents. See [docs/INTERNALS.md](docs/INTERNALS.md).
- **The office draws at most 40 Clawds, and fewer in a crowd** (leads first, then subagents that wait for you, then the rest). A
  Clawd with no spot left where a third of it stays uncovered is not drawn: the `+N more · see the list` badge counts what is
  missing, and the session list has every session. In a crowd the Clawds that are drawn overlap, each keeping a third of itself
  uncovered, no more. A session whose subagents were only counted by the hook (no `agent_id` in the payload) has no subagent Clawds.
- **Compact mode was checked with screen sizes set by hand** (1920 x 1080 and 1366 x 768, each less a 44 px panel). The widget
  asks Plasma for the screen's available area (`Plasmoid.availableScreenRect`, else the screen of the popup); that was not seen
  on a real panel. See [docs/VERIFY.md](docs/VERIFY.md).
- **Go to session may raise the wrong window** when several Konsole windows are open.
- **The station labels in the office are placed by hand.** They fit with room to spare at Noto Sans and at DejaVu Sans (the
  tests measure both when they are installed); a font much wider than those could let a label run into the next one.
- **New session opens a Konsole window, not a tab,** unless Konsole's "Run all Konsole windows in a single process" option
  is on. The option is Konsole's; the widget does not change it.
- **At most eight services are shown,** and a service is seen as running only through a systemd user unit whose name
  matches its pattern, or through a status command that succeeds (see "Services").
- **Programs started from the widget are meant to keep running when plasmashell restarts,** because they run in scopes of
  their own. This was checked with a stand-in program, not with a real Konsole, Code or Dolphin; see
  [docs/VERIFY.md](docs/VERIFY.md).
- **plasmashell caches the widget's QML.** After an upgrade, restart plasmashell or log out and in.
- **A session turns `idle` 10 minutes after it became `done`.** The hook does not know that; only `clawd-status` does. The
  history knows only `done`, so a timeline never shows `idle`.
- **The history records changes of state, not every tool call.** A stretch of work is named after the last tool it used
  (the line the hook wrote when the stretch ended), not after all of them. Sessions that were open when you installed this
  version start their history at their next change of state.
- **A session closed without a SessionEnd** (a terminal that was killed) is marked as ended the next time `clawd-status
  sessions` finds its process gone, a second or two later while the widget runs; with plasmashell stopped that can be much
  later, and the end time is then when it was noticed.
- **"While you were away" is kept in the widget's memory:** after plasmashell restarts there is no note on the first opening.
- **Moving this folder orphans the hooks.** See "If you move the folder".

## How it works

```
Claude Code hook event -> bin/clawd-hook -> ~/.local/state/clawd-panel/sessions/<session_id>.json
                                                     |
widget (every 1 s open, 2 s closed) -> bin/clawd-status sessions -> one JSON line

widget (every 5 s open, 30 s closed, 60 s quiet) -> bin/clawd-status services [--gpu] -> one JSON line

bin/clawd-hook -> ~/.local/state/clawd-panel/history/<session_id>.jsonl (a line for each change of state)
                                                     |
widget (on opening, then every 15 s while open) -> bin/clawd-status history -> one JSON line

session file's `usage` (transcript path, model, window) + the transcript's token counts -> bin/clawd-status usage -> one JSON line
widget (on opening, then every 15 s while open) --------------------------------------------^
```

Claude Code runs `bin/clawd-hook` on each event and hands it the event on stdin. The hook writes one small JSON file per
session: the state, one line of detail, the account, the process id, and where the session runs (which Konsole tab, or
VS Code, or the Claude app). It always exits 0 and prints nothing, because the output of some hook events goes back into
the session, and it takes about 10 ms. `SessionEnd` deletes the file, after the hook has noted the end in the session's
history.

The widget never reads those files itself. It runs `bin/clawd-status sessions`, which sorts the sessions by urgency, works
out each station and age, drops the sessions whose process has gone, and corrects the two things the hook cannot see (a
Bash command you approved, a Bash command you interrupted) from the Claude Code process's children, without writing to the
session files. The buttons run `bin/clawd-go`,
`bin/clawd-service`, `bin/clawd-new-session` and `bin/clawd-launch`. The widget's logic that does not draw anything is
plain JavaScript in `package/contents/code/`, so it can be tested with `node`.

The session files, and the history files beside them, hold the text of your tool commands (cut to 80 characters). They are
in folders only you can read. The session file also holds the path of the session's transcript and the model's name (see "Tokens and context").
[docs/INTERNALS.md](docs/INTERNALS.md) has the full list of fields, every event, and the rules for subagents and open
prompts.

## Tests

```
python3 -m unittest discover tests
node --test tests/
tests/bench_hook.sh
tests/bench_status.sh
```

The Python tests need `jq`. They run on temporary folders and never touch your home folder. The scripts in `bin/` are
tested with fake `systemctl`, `qdbus6`, `konsole`, `systemd-run` and the like in `tests/fakebin*`. `node --test`
runs the pure logic of the widget (`tests/*.test.mjs`: sprites, office, figures, styles, compact mode, formats, services, history, usage, theme). The QML itself is run by
`python3 -m unittest tests.test_widget_qml`, which is part of the first command (and `tests/test_office_art.py` checks the rooms' pictures): it copies the widget to a temporary
folder, points it at the fake scripts in `tests/fakebin_widget`, and runs `tests/qml/tst_*.qml` under `qmltestrunner` on
the offscreen platform. It is skipped when `qmltestrunner` or the plasma5support QML module is not installed. The two
`bench_*.sh` scripts print median times (the hook's limit is 20 ms, with and without a history line; the second one also times
`clawd-status usage` on 5 sessions and on a transcript of 50 MB).

### The pictures

The pictures in `docs/images/` are made from the widget's own QML with invented data (made-up project names, folders and
accounts):

```
python3 tools/make_screenshots.py
```

It stages a copy of the widget with fake scripts that print canned JSON, renders it with Qt's `qml` on the offscreen
platform (no desktop session needed) and saves what the widget draws with `Item.grabToImage`. ffmpeg and ImageMagick crop,
enlarge (nearest neighbour only), label and assemble the results. It needs Qt 6's `qml` and the plasma5support QML module,
`ffmpeg` and `magick`. Pass a scene name (`popup`, `styles`, `compact`, `history`, `usage`, `header`, `office`, `stations`, `sky`, `panel`, `poses`) to make only
its pictures, and set `CLAWD_SHOT_OUT=<folder>` to write them somewhere other than `docs/images/`.

## Layout

| Path | What |
|---|---|
| `bin/clawd-hook` | the hook: events to session files and their history, notifications |
| `bin/clawd-status` | the JSON the widget polls: `sessions`, `services [--gpu]`, and (on opening) `history` and `usage` |
| `bin/clawd-go` | raises a session's window |
| `bin/clawd-service` | the Services buttons: open, start, stop a service of `services.json` by its id |
| `bin/clawd-new-session` | the New session menu: `list` the `Claude · …` Konsole profiles, `open <name>` in a new Konsole window (or tab) |
| `bin/clawd-launch` | starts a program detached in its own systemd scope, outside plasmashell's cgroup: Konsole, Code, Dolphin |
| `package/contents/ui/` | the widget's QML: `main.qml` (panel icon and popup), `Backend.qml` (polling and commands), `Popup.qml`, `Office.qml`, `SessionRow.qml`, `Timeline.qml`, `Recent.qml`, `Services.qml`, `ConfirmBar.qml`, `NewSessionMenu.qml`, `StyleMenu.qml`, `CompactClawd.qml`, `ClawdSprite.qml`, `ActionButton.qml`, and for the tokens `UsageStore.qml` (the poll), `ContextMeter.qml`, `UsageSplit.qml`, `UsageFooter.qml` |
| `package/contents/code/` | the widget's logic, testable with `node`: `office.mjs` (placement, the sky), `styles.mjs` (the office styles as data), `figures.mjs` (which Clawds there are), `compact.mjs`, `sprite.mjs`, `format.mjs`, `services.mjs`, `history.mjs`, `usage.mjs` (the numbers as the popup writes them), `theme.mjs` (the colours, type sizes and control sizes every QML file shares), `skyparts.js`; `paths.js` is written by `install.sh` |
| `package/contents/images/` | `clawd.svg`, `office.svg` (the original room) and `office-open.svg`, `office-wide.svg`, `office-floors.svg` |
| `kwin/` | the KWin script `clawd-go` loads to raise a window |
| `tools/settings_merge.py` | adds and removes the hook in a `settings.json` |
| `tools/extract_office_svg.py` | turns the reference office drawing (`docs/reference/Office.dc.html`) into `package/contents/images/office.svg` and `package/contents/code/skyparts.js` |
| `tools/office_art/` | draws the rooms of the Open plan, Wide and Two floors styles into `package/contents/images/` (`build.py`, `rooms.py`, `furniture.py`, `validate.py`; see `NOTES.md` there) |
| `tools/make_screenshots.py`, `tools/screenshots/` | make the pictures in `docs/images/` (see "The pictures") |
| `config/accounts.default.json` | the default `accounts.json` |
| `config/services.example.json` | the template for `services.json`, which `install.sh` copies when there is none |
| `config/prices.example.json` | an example of `prices.json`, the optional price table for the cost estimate (invented models and numbers; `install.sh` does not copy it) |
| `install.sh`, `uninstall.sh` | as above |
| `docs/` | `ACCOUNTS.md`, `INTERNALS.md`, `VERIFY.md`, the pictures in `images/` and the reference drawings in `reference/` |
| `tests/` | Python and node tests, the QML tests in `tests/qml/`, the fake commands in `tests/fakebin*`, the two benches |
| `backups/` | copies of `settings.json`, made before each change (gitignored) |
