// The office styles: what each picture of the office is (its size, room image, windows, labels) and where Clawds stand in it.
//
// A style is data; office.mjs's place() turns a list of figures into positions with it, and Office.qml draws the room, the
// windows' sky, the labels and the figures from it. Plain ECMAScript only: this file is imported from QML (Qt 6 V4 engine)
// and from `node --test`.
//
//   id, name, summary   the key kept in the widget's configuration, the name the picker shows, one line for its tooltip
//   width, height       the scene in px (on the room drawing's 4 px grid)
//   room                the room image, a file of package/contents/images (drawn by tools/office_art, or the shipped office.svg)
//   windows             where the sky is painted over the room: { kind: 'tall' | 'ribbon', x, y, w, h }, the opening in px; a
//                       `tall` one is the shipped window (80 x 88 px, drawn from skyparts.js, moved to x, y), a `ribbon` is a
//                       low wide opening of any width and height (drawn by windowParts() in office.mjs)
//   lamps               the ceiling lamps' boxes {x0, x1, y0, y1} (a station label must not run into one)
//   labels              the names of the places: { x, y, text } in px
//   door                where a finished subagent walks to before it leaves the scene: { cx, feet } (a figure's middle and its feet)
//   badge               the "+N" badge for the figures that are not drawn: { x, y } in px
//   maxFigures          how many figures the scene draws; the rest are counted in the badge
//   bands               the floors a crowd may spread over: { min, max } is the highest and the lowest a figure's feet may be on a
//                       floor (a zone belongs to the band its first place is in); a crowd climbs or sinks rows only inside it
//   zones               station -> { lead, sub }: the places of that station for a lead and for a subagent
//
// A zone is { grow, rows }. `rows` are the places in order: a row { cx, feet, px, dx, dy, n } has `n` places, the k-th at
// (cx + k dx, feet + k dy), where cx is the middle of the Clawd and feet its feet (a sprite 24 x 16 cells at `px` px per cell
// stands with its left at cx - 12 px and its top at feet - 15 px, so `px` is the depth row: a row further back is drawn
// smaller). The capacity of a zone is the sum of the rows' `n`. A figure after the last place continues the last row's step
// and then crowds: it takes the nearest spot that leaves a third of it uncovered, first sideways toward the middle of the scene,
// then in further rows `grow` (+1 down, -1 up) half a sprite at a time.
//
// Station keys: think, read, write, bash, web (work), meeting, waiting (the door), ready, done, error, idle. A subagent
// uses think .. web, meeting (being briefed) and waiting (it asked for a permission).

export const SPRITE_WIDTH = 24;      // cells
export const SPRITE_HEIGHT = 16;     // cells
export const FEET_ROW = 15;          // the cell row a Clawd's feet are on (its box ends one row below)
export const TALL_WINDOW = { x: 692, y: 36, w: 80, h: 88 };   // the shipped window's opening, where skyparts.js draws it

function row(cx, feet, px, dx, n, dy = 0) {
  return { cx: cx, feet: feet, px: px, dx: dx, dy: dy, n: n };
}

function zone(grow, ...rows) {
  return { grow: grow, rows: rows };
}

// The shipped room's lead places (the same positions as before the styles existed), moved down by `dy` px, and its subagent
// places (2 px per cell) in the free floor between the two rows and at the meeting table: Wide and Two floors share them.
function classicZones(dy) {
  return {
    think: { lead: zone(1, row(124, 229 + dy, 3, 80, 2)), sub: zone(1, row(84, 286 + dy, 2, 44, 3)) },
    read: { lead: zone(1, row(276, 229 + dy, 3, 80, 2)), sub: zone(1, row(260, 286 + dy, 2, 44, 3)) },
    write: { lead: zone(1, row(412, 229 + dy, 3, 80, 2)), sub: zone(1, row(404, 286 + dy, 2, 44, 3)) },
    bash: { lead: zone(1, row(612, 229 + dy, 3, 80, 2)), sub: zone(1, row(660, 286 + dy, 2, 44, 1)) },
    web: { lead: zone(1, row(724, 229 + dy, 3, 80, 2)), sub: zone(1, row(676, 229 + dy, 2, 44, 1)) },
    meeting: { lead: zone(-1, row(448, 364 + dy, 4, -100, 1)), sub: zone(-1, row(276, 366 + dy, 2, 50, 4)) },
    waiting: { lead: zone(-1, row(88, 364 + dy, 4, -100, 1)), sub: zone(-1, row(172, 366 + dy, 2, 40, 2)) },
    ready: { lead: zone(-1, row(196, 364 + dy, 4, -100, 1)) },
    done: { lead: zone(-1, row(560, 364 + dy, 4, -100, 1)) },
    error: { lead: zone(-1, row(664, 376 + dy, 4, -100, 1)) },
    idle: { lead: zone(-1, row(768, 344 + dy, 4, -100, 1)) },
  };
}

