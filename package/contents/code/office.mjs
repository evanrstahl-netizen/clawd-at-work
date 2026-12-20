// Placement of the figures in the office, and the sky behind the windows.
//
// Pure logic for the office in the popup; Office.qml binds it. Plain ECMAScript only: this file is imported from QML (Qt 6 V4
// engine), so no Node or DOM APIs; named exports only. Which figures there are is figures.mjs's, where they may stand is the
// style's (styles.mjs); this file puts one on the other.
import { office as officeTheme } from './theme.mjs';
import { styleOf, slotOf, SPRITE_WIDTH, SPRITE_HEIGHT, FEET_ROW } from './styles.mjs';
import { FALLBACK_STATION } from './figures.mjs';

// A Clawd's click box is its sprite plus this many px below it: the name tag (a 2 px gap and a 14 px tag; the sprite's own
// bottom row is empty, so the tag still stands 6 to 8 px under the feet). Office.qml's delegate is `spriteH + tagStrip` tall
// and its MouseArea fills it (tagStrip = tagGap + tagHeight = 2 + 14 there); keep the two numbers equal. The strip of a
// front-row Clawd ends where the station labels at the bottom of the scene begin.
export const TAG_STRIP = 16;
export const TAG_GAP = 2;               // the space between a sprite's box and its tag
export const TAG_HEIGHT = TAG_STRIP - TAG_GAP;
const TAG_CHIP_ONLY = 14;               // the width of a tag that is a chip alone
const TAG_SUB_MAX = 44;                 // the widest tag of a subagent
const TAG_TEXT_X = 15;                  // where the text of a tag starts (the chip is 12 px wide, 1 px from the edge)
const TAG_PAD_RIGHT = 4;
const CHAR_WIDTH = 6.5;                 // px per character of an 11 px label, widest ordinary letters (Office.qml measures the real text)

// --- crowds ---
//
// The k-th figure of a zone stands at the zone's k-th place. A crowd runs out of places, and out of scene at the edges, and
// clamping every extra Clawd to the edge piled them on one spot. So the figures are placed in order, as a stack: entry 0 is on
// top (Office.qml gives it the highest z) and each later entry underneath. Each one takes its own place when at least a third
// of its box stays uncovered by the click boxes of the entries before it (sprite plus name tag strip, as Office.qml's
// MouseArea sees them), which is also what the first places of a zone always get. When the place does not fit it steps back
// toward the interior of the scene, 4 px (one grid unit) at a time, and when that row is full it moves to a second row, half
// a sprite lower or higher (the zone's `grow`). A Clawd keeps its zone's px, so a crowd never changes size. Plain loops on
// small lists: no allocation of note.
//
// The name tags count too: a spot where the Clawd's tag would touch the tag of one placed before it, or a station label, is
// passed over when another spot of the scan is free of that and meets the third-uncovered rule. (A tag is measured by the
// widest it can be: Office.qml caps a lead's tag at its sprite plus 6 px and a subagent's at 44 px; the chip alone is 14.)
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

// The widest a figure's tag can be, by what Office.qml caps it at and by the length of its label.
function tagWidth(f, px, chipOnly) {
  if (f.kind === 'sub' && chipOnly) return TAG_CHIP_ONLY;
  const cap = f.kind === 'lead' ? Math.min(98, SPRITE_WIDTH * px + 6) : TAG_SUB_MAX;
  return Math.min(cap, Math.ceil(TAG_TEXT_X + CHAR_WIDTH * String(f.label).length + TAG_PAD_RIGHT));
}

// The rectangle a tag takes under a sprite whose box starts at (left, top), `gap` px larger on every side.
function tagRect(left, top, px, width, gap) {
  const w = SPRITE_WIDTH * px;
  const x0 = left + Math.round((w - width) / 2);
  const y0 = top + SPRITE_HEIGHT * px + TAG_GAP;
  return { x0: x0 - gap, y0: y0 - gap, x1: x0 + width + gap, y1: y0 + TAG_HEIGHT + gap };
}

// The rectangles of a style's station labels (a label's width is estimated, 5.6 px a character of an 11 px label: tst_layout.qml measures the real ones).
function labelRects(style) {
  const out = [];
  for (let i = 0; i < style.labels.length; i++) {
    const l = style.labels[i];
    out.push({ x0: l.x, y0: l.y, x1: l.x + Math.ceil(l.text.length * 5.6), y1: l.y + 13 });
  }
  return out;
}

