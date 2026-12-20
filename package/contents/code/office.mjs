// Placement of Clawds in the office, and the sky behind the window.
//
// Pure logic for the office in the popup; Office.qml binds it. Plain ECMAScript only:
// this file is imported from QML (Qt 6 V4 engine), so no Node or DOM APIs, and the only
// import is the colour table next to it; named exports only.
import { colors } from './theme.mjs';

// station -> [pose, left, top]. Back row (top 184) draws at 3 px per sprite pixel,
// front row (top > 250) at 4 px, as in the design reference (docs/reference/Office.dc.html).
const STATIONS = {
  think: ['working', 88, 184],
  read: ['working', 240, 184],
  write: ['working', 376, 184],
  bash: ['working', 576, 184],
  web: ['working', 688, 184],
  meeting: ['briefing', 400, 304],
  waiting: ['waiting', 40, 304],
  ready: ['ready', 148, 304],
  done: ['done', 512, 304],
  error: ['error', 616, 316],
  idle: ['sleeping', 720, 284],
};
// A station name that is missing or unknown sits on the couch, the quietest place.
const FALLBACK_STATION = 'idle';

const SPRITE_WIDTH = 24; // grid cells
const SPRITE_HEIGHT = 16; // grid cells
const SCENE_HEIGHT = 400;
// A Clawd's click box is its sprite plus this many px below it: the name tag (a 2 px gap and a 14 px tag; the
// sprite's own bottom row is empty, so the tag still stands 6 to 8 px under the feet). Office.qml's delegate is
// `spriteH + tagStrip` tall and its MouseArea fills it (tagStrip = tagGap + tagHeight = 2 + 14 there); keep the two
// numbers equal. The strip of a front-row Clawd ends at y = 384, where the station labels at the bottom of the scene begin.
const TAG_STRIP = 16;
const MINI_FIRST_LEFT = 252;
const MINI_STEP = 50;
const MINI_TOP = 336;
const MINI_MAX = 3;
const SHORT_LENGTH = 12;
const OTHER_COLOR = colors.otherAccount; // an account that is not in accounts.json
const HEX_COLOR = /^#[0-9a-fA-F]{6}$/; // the only colour spelling the scarf accepts (accounts.json can hold anything)

function hasStation(name) {
  return Object.prototype.hasOwnProperty.call(STATIONS, name);
}

// --- crowds ---
//
// The n-th Clawd at a station would stand n steps from it (+80 px in the back row, -100 px in the front row),
// but a crowd runs out of scene at the edges, and clamping every extra Clawd to the edge piled them on one
// spot. So the list is placed in order, as a stack: entry 0 is on top (Office.qml gives it the highest z) and
// each later entry underneath. Each one takes its own slot when at least a third of its box stays uncovered
// by the click boxes of the entries before it (sprite plus name tag strip, as Office.qml's MouseArea sees them),
// which is also what the first and second Clawd at a station always get. When the
// slot does not fit it steps back toward the interior of the scene, 4 px (one grid unit) at a time, and when
// that row is full it moves to a second row, half a sprite lower (back row) or higher (front row). A Clawd
// keeps the station's px, so a crowd never changes size. Plain loops on small lists: no allocation of note.
const VISIBLE_SHARE = 1 / 3; // of a Clawd's box that must stay uncovered
const SCAN_STEP = 4; // px: one grid unit
const MAX_ROWS = 8; // extra rows tried before the least covered spot is taken

function overlaps(a, b) {
  return a.x0 < b.x1 && a.x1 > b.x0 && a.y0 < b.y1 && a.y1 > b.y0;
}