// The shipped room (docs/reference/Office.dc.html): its places are the lead zones below, the same positions as before the
// styles existed. Back row (feet 229) draws at 3 px per cell, front row (feet 344 to 376) at 4 px; a lead steps +80 px (back row)
// or -100 px (front row) from the one before. Subagents (2 px per cell) stand in the free floor between the two rows, and in
// the meeting room at the table.
const classic = {
  id: 'classic',
  name: 'Classic',
  summary: 'The original room, one floor',
  width: 820,
  height: 400,
  room: 'office.svg',
  windows: [{ kind: 'tall', x: 692, y: 36, w: 80, h: 88 }],
  lamps: [{ x0: 208, x1: 220, y0: 0, y1: 24 }, { x0: 352, x1: 364, y0: 0, y1: 24 }, { x0: 552, x1: 564, y0: 0, y1: 24 }, { x0: 672, x1: 684, y0: 0, y1: 24 }],
  labels: [
    { x: 64, y: 6, text: 'Whiteboard · thinking' },
    { x: 226, y: 6, text: 'Bookshelf · reading' },
    { x: 376, y: 6, text: 'Desks · writing' },
    { x: 572, y: 6, text: 'Terminal · shell' },
    { x: 692, y: 6, text: 'Window · web' },
    { x: 16, y: 384, text: 'Door · needs you' },
    { x: 244, y: 384, text: 'Meeting room · the lead briefs its subagents' },
    { x: 516, y: 384, text: 'Coffee · finished' },
    { x: 728, y: 384, text: 'Couch · idle' },
  ],
  door: { cx: 32, feet: 236 },
  badge: { x: 112, y: 383 },
  maxFigures: 40,
  bands: [{ min: 220, max: 400 }],
  zones: classicZones(0),
};

// Wide: the shipped room, unchanged, and a 460 px wing to its right (a pillar between them): a window and the library on the wing's
// wall, a bank of terminals, two benches of laptops for the writers and a floor easel to think at. 1280 x 400.
const wide = {
  id: 'wide',
  name: 'Wide',
  summary: 'The original room and a bullpen wing beside it',
  width: 1280,
  height: 400,
  room: 'office-wide.svg',
  windows: [{ kind: 'tall', x: 692, y: 36, w: 80, h: 88 }, { kind: 'ribbon', x: 844, y: 60, w: 60, h: 48 }],
  lamps: [
    { x0: 208, x1: 220, y0: 0, y1: 24 }, { x0: 352, x1: 364, y0: 0, y1: 24 }, { x0: 552, x1: 564, y0: 0, y1: 24 }, { x0: 672, x1: 684, y0: 0, y1: 24 },
    { x0: 876, x1: 888, y0: 0, y1: 24 }, { x0: 1028, x1: 1040, y0: 0, y1: 24 }, { x0: 1196, x1: 1208, y0: 0, y1: 24 },
  ],
  labels: [].concat(classic.labels, [
    { x: 842, y: 6, text: 'Web' },
    { x: 894, y: 6, text: 'Library · reading' },
    { x: 1046, y: 6, text: 'Terminals · shell' },
    { x: 846, y: 258, text: 'Bullpen · writing' },
    { x: 1150, y: 372, text: 'Easel · thinking' },
  ]),
  door: { cx: 32, feet: 236 },
  badge: { x: 112, y: 383 },
  maxFigures: 40,
  bands: [{ min: 196, max: 400 }],
  zones: Object.assign(classicZones(0), {
    web: { lead: classicZones(0).web.lead, sub: zone(1, row(850, 204, 2, 36, 2), row(850, 236, 2, 36, 2)) },
    read: { lead: classicZones(0).read.lead, sub: zone(1, row(922, 204, 2, 36, 5)) },
    bash: { lead: classicZones(0).bash.lead, sub: zone(1, row(1102, 204, 2, 36, 3)) },
    write: {
      lead: classicZones(0).write.lead,
      sub: zone(1, row(983, 290, 2, 44, 4), row(983, 380, 2, 44, 4), row(860, 308, 2, 36, 3), row(860, 340, 2, 36, 3), row(860, 372, 2, 36, 3)),
    },
    think: { lead: classicZones(0).think.lead, sub: zone(1, row(1170, 340, 2, 42, 2)) },
    meeting: { lead: classicZones(0).meeting.lead, sub: zone(-1, row(276, 366, 2, 50, 3), row(226, 366, 2, 0, 1)) },
    waiting: { lead: classicZones(0).waiting.lead, sub: zone(-1, row(172, 366, 2, 40, 3)) },
  }),
};