// Where the Clawd with its place at `slot` (a left edge already inside the scene) and `top` goes, given the click boxes in
// `above` (each one sprite plus TAG_STRIP). A third of this Clawd's sprite and a third of its own click box must stay free.
// `tags` are the tags placed before (2 px larger each way) and `labels` the station labels; a spot that also keeps this Clawd's
// tag (`tagW` wide) clear of both is taken first, and the first spot that only meets the area rule when there is none.
function findSpot(slot, top, px, maxLeft, above, tags, labels, tagW, style, grow, band) {
  const w = SPRITE_WIDTH * px;
  const h = SPRITE_HEIGHT * px;
  const need = w * h * VISIBLE_SHARE; // of the sprite
  const needBox = w * (h + TAG_STRIP) * VISIBLE_SHARE; // of the whole click box
  const rowShift = grow * (h / 2); // toward the free band between the rows
  const inward = slot * 2 > maxLeft ? -1 : 1; // toward the middle of the scene
  const taken = {};
  for (let i = 0; i < above.length; i++) taken[above[i].x0 + ',' + above[i].y0] = true;

  let best = null; // the least covered free spot, if nothing reaches `need`
  let fits = null; // the first spot that reaches `need` but whose tag touches another tag or a label
  for (let r = 0; r <= MAX_ROWS; r++) {
    const y = top + r * rowShift;
    if (y < 0 || y + h > style.height) break;
    // The name tag must stay in the scene too (every zone's own row leaves room for it).
    if (y + h + TAG_STRIP > style.height) break;
    if (r > 0 && (y + FEET_ROW * px < band.min || y + FEET_ROW * px > band.max)) break; // stays on its floor
    const lefts = [slot];
    for (let d = SCAN_STEP; slot + inward * d >= 0 && slot + inward * d <= maxLeft; d += SCAN_STEP) lefts.push(slot + inward * d);
    for (let d = SCAN_STEP; slot - inward * d >= 0 && slot - inward * d <= maxLeft; d += SCAN_STEP) lefts.push(slot - inward * d);
    for (let i = 0; i < lefts.length; i++) {
      if (taken[lefts[i] + ',' + y]) continue;
      const sprite = uncoveredArea({ x0: lefts[i], y0: y, x1: lefts[i] + w, y1: y + h }, above);
      const box = uncoveredArea({ x0: lefts[i], y0: y, x1: lefts[i] + w, y1: y + h + TAG_STRIP }, above);
      if (sprite >= need && box >= needBox) {
        const mine = tagRect(lefts[i], y, px, tagW, 0);
        let clear = true;
        for (let k = 0; k < tags.length && clear; k++) clear = !overlaps(mine, tags[k]);
        for (let k = 0; k < labels.length && clear; k++) clear = !overlaps(mine, labels[k]);
        if (clear) return { left: lefts[i], top: y };
        if (fits === null) fits = { left: lefts[i], top: y };
        continue;
      }
      const score = Math.min(sprite / need, box / needBox); // 1 or more means both shares are met
      if (best === null || score > best.area) best = { left: lefts[i], top: y, area: score };
    }
  }
  if (fits !== null) return fits;
  if (best !== null) return { left: best.left, top: best.top };
  return { left: slot, top: top }; // a scene too small for even one row: nothing better exists
}

// The floor (a band of the style) a place with its feet at `feet` is on: the first whose range holds it, else the nearest.
function bandOf(style, feet) {
  let best = style.bands[0];
  let gap = Infinity;
  for (let i = 0; i < style.bands.length; i++) {
    const b = style.bands[i];
    const d = feet < b.min ? b.min - feet : feet > b.max ? feet - b.max : 0;
    if (d < gap) {
      gap = d;
      best = b;
    }
  }
  return best;
}

// The zone a figure of `kind` at `station` uses in `style`, with its name: its own, else (a station the style does not give
// that kind) the meeting table for a subagent and the couch for a lead.
function zoneOf(style, station, kind) {
  const z = style.zones;
  if (Object.prototype.hasOwnProperty.call(z, station) && z[station][kind]) return { zone: z[station][kind], name: station + ':' + kind };
  const name = kind === 'sub' ? 'meeting' : FALLBACK_STATION;
  return { zone: z[name][kind], name: name + ':' + kind };
}

