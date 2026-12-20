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
//   lamps               the ceiling lamps' boxes {x0, x1} (a station label must not run into one)
//   labels              the names of the places: { x, y, text } in px
//   door                where a finished subagent walks to before it leaves the scene: { cx, feet } (a figure's middle and its feet)
//   badge               the "+N" badge for the figures that are not drawn: { x, y } in px
//   maxFigures          how many figures the scene draws; the rest are counted in the badge
//   minFeet             the highest a figure's feet may be when a crowd climbs rows (the back wall's foot)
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

// The shipped room (docs/reference/Office.dc.html): its places are the lead zones below, the same positions as before the
// styles existed. Back row (feet 229) draws at 3 px per cell, front row (feet 344 to 376) at 4 px; a lead steps +80 px (back row)
// or -100 px (front row) from the one before. Subagents (2 px per cell) stand in the free floor between the two rows, and in
// the meeting room at the table.
const classic = {
  id: 'classic',
  name: 'Classic',
  summary: 'The original room: one floor, the stations along the wall',
  width: 820,
  height: 400,
  room: 'office.svg',
  windows: [{ kind: 'tall', x: 692, y: 36, w: 80, h: 88 }],
  lamps: [{ x0: 208, x1: 220 }, { x0: 352, x1: 364 }, { x0: 552, x1: 564 }, { x0: 672, x1: 684 }],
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
  door: { cx: 64, feet: 364 },
  badge: { x: 8, y: 330 },
  maxFigures: 40,
  minFeet: 220,
  zones: {
    think: { lead: zone(1, row(124, 229, 3, 80, 2)), sub: zone(1, row(84, 286, 2, 44, 3)) },
    read: { lead: zone(1, row(276, 229, 3, 80, 2)), sub: zone(1, row(260, 286, 2, 44, 3)) },
    write: { lead: zone(1, row(412, 229, 3, 80, 2)), sub: zone(1, row(404, 286, 2, 44, 3)) },
    bash: { lead: zone(1, row(612, 229, 3, 80, 2)), sub: zone(1, row(660, 286, 2, 44, 1)) },
    web: { lead: zone(1, row(724, 229, 3, 80, 2)), sub: zone(1, row(676, 229, 2, 44, 1)) },
    meeting: { lead: zone(-1, row(448, 364, 4, -100, 1)), sub: zone(-1, row(276, 366, 2, 50, 4)) },
    waiting: { lead: zone(-1, row(88, 364, 4, -100, 1)), sub: zone(-1, row(172, 366, 2, 40, 2)) },
    ready: { lead: zone(-1, row(196, 364, 4, -100, 1)) },
    done: { lead: zone(-1, row(560, 364, 4, -100, 1)) },
    error: { lead: zone(-1, row(664, 376, 4, -100, 1)) },
    idle: { lead: zone(-1, row(768, 344, 4, -100, 1)) },
  },
};

export const STYLES = { classic: classic };
export const STYLE_ORDER = ['classic'];
export const DEFAULT_STYLE = 'classic';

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