// Two floors: the shipped room on the ground floor (leads, the meeting room, the door), a low loft above it for the subagents
// (a window, three bookcases, a board, a bank of terminals, four benches of laptops with a second row of writers in front of them)
// and a lift tower beside them: a Clawd that changes floor walks to the lift, rides it and walks out. 872 x 672.
const floors = {
  id: 'floors',
  name: 'Two floors',
  summary: 'Leads on the ground floor, subagents in a loft above',
  width: 872,
  height: 672,
  room: 'office-floors.svg',
  windows: [{ kind: 'ribbon', x: 60, y: 24, w: 112, h: 36 }, { kind: 'tall', x: 692, y: 308, w: 80, h: 88 }],
  lamps: [
    { x0: 172, x1: 184, y0: 0, y1: 24 }, { x0: 396, x1: 408, y0: 0, y1: 24 }, { x0: 596, x1: 608, y0: 0, y1: 24 },
    { x0: 208, x1: 220, y0: 272, y1: 296 }, { x0: 352, x1: 364, y0: 272, y1: 296 }, { x0: 552, x1: 564, y0: 272, y1: 296 },
    { x0: 672, x1: 684, y0: 272, y1: 296 },
  ],
  labels: [].concat(
    classic.labels.map((l) => ({ x: l.x, y: l.y + 272, text: l.text })),
    [
      { x: 60, y: 6, text: 'Loft window · web' },
      { x: 228, y: 6, text: 'Library · reading' },
      { x: 484, y: 6, text: 'Board · thinking' },
      { x: 612, y: 6, text: 'Terminals · shell' },
      { x: 8, y: 244, text: 'Bullpen · writing' },
      { x: 838, y: 6, text: 'Lift' },
    ],
  ),
  door: { cx: 32, feet: 508 },
  badge: { x: 112, y: 655 },
  maxFigures: 40,
  bands: [{ min: 100, max: 244 }, { min: 492, max: 672 }],
  lift: { cx: 846, feet: [204, 628] },
  zones: Object.assign(classicZones(272), {
    web: { lead: classicZones(272).web.lead, sub: zone(1, row(76, 116, 2, 36, 4)) },
    read: { lead: classicZones(272).read.lead, sub: zone(1, row(224, 116, 2, 36, 7)) },
    think: { lead: classicZones(272).think.lead, sub: zone(1, row(484, 116, 2, 36, 3)) },
    bash: { lead: classicZones(272).bash.lead, sub: zone(1, row(640, 116, 2, 36, 4)) },
    write: {
      lead: classicZones(272).write.lead,
      sub: zone(1, row(68, 206, 2, 40, 4), row(244, 206, 2, 40, 4), row(420, 206, 2, 40, 4), row(596, 206, 2, 40, 4),
                row(148, 238, 2, 40, 2), row(244, 238, 2, 40, 4), row(420, 238, 2, 40, 4), row(596, 238, 2, 40, 4)),
    },
    meeting: { lead: classicZones(272).meeting.lead, sub: zone(-1, row(276, 638, 2, 50, 3), row(226, 638, 2, 0, 1)) },
    waiting: { lead: classicZones(272).waiting.lead, sub: zone(-1, row(172, 638, 2, 40, 3)) },
  }),
};

