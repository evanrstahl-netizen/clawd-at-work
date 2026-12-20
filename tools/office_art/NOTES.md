# Office expansion mocks: notes

Spike on branch `feat/office-mocks` (cut from the public branch). Source: `tools/office_mocks/` (`python3 tools/office_mocks/run_mocks.py`
rebuilds every picture in about 50 s; `tools/office_mocks/verify_shell.py` checks the pixel-for-pixel claim below). Nothing outside that folder changed; the pictures are not committed.

## What the mocks are

- Every Clawd is the widget's own `ClawdSprite` and every popup control is the widget's own QML (`ActionButton`, `Services`, `theme.mjs`).
  The rooms are SVGs built by script on the 4 px grid from the shipped room's own furniture (copied out of `office.svg` by paint-order
  index) plus a few generators in the same drawing rules. Check: the script's `shell()` plus the shipped pieces reproduces
  `package/contents/images/office.svg` pixel for pixel (0 differing pixels), so the new rooms start from the real art.
- Data is invented (projects docs-site, api-server, blog, sketchbook, sandbox, my-project; accounts Personal and Work; agent types general,
  explore, review). Nothing was read from this machine.
- Two scenes in every layout. **Normal:** 4 sessions, 9 subagents (api-server briefing in the meeting room, blog at the door with its
  subagent c2 that asked for a permission). **Stress:** 6 sessions, 24 subagents. Three sessions are Personal and three Work, so every scarf
  colour appears on three sessions.
- Positions come from per-layout slot tables (`rooms.py`). When a station has more subagents than slots they are squeezed along the
  station, so the stress pictures show the crowding as it would look.

## How a subagent is told apart and tied to its lead (all layouts)

