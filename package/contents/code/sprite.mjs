// Clawd's sprite: which cells of the 24x16 grid are drawn for a pose at tick t.
//
// A direct port of renderVals() in docs/reference/Clawd.dc.html, with the SVG
// path strings replaced by lists of [x, y] cells so QML can draw them as it likes
// (Canvas fillRect, or a Repeater of Rectangles).
//
// Plain ECMAScript only: this file is imported from QML (Qt 6 V4 engine), so no
// imports, no Node or DOM APIs, named exports only.
//
// OFFSET CONVENTION (one, applied everywhere): `body`, `eye` and `scarfRow` come
// back already shifted by (ox, oy), so they are absolute cells of the 24x16 grid
// and the caller must not add ox/oy again. `accent` (the "!", the "z"s, the
// speech bubble, the tick, the cross) is absolute in the reference as well and is
// returned unshifted. `ox` and `oy` are returned for information only, for example
// to tell that the error pose is shaking.
//
// `still` is the reference's prefers-reduced-motion mode: t counts as 0 and each
// pose freezes on the frame the reference picks for it (e.g. waving arm up,
// bubble dot in the middle, three working dots, "z" at its first step).
//
// Every call returns fresh arrays, so the caller may keep or change them.

const SCARF_XS = [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14];
const HOP = [0, -1, -2, -3, -3, -2, -1, 0];
const ARM_UP = [[15, 4], [15, 5], [16, 3], [16, 2], [17, 2], [17, 1]];
const BRIEFING_BOARD = [
  [19, 0], [20, 0], [21, 0], [22, 0], [23, 0], [19, 1], [23, 1], [19, 2], [23, 2],
  [19, 3], [20, 3], [21, 3], [22, 3], [23, 3], [20, 4],
];
const WAITING_BANG = [[21, 0], [21, 1], [21, 2], [21, 4]];
const ERROR_CROSS = [[19, 1], [21, 1], [20, 2], [19, 3], [21, 3]];
const DONE_TICK = [[0, 2], [1, 3], [2, 2], [3, 1], [4, 0]];
const SLEEP_Z = [[0, 0], [1, 0], [2, 0], [1, 1], [0, 2], [1, 2], [2, 2]];

function cells(list) {
  // A copy of the cells, so the module's tables are never handed out.
  const out = [];
  for (let i = 0; i < list.length; i++) out.push([list[i][0], list[i][1]]);
  return out;
}

function row8(xs) {
  const out = [];
  for (let i = 0; i < xs.length; i++) out.push([xs[i], 8]);
  return out;
}

export function frame(pose, t, still) {
  const isStill = !!still;
  // The reference's t is a tick counter; anything else counts as 0.
  const tick = isStill ? 0 : Math.max(0, Math.floor(Number(t) || 0));
  let ox = 3;
  let oy = 5;
  let e1 = 5;
  let e2 = 12;
  let shut = false;
  let accentColor = '#3daee9';
  let legs = [[4, 8], [6, 8], [11, 8], [13, 8], [4, 9], [6, 9], [11, 9], [13, 9]];
  let arm = [[15, 4], [16, 4], [15, 5], [16, 5]];
  const acc = [];

  if (pose === 'ready') {
    shut = !isStill && tick % 30 < 2;
  } else if (pose === 'working') {
    e1 = 6;
    e2 = 13;
    const s = isStill ? 0 : tick % 4;
    if (s === 1 || s === 3) {
      oy = 6;
      legs = row8(s === 1 ? [5, 7, 10, 12] : [3, 5, 12, 14]);
    }
    const n = isStill ? 3 : tick % 4;
    const dots = [[9, 2], [12, 2], [15, 2]];
    for (let i = 0; i < n && i < dots.length; i++) acc.push(dots[i]);
  } else if (pose === 'waiting') {
    accentColor = '#f67400';
    if (isStill || tick % 4 < 2) arm = cells(ARM_UP);
    for (let i = 0; i < WAITING_BANG.length; i++) acc.push(WAITING_BANG[i]);
  } else if (pose === 'briefing') {
    accentColor = '#fcfcfc';
    if (isStill || tick % 4 < 2) arm = cells(ARM_UP);
    for (let i = 0; i < BRIEFING_BOARD.length; i++) acc.push(BRIEFING_BOARD[i]);
    acc.push([20 + (isStill ? 1 : (tick >> 1) % 3), 1]);
  } else if (pose === 'done') {
    accentColor = '#27ae60';
    const s = isStill ? 12 : tick % 24;
    if (s < 8) oy = 5 + HOP[s];
    if (s > 0 && s < 7) legs = [[4, 8], [6, 8], [11, 8], [13, 8]];
    if (s >= 7) for (let i = 0; i < DONE_TICK.length; i++) acc.push(DONE_TICK[i]);
  } else if (pose === 'error') {
    accentColor = '#ff6b6b';
    oy = 7;
    legs = [];
    shut = true;
    if (!isStill && tick % 12 === 0) ox = 4;
    else if (!isStill && tick % 12 === 1) ox = 2;
    for (let i = 0; i < ERROR_CROSS.length; i++) acc.push(ERROR_CROSS[i]);
  } else if (pose === 'sleeping') {
    accentColor = '#a1a9b1';
    shut = true;
    const k = isStill ? 1 : Math.floor(tick / 4) % 4;
    if (k < 3) {
      for (let i = 0; i < SLEEP_Z.length; i++) acc.push([18 + k + SLEEP_Z[i][0], 2 - k + SLEEP_Z[i][1]]);
    }
  }
  // Any other pose draws as the reference does: the default body, no accent.

  const body = [];
  const eye = [];
  for (let y = 0; y < 8; y++) {
    const a = (y === 4 || y === 5) ? 1 : 3;
    for (let x = a; x <= 14; x++) {
      const isEye = (x === e1 || x === e2) && (y === 3 || (y === 2 && !shut));
      (isEye ? eye : body).push([x + ox, y + oy]);
    }
  }
  for (let i = 0; i < arm.length; i++) body.push([arm[i][0] + ox, arm[i][1] + oy]);
  for (let i = 0; i < legs.length; i++) body.push([legs[i][0] + ox, legs[i][1] + oy]);

  // The scarf sits on body row 6; the widget paints it in the account's colour.
  const scarfRow = [];
  for (let i = 0; i < SCARF_XS.length; i++) scarfRow.push([SCARF_XS[i] + ox, 6 + oy]);

  return { body: body, eye: eye, accent: cells(acc), accentColor: accentColor, scarfRow: scarfRow, ox: ox, oy: oy };
}

// Poses whose animation the widget drives with its 160 ms timer.
export function needsTimer(pose) {
  return pose === 'working' || pose === 'briefing' || pose === 'waiting';
}