// Area of `box` that none of `above` covers (the rectangles of the Clawds drawn on top of it).
function uncoveredArea(box, above) {
  const hits = [];
  for (let i = 0; i < above.length; i++) if (overlaps(box, above[i])) hits.push(above[i]);
  if (hits.length === 0) return (box.x1 - box.x0) * (box.y1 - box.y0);
  const xs = [box.x0, box.x1];
  const ys = [box.y0, box.y1];
  for (let i = 0; i < hits.length; i++) {
    xs.push(Math.max(box.x0, Math.min(box.x1, hits[i].x0)), Math.max(box.x0, Math.min(box.x1, hits[i].x1)));
    ys.push(Math.max(box.y0, Math.min(box.y1, hits[i].y0)), Math.max(box.y0, Math.min(box.y1, hits[i].y1)));
  }
  xs.sort((a, b) => a - b);
  ys.sort((a, b) => a - b);
  let area = 0;
  for (let xi = 0; xi + 1 < xs.length; xi++) {
    for (let yi = 0; yi + 1 < ys.length; yi++) {
      const cx = (xs[xi] + xs[xi + 1]) / 2;
      const cy = (ys[yi] + ys[yi + 1]) / 2;
      let covered = false;
      for (let k = 0; k < hits.length && !covered; k++) {
        covered = cx >= hits[k].x0 && cx < hits[k].x1 && cy >= hits[k].y0 && cy < hits[k].y1;
      }
      if (!covered) area += (xs[xi + 1] - xs[xi]) * (ys[yi + 1] - ys[yi]);
    }
  }
  return area;
}

// Where the Clawd with its slot at `slot` (already inside the scene) goes, given the click boxes in `above`
// (each one sprite plus TAG_STRIP). A third of this Clawd's sprite and a third of its own click box must stay free.
function findSpot(slot, top, px, maxLeft, above, sceneHeight) {
  const w = SPRITE_WIDTH * px;
  const h = SPRITE_HEIGHT * px;
  const need = w * h * VISIBLE_SHARE; // of the sprite
  const needBox = w * (h + TAG_STRIP) * VISIBLE_SHARE; // of the whole click box
  const rowShift = (top > 250 ? -1 : 1) * (h / 2); // toward the free band between the two rows
  const inward = slot * 2 > maxLeft ? -1 : 1; // toward the middle of the scene
  const taken = {};
  for (let i = 0; i < above.length; i++) taken[above[i].x0 + ',' + above[i].y0] = true;

  let best = null; // the least covered free spot, if nothing reaches `need`
  for (let row = 0; row <= MAX_ROWS; row++) {
    const y = top + row * rowShift;
    if (y < 0 || y + h > sceneHeight) break;
    // The name tag must stay in the scene too (every station's own row leaves room for it).
    if (y + h + TAG_STRIP > sceneHeight) break;
    const lefts = [slot];
    for (let d = SCAN_STEP; slot + inward * d >= 0 && slot + inward * d <= maxLeft; d += SCAN_STEP) lefts.push(slot + inward * d);
    for (let d = SCAN_STEP; slot - inward * d >= 0 && slot - inward * d <= maxLeft; d += SCAN_STEP) lefts.push(slot - inward * d);
    for (let i = 0; i < lefts.length; i++) {
      if (taken[lefts[i] + ',' + y]) continue;
      const sprite = uncoveredArea({ x0: lefts[i], y0: y, x1: lefts[i] + w, y1: y + h }, above);
      const box = uncoveredArea({ x0: lefts[i], y0: y, x1: lefts[i] + w, y1: y + h + TAG_STRIP }, above);
      if (sprite >= need && box >= needBox) return { left: lefts[i], top: y };
      const score = Math.min(sprite / need, box / needBox); // 1 or more means both shares are met
      if (best === null || score > best.area) best = { left: lefts[i], top: y, area: score };
    }
  }
  if (best !== null) return { left: best.left, top: best.top };
  return { left: slot, top: top }; // a scene too small for even one row: nothing better exists
}