// Open plan: one deeper room with three depth rows and the stations as zones that leads and subagents share: the whiteboard and the
// library corner (two bookcases, a reading rug), a row of three terminals with a pad in front of each, the window, a desk island, and
// at the front the door lobby, the meeting room, the coffee corner and the couch. Wall figures stand at the back row (a lead at 3 px per
// cell, a subagent at 2), the rugs and pads carry a middle row, the island, the lobby and the meeting room are the front rows
// (a lead at 4, a subagent at 3). 1040 x 560.
const R1 = 228;
const R2 = 308;
const open = {
  id: 'open',
  name: 'Open plan',
  summary: 'One deep room with a zone for each station',
  width: 1040,
  height: 560,
  room: 'office-open.svg',
  windows: [{ kind: 'tall', x: 908, y: 36, w: 80, h: 88 }],
  lamps: [
    { x0: 76, x1: 88, y0: 0, y1: 24 }, { x0: 244, x1: 256, y0: 0, y1: 24 }, { x0: 552, x1: 564, y0: 0, y1: 24 },
    { x0: 864, x1: 876, y0: 0, y1: 24 }, { x0: 972, x1: 984, y0: 0, y1: 24 },
  ],
  labels: [
    { x: 96, y: 6, text: 'Whiteboard · thinking' },
    { x: 264, y: 6, text: 'Library corner · reading' },
    { x: 572, y: 6, text: 'Terminal row · shell' },
    { x: 880, y: 6, text: 'Window · web' },
    { x: 16, y: 362, text: 'Door · needs you' },
    { x: 340, y: 480, text: 'Desk island · writing' },
    { x: 72, y: 545, text: 'Meeting room · the lead briefs its subagents' },
    { x: 724, y: 545, text: 'Coffee · finished' },
    { x: 912, y: 545, text: 'Couch · idle' },
  ],
  door: { cx: 32, feet: 236 },
  badge: { x: 120, y: 362 },
  maxFigures: 40,
  bands: [{ min: 222, max: 540 }],
  zones: {
    think: { lead: zone(1, row(130, R1, 3, 84, 2), row(190, R2, 3, -84, 1)), sub: zone(1, row(190, R1, 2, 36, 2), row(152, R2, 2, 40, 3)) },
    read: { lead: zone(1, row(300, R1, 3, 84, 2), row(340, R2, 3, 84, 1)), sub: zone(1, row(372, R1, 2, 40, 5), row(360, R2, 2, 40, 5)) },
    bash: { lead: zone(1, row(620, R1, 3, 84, 2), row(660, R2, 3, 84, 1)), sub: zone(1, row(700, R1, 2, 40, 4), row(700, R2, 2, 40, 5)) },
    web: { lead: zone(1, row(904, R1, 3, -84, 1), row(940, R2, 3, -40, 2)), sub: zone(1, row(976, R1, 2, 40, 1), row(930, R2, 2, 40, 2)) },
    write: { lead: zone(-1, row(376, 452, 4, 102, 3)), sub: zone(-1, row(470, 452, 3, 58, 5)) },
    meeting: { lead: zone(-1, row(256, 524, 4, 100, 1)), sub: zone(-1, row(84, 526, 3, 56, 3), row(36, 526, 3, 0, 1)) },
    waiting: { lead: zone(-1, row(88, 340, 4, 100, 2)), sub: zone(-1, row(176, 340, 3, 60, 3)) },
    ready: { lead: zone(-1, row(520, 524, 4, -100, 2)) },
    done: { lead: zone(-1, row(760, 524, 4, 100, 2)) },
    error: { lead: zone(-1, row(650, 530, 4, 100, 1)) },
    idle: { lead: zone(-1, row(952, 524, 4, -100, 1)) },
  },
};

export const STYLES = { open: open, classic: classic, wide: wide, floors: floors };
export const STYLE_ORDER = ['open', 'classic', 'wide', 'floors'];
export const DEFAULT_STYLE = 'open';

// The style called `id`; the default one when there is no such style (a configuration can hold anything).
export function styleOf(id) {
  return Object.prototype.hasOwnProperty.call(STYLES, id) ? STYLES[id] : STYLES[DEFAULT_STYLE];
}

// The picker's entries, in order: [{ id, name, summary }].
export function styleList() {
  return STYLE_ORDER.map((id) => ({ id: id, name: STYLES[id].name, summary: STYLES[id].summary }));
}

// The capacity of a zone: how many places it has before a crowd starts.
export function capacity(z) {
  let n = 0;
  for (let i = 0; i < z.rows.length; i++) n += z.rows[i].n;
  return n;
}

// The k-th place of a zone: { cx, feet, px }. After the last place the last row carries on in its own step.
export function slotOf(z, k) {
  let left = k;
  for (let i = 0; i < z.rows.length; i++) {
    const r = z.rows[i];
    if (left < r.n || i === z.rows.length - 1) return { cx: r.cx + left * r.dx, feet: r.feet + left * r.dy, px: r.px };
    left -= r.n;
  }
  return { cx: 0, feet: 0, px: 3 };
}