| Cue | Lead | Subagent |
|---|---|---|
| Size | px 3 (back row) or 4 (front row), as today | px 2 (all of A and B; in C the back and middle rows) or 3 (C's front rows): the mini of today, now a full Clawd |
| Account | scarf colour | the lead's scarf colour |
| Session (second cue) | floor ring + lettered chip (A to F) in the session's accent | the same ring (a little smaller) + the same chip |
| Name | project name in the tag | `a1`, `a2` ... in the tag (agent type and detail on hover) |

The accents (pink, mint, violet, lime, cyan, white) stay clear of the scarf yellow and blue, of Clawd's orange and of the state colours. The
letter carries the identity where colour cannot (colour-blind users, or two lookalike accents); the ring alone (treatment 3 below) was not
tested with real users.

**Tag treatments** (`tags-compare.png`, on the busiest row of C and the worst row of A): (1) a tag on every subagent `[A] a1`: clean at 12
figures in C, overlapping on the squeezed row of A; (2) chip only (`[A]`): about half the width, the tags stop colliding; (3) no tag, a small
pennant on the shoulder in the session accent, the tag of one subagent shown as a hover would show it (`a2 · Grep · TODO`). (3) is the quietest
and still keeps session identity (ring + pennant); it loses the `a1` index until hover. The widget already has the hover tooltip, so (3) costs
no new interaction. My pick: (2) by default, (3) above about 12 subagents.

## A. Wide: 1280 x 400 (the shipped room + a 460 px wing)

- **Size:** 1280 x 400 (asked for about 1240; the wing needs the extra 40 px for its four wall stations). Popup 1312 x 1066 with the test list.
- **Layout:** the shipped room unchanged (leads, meeting room, door, couch). A pillar and a second bay (its own floor lines and vanishing
  point) carry the wing: a window (web), two bookcases (reading), a terminal console (shell), a floor easel (thinking), and two benches of
  four laptops (writing). A subagent in the wing is a long walk from the meeting room and the door.
- **Capacity:** 19 places in the wing + 4 at the meeting table + 3 at the door. Before crowding: about 20 subagents, if they spread evenly. At
  24 the wall row squeezes (reading +1, shell +2, web +1): tags collide (see the 2x crop in `tags-compare.png`). Leads: as today (6 sit
  comfortably, stacking from about 8).
- **Pros:** the shipped room stays pixel-identical (tests, labels and habit survive). Cheapest art. No extra height: on a very wide screen
  it costs nothing, and the popup is no taller than today's.
- **Cons:** two bookshelves, two terminals: "where is the bookshelf?" has two answers, and a subagent is far from its lead. The least
  capacity of the three, and the wing's wall row is the bottleneck (bench rows are roomy). The bottom row of the wing has no room for the
  station labels (they sit on the wall).
- **Cost to build (estimate):** art: medium (a 320 x 100 grid in the reference and extractor, a second floor bay, wing furniture,
  skyparts offset for the wing window). Placement: a second station table for subagents (slots like the mock's) and a squeeze rule. Popup:
  1312 wide, same height. Tests: label positions and lamps for the wing; the tests of the shipped room stay valid.
- **Small screen:** 1312 fits 1920 wide at full size. Height is today's (1066 with 6 rows); below 1920 wide the wing has to scroll or be
  hidden behind a "bullpen" toggle (pixel art should not be scaled by anything but whole numbers).

## B. Two floors: 872 x 640 (the shipped room below, a loft above, a lift)

- **Size:** 872 x 640 = the 820 x 400 room, a 240 px loft (low ceiling, low furniture: window, three bookcases, board, terminal console, four
  benches of four laptops) and a 52 px lift tower. Popup 904 x 1306.
- **Layout:** the ground floor is the shipped room, untouched (leads, meeting room, door, couch). Subagents work in the loft; briefing happens
  in the meeting room, then they ride the lift (in the pictures one subagent is in the cab). A subagent that asks for a permission comes down to the
  door beside its lead.
- **Capacity:** 31 places in the loft + 4 meeting + 3 door. About 30 subagents before crowding; at 24 only the shell station squeezes (one
  subagent). Leads: as today.
- **Pros:** the shipped room is untouched. The best story: leads below, helpers above, a lift between. The loft is a clean, roomy grid, so it
  is the easiest to read at 24. Subagents are easy to tell from leads because they live on another floor.
- **Cons:** the tallest popup (1306). Stations are duplicated (a loft bookcase and the lead's bookshelf). The lift or stairs need a two-leg
  walk (down the room, into the lift, up, out): the only layout that needs path animation. 240 px of the picture is spent on a low-ceilinged
  loft.
- **Cost to build (estimate):** art: medium (loft shell, slab, lift tower, the loft furniture). Placement: a loft table + a lift waypoint.
  Popup: 904 wide but 240 px taller. Tests: the ground floor's positions shift by 240 px (a constant), loft labels are new.
- **Small screen:** 904 wide fits anything. Height 1306 is too tall for 1080: compact mode (see below) gives about 960. The loft could also
  fold away behind a "Loft ▾" bar, leaving today's room (the subagent list then carries the subagents).

## C. Big open plan: 1040 x 560 (three depth rows, stations as zones)

- **Size:** 1040 x 560 (a 260 x 140 grid, floor 94 units deep, six floor bands instead of four). Popup 1072 x 1226.
- **Layout:** one room for everybody, the stations enlarged into zones that leads and subagents share: whiteboard, library corner (two
  bookshelves and a reading rug), terminal row (three terminals, a standing pad in front of each), window, a desk island, and in the front the
  door lobby, the meeting room, coffee and the couch. Wall figures stand at the back row (leads px 3, subagents px 2), the rugs and pads
  carry a middle row, and the island, lobby and meeting room are the front rows (leads px 4, subagents px 3).
- **Capacity:** 32 places for subagents (reading 10, shell 9, thinking 5, writing 5, web 3) + 4 meeting + 3 door, and about 24 for leads.
  At 24 subagents nothing squeezes. This is the only layout where a zone holds 4 to 6 Clawds without stacking.
- **Pros:** one station means one place: a subagent that reads goes to the same bookshelf as the lead, so a lead and its helpers are
  often in the same zone and the tie is visible. Shortest walks. Best capacity and best look. No duplicated stations.
- **Cons:** the largest change to the room: every lead place moves, and a deeper floor means two more sprite sizes (front subagents at px 3
  equal back leads at px 3, so size alone no longer separates leads from subagents; the ring and chip do). The left-front corner (door lobby +
  meeting room) is the densest spot. Popup 160 px taller than today's.
- **Cost to build (estimate):** art: large (deeper floor, rugs and pads, a re-laid wall, new lobby; the shipped pieces are reused as they
  are). Placement: a new zone table with three rows and slot rules for leads and subagents (the mock's tables are a first cut). Popup: 1072
  wide, 160 px taller. Tests: every position expectation is new.
- **Small screen:** 1072 wide fits 1920; the height 1226 needs the compact mode below (about 880).

## Popup (all layouts)

`popup-C-open.png` (the recommended layout, normal list), `popup-C-open-stress.png` (6 sessions, 5 sub-lines open). The session row gains the
session's chip, a "N subagents ▾" pill and, when it is open, one indented line per subagent: `a1 · explore · Read · README.md`, the place it
works at, and the age. The header summary gains `· 9 subagents`. Extras: `popup-A-wide*.png`, `popup-B-floors*.png`.

Popup sizes with the test list (4 rows, one open with 3 sub-lines, 3 Services rows): A 1312 x 1066, B 904 x 1306, C 1072 x 1226; with the stress
list (6 rows, one open with 5 sub-lines): A 1214, B 1454, C 1374 tall. Today's popup is 852 x 1066 (6 rows). The office is 0 (A), +240 (B) or +160
(C) px taller than today's.

**On 1920 x 1080** (about 1030 px usable) every variant needs a compact mode, because even today's popup uses almost all of it: a three-row list
(the rest scrolls) and the Services section folded into one line save about 350 px (an estimate from the mock, not rendered): A about 720, B about
960, C about 880. Widths 1312, 904 and 1072 all fit. The office is pixel art, so it is not scaled by fractions. On a 7680 x 2160 screen at 1.3 scale
(about 5900 x 1660 logical) all three fit with room to spare, and A's width costs nothing.

## Open items the mocks show

- The lead's place while its subagents work: the mocks send the lead back to the station of its own activity (usually the whiteboard, "waiting on
  N subagents") once the briefing is over; only api-server is still in the meeting room. Today the lead stays in the meeting room all that time.
- Data: the session file has only `subagents`, `subagent_ids` and `subagent_started`. Per-subagent places need a record per subagent in the
  hook (id, type, activity, detail, since, asking). The ids are there (INTERNALS: a subagent's tool events carry its `agent_id`, and
  `waiting_agent` names the asker, which is the subagent at the door). Whether SubagentStart carries the agent type was not checked.
- Sky: new windows need the sky painted too (the mocks move `skyparts.js` by an offset per window; the wing's and loft's ribbon windows have a
  baked daytime sky, which a real build must replace).
- Not mocked: walking paths and animation, the lift ride, agent teams, the other states (ready, error, idle, finished) in the new zones,
  tooltips and click targets for subagent Clawds, and a cap on the number of figures drawn.

## Recommendation

**C**, because it keeps one place per station, holds 24 subagents without any squeezing and keeps a lead and its helpers in the same zone, and its
popup (1072 x 1226) still fits the owner's screen and, in compact mode, a 1080p one. B is the cheap, safe first step (the shipped room
untouched, the clearest picture at 24, a 240 px taller popup) and shares all of C's data and rendering work (per-subagent records, sub
Clawds with ring, chip and tag, popup sub-lines), so nothing is wasted if the owner starts there. A is the least capacity for the least height,
and the weakest on "where is the bookshelf?".

## Questions for the owner

1. C (open plan), or B first? Is the shipped room's look something to keep exactly, or is a re-laid room fine?
2. After the briefing, does the lead leave the meeting room (the mocks assume yes) or stay until its subagents are done?
3. Subagent tags: always (`[A] a1`), chip only, or hover only (default, and above N)? What happens after six sessions: reuse accents with
   new letters?
4. A thinking subagent (between tools): the whiteboard, or stay where it was?
5. A finished subagent: vanish at once, or walk to the door first?
6. Compact mode at 1080p: shorter list and folded Services (assumed above), or a smaller office?
7. A hard cap on figures drawn (for example 32, then a `+5` badge)?