// figures: the list from figures.mjs's figuresOf(); style: a style of styles.mjs or its id. Returns
//   { figures, overflow, chipOnly }
// `figures` has one entry per figure drawn, the first on top (it gets the highest z): the leads in the order given, then the
// subagents whose session asks for a permission first, then the other subagents in the order given. Each is
//   { key, kind, sid, agentId, station, pose, scarf, label, project, letter, accent, left, top, px, z, tagMode }
// where left and top are the sprite's corner in the scene and `tagMode` is 'full' (the tag says the label) or 'chip' (the tag
// is the chip alone: a subagent's tag in a crowded scene). `overflow` is how many figures are left out because the style draws
// at most `maxFigures`; `chipOnly` says whether the scene counts as crowded.
export function place(figures, style, options) {
  const st = typeof style === 'string' || style === undefined || style === null ? styleOf(style) : style;
  const threshold = options && isFinite(Number(options.crowdThreshold)) ? Number(options.crowdThreshold) : officeTheme.crowdThreshold;
  const list = figures || [];
  const leads = [];
  const asking = [];
  const others = [];
  for (let i = 0; i < list.length; i++) {
    if (list[i].kind === 'lead') leads.push(list[i]);
    else if (list[i].station === 'waiting') asking.push(list[i]);
    else others.push(list[i]);
  }
  const ordered = leads.concat(asking, others);
  const drawn = ordered.length > st.maxFigures ? ordered.slice(0, st.maxFigures) : ordered;
  const chipOnly = drawn.length > threshold;

  const used = {}; // station + kind -> how many figures already stand in that zone
  const above = []; // click boxes of the entries placed so far
  const tags = []; // their tags, 2 px larger each way
  const labels = labelRects(st);
  const out = [];
  for (let i = 0; i < drawn.length; i++) {
    const f = drawn[i];
    const at = zoneOf(st, f.station, f.kind);
    const z = at.zone;
    const n = used[at.name] || 0;
    used[at.name] = n + 1;
    const slot = slotOf(z, n);
    const w = SPRITE_WIDTH * slot.px;
    const maxLeft = Math.max(0, st.width - w);
    const left0 = Math.max(0, Math.min(slot.cx - w / 2, maxLeft));
    const tagW = tagWidth(f, slot.px, chipOnly);
    const spot = findSpot(left0, slot.feet - FEET_ROW * slot.px, slot.px, maxLeft, above, tags, labels, tagW, st, z.grow, bandOf(st, slot.feet));
    tags.push(tagRect(spot.left, spot.top, slot.px, tagW, 2));
    // The click box, not just the sprite: the name tag strip below it takes clicks too.
    above.push({ x0: spot.left, y0: spot.top, x1: spot.left + w, y1: spot.top + SPRITE_HEIGHT * slot.px + TAG_STRIP });
    out.push({
      key: f.key, kind: f.kind, sid: f.sid, agentId: f.agentId, station: f.station, pose: f.pose, scarf: f.scarf, label: f.label,
      project: f.project, letter: f.letter, accent: f.accent,
      left: spot.left, top: spot.top, px: slot.px, z: drawn.length - i,
      tagMode: f.kind === 'sub' && chipOnly ? 'chip' : 'full',
    });
  }
  return { figures: out, overflow: ordered.length - drawn.length, chipOnly: chipOnly };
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

// The sky of a ribbon window (a low, wide opening of w x h px, both multiples of 4): rectangles in px, relative to the opening, in drawing
// order, coloured for `skyNow` (a result of sky()). The shipped, tall window has its sky in skyparts.js; this draws the same pieces
// (two bands of sky, clouds by day, the sun or moon, stars by night, a skyline with its lit windows) scaled to the opening, then the
// mullions every 14 cells. Each is { x, y, w, h, color, opacity }.
export function ribbonRects(w, h, skyNow) {
  const u = 4;
  const cols = Math.max(1, Math.round(Number(w) / u));
  const rows = Math.max(1, Math.round(Number(h) / u));
  const out = [];
  const add = (x, y, rw, rh, color, opacity) => {
    const x0 = Math.max(0, x);
    const y0 = Math.max(0, y);
    const x1 = Math.min(cols, x + rw);
    const y1 = Math.min(rows, y + rh);
    if (x1 > x0 && y1 > y0 && opacity > 0) out.push({ x: x0 * u, y: y0 * u, w: (x1 - x0) * u, h: (y1 - y0) * u, color: color, opacity: opacity });
  };
  const sk = skyNow || sky(new Date());
  const split = Math.ceil(rows * 0.55);
  add(0, 0, cols, rows, sk.sky, 1);
  add(0, split, cols, rows - split, sk.sky2, 1);
  // clouds, the sun or moon (placed as in the shipped window, scaled), stars
  add(2, 1, 6, 2, '#fcfcfc', sk.dayOp);
  add(4, 0, 3, 1, '#fcfcfc', sk.dayOp);
  const ox = Math.round(((sk.orbX - 173) / 16) * (cols - 4));
  const oy = Math.round(((sk.orbY - 9) / 18) * (rows - 4));
  add(ox, oy, 4, 4, sk.orb, 1);
  add(ox + 2, oy, 2, 2, sk.sky, sk.nightOp);            // the moon's bite
  for (const [sx, sy] of [[3, 2], [Math.round(cols * 0.35), 4], [Math.round(cols * 0.6), 1], [Math.round(cols * 0.85), 5]]) add(sx, sy, 1, 1, '#fcfcfc', sk.nightOp);
  // the skyline: buildings along the bottom, a few lit windows
  const heights = [3, 5, 2, 4, 5, 3];
  const widths = [4, 3, 5, 4, 3, 5];
  let bx = 0;
  for (let i = 0; bx < cols; i++) {
    const bw = Math.min(widths[i % 6], cols - bx);
    const bh = Math.max(2, Math.min(rows - 3, heights[i % 6] * Math.ceil(rows / 12)));
    add(bx, rows - bh, bw, bh, sk.bld, 1);
    if (bw >= 3 && bh >= 3) add(bx + 1, rows - bh + 1, 1, 1, '#ffe08a', sk.litOp);
    bx += bw + 1;
  }
  for (let mx = 13; mx < cols - 1; mx += 14) add(mx, 0, 1, rows, '#8a939d', 1);
  return out;
}