// sessions: the array from `clawd-status sessions`, most urgent first. Returns one
// entry per session, in the same order. The first entry is the one drawn on top.
export function place(sessions, sceneWidth = 820) {
  const width = isFinite(Number(sceneWidth)) ? Number(sceneWidth) : 820;
  const used = {}; // station -> how many Clawds already stand there
  let minisGiven = false; // only the first meeting session draws minis
  const out = [];
  const above = []; // click boxes of the entries placed so far
  const list = sessions || [];
  for (let i = 0; i < list.length; i++) {
    const s = list[i];
    const station = hasStation(s.station) ? s.station : FALLBACK_STATION;
    const spec = STATIONS[station];
    const front = spec[2] > 250;
    const px = front ? 4 : 3;
    const n = used[station] || 0;
    used[station] = n + 1;
    // The n-th Clawd at a station steps +80 px (back row) or -100 px (front row), kept on the scene;
    // findSpot moves it on when that spot would hide it.
    const maxLeft = Math.max(0, width - SPRITE_WIDTH * px);
    const slot = Math.max(0, Math.min(spec[1] + n * (front ? -100 : 80), maxLeft));
    const spot = findSpot(slot, spec[2], px, maxLeft, above, SCENE_HEIGHT);
    // The click box, not just the sprite: the name tag strip below it takes clicks too.
    above.push({ x0: spot.left, y0: spot.top, x1: spot.left + SPRITE_WIDTH * px, y1: spot.top + SPRITE_HEIGHT * px + TAG_STRIP });
    const left = spot.left;
    const top = spot.top;

    const minis = [];
    if (station === 'meeting' && !minisGiven) {
      minisGiven = true;
      const subs = Math.max(0, Math.min(MINI_MAX, Math.floor(Number(s.subagents) || 0)));
      for (let k = 0; k < subs; k++) minis.push({ left: MINI_FIRST_LEFT + MINI_STEP * k, top: MINI_TOP });
    }

    out.push({
      session_id: s.session_id,
      left: left,
      top: top,
      px: px,
      pose: spec[0],
      scarf: s.account && typeof s.account.color === 'string' && HEX_COLOR.test(s.account.color) ? s.account.color : OTHER_COLOR,
      short: String(s.project === undefined || s.project === null ? '' : s.project).slice(0, SHORT_LENGTH),
      minis: minis,
    });
  }
  return out;
}

// The window's sky for the local time of `date` (now when omitted). Values are the
// SKY table of the design reference, docs/reference/Office.dc.html. Boundaries are inclusive at the start:
// dawn from 05:30, day from 08:00, dusk from 17:00, night from 20:00 to 05:30.
const SKY = {
  night: { sky: '#0c1b33', sky2: '#0c1b33', orb: '#ffe08a', orbX: 186, orbY: 12, nightOp: 1, dayOp: 0, litOp: 1, bld: '#16284a' },
  dawn: { sky: '#5a6fa8', sky2: '#f2a65a', orb: '#ffd27a', orbX: 175, orbY: 20, nightOp: 0, dayOp: 0, litOp: 0.6, bld: '#3a3f66' },
  day: { sky: '#5aa9e6', sky2: '#a8d8f8', orb: '#ffe08a', orbX: 185, orbY: 11, nightOp: 0, dayOp: 1, litOp: 0, bld: '#5f7896' },
  dusk: { sky: '#4a3f7a', sky2: '#e8734a', orb: '#ffb347', orbX: 188, orbY: 21, nightOp: 0, dayOp: 0, litOp: 1, bld: '#2b2548' },
};

export function sky(date) {
  let d = date === undefined ? new Date() : new Date(date);
  if (isNaN(d.getTime())) d = new Date(); // an invalid date reads as now rather than as dusk
  const minutes = d.getHours() * 60 + d.getMinutes(); // whole minutes: seconds never move a boundary
  const phase = minutes < 330 || minutes >= 1200 ? 'night'
    : minutes < 480 ? 'dawn'
    : minutes < 1020 ? 'day'
    : 'dusk';
  const v = SKY[phase];
  return {
    phase: phase, sky: v.sky, sky2: v.sky2, orb: v.orb, orbX: v.orbX, orbY: v.orbY,
    nightOp: v.nightOp, dayOp: v.dayOp, litOp: v.litOp, bld: v.bld,
  };
}
