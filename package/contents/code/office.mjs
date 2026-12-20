// Placement of the figures in the office, the walks between places, and the sky behind the windows.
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
export const TAG_CHIP_ONLY = 14;        // the width of a tag that is a chip alone
export const TAG_LEAD_MAX = 98;         // the widest tag of a lead: its chip and 12 letters of a project's name
export const TAG_SUB_MAX = 44;          // the widest tag of a subagent
export const TAG_TEXT_X = 15;           // where the text of a tag starts (the chip is 12 px wide, 1 px from the edge)
export const TAG_PAD_RIGHT = 4;
const CHAR_WIDTH = 6.5;                 // px per character of an 11 px label, widest ordinary letters (Office.qml measures the real text)
const LABEL_CHAR_WIDTH = 5.6;           // and of a station label (11 px text; tst_layout.qml measures the real ones)

// --- crowds ---
//
// The k-th figure of a zone stands at the zone's k-th place. The figures are placed in order, as a stack: entry 0 is on top
// (Office.qml gives it the highest z) and each later entry underneath. A figure is drawn only where at least a third of its
// sprite and a third of its whole click box (sprite plus the strip of its name tag, as Office.qml's MouseArea sees it) stay
// uncovered by the click boxes of the figures before it, so it can always be seen, hovered and clicked, and two never share a
// spot. It takes its own place when that holds; if not, the nearest spot where it does: sideways toward the middle of the scene
// 4 px (one grid unit) at a time within `SPAN` steps, then in further rows half a sprite lower or higher (the zone's `grow`),
// inside the floor it stands on. A figure for which no spot is found within its work budget is not drawn: it is counted in the
// overflow (the `+N` badge), and the session list has it. A Clawd keeps its zone's px, so a crowd never changes size.
//
// A subagent's name tag counts too: a spot where its tag would touch the tag of a figure placed before it, or a station label, is
// passed over when another spot of the scan keeps the rule and is clear of both. (A lead is not moved for its tag: its places are
// the room's, and its tag gives way instead, see `tagMax`.)
const VISIBLE_SHARE = 1 / 3; // of a Clawd's box that must stay uncovered
const SCAN_STEP = 4; // px: one grid unit
const SPAN = 40; // steps sideways each way
const MAX_ROWS = 8; // extra rows tried
const BUDGET_LEAD = 200; // spots measured for one lead at most (a lead's row is scanned as far as it ever was)
const BUDGET_SUB = 160; // and for one subagent
const RETRY_BUDGET = 1280; // spots measured in all for the retries of subagents that ask (at another zone, or after an eviction), per call
export { BUDGET_LEAD, BUDGET_SUB, RETRY_BUDGET };

// How the last place() call spent its work (for the tests: the bounds are documented above): spots measured in all (`spots`), the
// most for one lead (`maxLead`) and for one subagent (`maxSub`, a retry counted as its own), and the retries (`retries`).
let measured = 0;
const stats = { spots: 0, maxLead: 0, maxSub: 0, retries: 0 };
export function placeStats() {
  return { spots: stats.spots, maxLead: stats.maxLead, maxSub: stats.maxSub, retries: stats.retries };
}

// The strip below a sprite that is part of its click box, and the height of the tag in it, in the scene's units at the zoom of the
// call (Office.qml draws the tag at its own size, so at a zoom below 1 it is taller in scene units): 16 and 14 at zoom 1.
let strip = TAG_STRIP;
let tagH = TAG_HEIGHT;

// What is placed so far, as flat lists (module-level scratch: a call allocates nothing per candidate spot)
let nBoxes = 0;
const BX0 = [];
const BY0 = [];
const BX1 = [];
const BY1 = [];
let nTags = 0;
const TX0 = [];
const TY0 = [];
const TX1 = [];
const TY1 = [];
const HITS = [];
const XS = [];
const YS0 = [];
const YS1 = [];

// The area of [x0, x1] x [y0, y1] that the boxes listed in HITS[0..m) cover (their union, clipped to it).
function coveredArea(x0, y0, x1, y1, m) {
  if (m === 0) return 0;
  if (m === 1) {
    const i = HITS[0];
    return (Math.min(x1, BX1[i]) - Math.max(x0, BX0[i])) * (Math.min(y1, BY1[i]) - Math.max(y0, BY0[i]));
  }
  let nx = 0;
  for (let k = 0; k < m; k++) {
    const i = HITS[k];
    XS[nx++] = Math.max(x0, BX0[i]);
    XS[nx++] = Math.min(x1, BX1[i]);
  }
  for (let a = 1; a < nx; a++) { // insertion sort of the x edges (a handful)
    const v = XS[a];
    let b = a - 1;
    while (b >= 0 && XS[b] > v) {
      XS[b + 1] = XS[b];
      b--;
    }
    XS[b + 1] = v;
  }
  let area = 0;
  for (let s = 0; s + 1 < nx; s++) {
    const sx0 = XS[s];
    const sx1 = XS[s + 1];
    if (sx1 <= sx0) continue;
    let ny = 0;
    for (let k = 0; k < m; k++) { // the boxes that cross this strip, as intervals of y, sorted by their start
      const i = HITS[k];
      if (BX0[i] > sx0 || BX1[i] < sx1) continue;
      const a0 = Math.max(y0, BY0[i]);
      const a1 = Math.min(y1, BY1[i]);
      let b = ny - 1;
      while (b >= 0 && YS0[b] > a0) {
        YS0[b + 1] = YS0[b];
        YS1[b + 1] = YS1[b];
        b--;
      }
      YS0[b + 1] = a0;
      YS1[b + 1] = a1;
      ny++;
    }
    let covered = 0;
    let reach = -Infinity;
    for (let k = 0; k < ny; k++) {
      const a0 = Math.max(YS0[k], reach);
      if (YS1[k] > a0) covered += YS1[k] - a0;
      if (YS1[k] > reach) reach = YS1[k];
    }
    area += (sx1 - sx0) * covered;
  }
  return area;
}

// Whether the Clawd whose sprite would be at (left, top), `w` x `h`, keeps a third of its sprite and of its box (sprite plus TAG_STRIP) free.
function seen(left, top, w, h, needSprite, needBox) {
  const x1 = left + w;
  const y1 = top + h;
  const yb = y1 + strip;
  let m = 0;
  for (let i = 0; i < nBoxes; i++) if (BX0[i] < x1 && BX1[i] > left && BY0[i] < yb && BY1[i] > top) HITS[m++] = i;
  if (m === 0) return true;
  const boxArea = w * (h + strip);
  // one box that covers more than two thirds of it settles it without the union
  for (let k = 0; k < m; k++) {
    const i = HITS[k];
    if ((Math.min(x1, BX1[i]) - Math.max(left, BX0[i])) * (Math.min(yb, BY1[i]) - Math.max(top, BY0[i])) > boxArea - needBox) return false;
  }
  if (boxArea - coveredArea(left, top, x1, yb, m) < needBox) return false;
  let ms = 0;
  for (let k = 0; k < m; k++) { // the boxes that touch the sprite: the first of them too, in the list
    const i = HITS[k];
    if (BY0[i] < y1) HITS[ms++] = i;
  }
  return ms === 0 || w * h - coveredArea(left, top, x1, y1, ms) >= needSprite;
}

// The widest a figure's tag can be, by what Office.qml caps it at and by the length of its label.
function tagWidth(f, px, chipOnly, zoom) {
  if (zoom < 1) return TAG_CHIP_ONLY / zoom; // every tag is its chip alone, drawn at its own size
  if (f.kind === 'sub' && chipOnly) return TAG_CHIP_ONLY;
  const cap = f.kind === 'lead' ? TAG_LEAD_MAX : TAG_SUB_MAX;
  return Math.min(cap, Math.ceil(TAG_TEXT_X + CHAR_WIDTH * String(f.label).length + TAG_PAD_RIGHT));
}

// The rectangles of a style's station labels (a label's width is estimated: tst_layout.qml measures the real ones).
function labelRects(style) {
  const out = [];
  for (let i = 0; i < style.labels.length; i++) {
    const l = style.labels[i];
    out.push({ x0: l.x, y0: l.y, x1: l.x + Math.ceil(l.text.length * LABEL_CHAR_WIDTH), y1: l.y + 13 });
  }
  return out;
}

// Whether a tag `width` wide under a sprite at (left, top) touches a placed tag (2 px apart at least) or a label.
function tagClear(left, top, px, width, labels) {
  const w = SPRITE_WIDTH * px;
  const x0 = left + Math.round((w - width) / 2);
  const y0 = top + SPRITE_HEIGHT * px + TAG_GAP;
  const x1 = x0 + width;
  const y1 = y0 + tagH;
  for (let i = 0; i < nTags; i++) if (TX0[i] < x1 + 2 && TX1[i] > x0 - 2 && TY0[i] < y1 + 2 && TY1[i] > y0 - 2) return false;
  for (let i = 0; i < labels.length; i++) {
    const l = labels[i];
    if (l.x0 < x1 && l.x1 > x0 && l.y0 < y1 && l.y1 > y0) return false;
  }
  return true;
}

// Where the figure with its place at `slot` (a left edge already inside the scene) and `top` goes, or null: a spot where it
// keeps its third (see above). `avoidTags` (a subagent) prefers, among such spots, one whose tag (`tagW` wide) touches no tag
// or label; the first spot that keeps the third but not that is the second choice, when the budget runs out.
function findSpot(slot, top, px, maxLeft, avoidTags, labels, tagW, style, grow, band, budget) {
  const w = SPRITE_WIDTH * px;
  const h = SPRITE_HEIGHT * px;
  const needSprite = w * h * VISIBLE_SHARE;
  const needBox = w * (h + strip) * VISIBLE_SHARE;
  const rowShift = grow * (h / 2); // toward the free band between the rows
  const inward = slot * 2 > maxLeft ? -1 : 1; // toward the middle of the scene
  let left = 0;
  let second = false;
  let secondLeft = 0;
  let secondTop = 0;
  for (let r = 0; r <= MAX_ROWS; r++) {
    const y = top + r * rowShift;
    if (y < 0 || y + h + strip > style.height) break; // the name tag must stay in the scene too
    if (r > 0 && (y + FEET_ROW * px < band.min || y + FEET_ROW * px > band.max)) break; // stays on its floor
    for (let d = 0; d <= 2 * SPAN; d++) {
      // 0, +1, +2 ... toward the middle, then the other way: slot, slot + inward 4, ..., slot - inward 4, ...
      const step = d <= SPAN ? d : d - SPAN;
      if (d > SPAN) left = slot - inward * step * SCAN_STEP;
      else left = slot + inward * step * SCAN_STEP;
      if (left < 0 || left > maxLeft) continue;
      if (budget <= 0) return second ? { left: secondLeft, top: secondTop } : null;
      budget--;
      measured++;
      if (!seen(left, y, w, h, needSprite, needBox)) continue;
      if (!avoidTags || tagClear(left, y, px, tagW, labels)) return { left: left, top: y };
      if (!second) {
        second = true;
        secondLeft = left;
        secondTop = y;
      }
    }
  }
  return second ? { left: secondLeft, top: secondTop } : null;
}

// The floor (a band of the style) a place with its feet at `feet` is on: the first whose range holds it, else the nearest.
function bandIndex(style, feet) {
  let best = 0;
  let gap = Infinity;
  for (let i = 0; i < style.bands.length; i++) {
    const b = style.bands[i];
    const d = feet < b.min ? b.min - feet : feet > b.max ? feet - b.max : 0;
    if (d < gap) {
      gap = d;
      best = i;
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

// figures: the list from figures.mjs's figuresOf(); style: a style of styles.mjs or its id. `options.zoom` (1, 0.75 or 0.5; default 1) is
// the zoom Office.qml draws the scene at: the click box is the sprite plus the strip of its tag, and the tag is drawn at its own size,
// so at a zoom below 1 the strip is `TAG_GAP + TAG_HEIGHT / zoom` scene units tall (and every tag is its chip alone); the guarantee
// below is measured on that box. Returns
//   { figures, overflow, overflowLeads, overflowSubs, chipOnly }
// `figures` has one entry per figure drawn, the first on top (it gets the highest z): the leads in the order given, then the
// subagents whose session asks for a permission, then the other subagents in the order given (a subagent that asks and was made
// room for only after the rest, see below, stands last, underneath). Each is
//   { key, kind, sid, agentId, station, pose, scarf, label, project, letter, accent, left, top, px, z, tagMode, tagMax }
// where left and top are the sprite's corner in the scene, `tagMode` is 'full' (the tag says the label) or 'chip' (the tag is
// the chip alone: a subagent's tag in a crowded scene) and `tagMax` is how wide its tag may be so that it touches no tag beside it.
// `overflow` is how many figures are not drawn (`overflowLeads` of them leads, `overflowSubs` subagents): the style draws at most
// `maxFigures`, and a figure that has no spot where a third of it stays uncovered is left out. Leads are placed first, so they are
// left out only when the leads alone fill the room.
//
// A figure that needs the user (a lead at the door, a subagent that asks) is drawn in preference to any that does not. A subagent
// that asks is first tried at the door; when the door has no spot it is tried at the zone of its own activity (`workAt`), keeping
// its waiting pose; and when that has none either, the subagent placed last that does not ask (never a lead) is taken out, one
// after another, until the asking one finds the spot that left, or no other is left. The retries and the evictions together measure
// at most RETRY_BUDGET spots in a call; past that an asking subagent that has no spot is counted, as any other would be.
export function place(figures, style, options) {
  const st = typeof style === 'string' || style === undefined || style === null ? styleOf(style) : style;
  const threshold = options && isFinite(Number(options.crowdThreshold)) ? Number(options.crowdThreshold) : officeTheme.crowdThreshold;
  const zoomOption = options ? Number(options.zoom) : 1;
  const zoom = zoomOption > 0 && zoomOption < 1 ? zoomOption : 1;
  const chips = zoom < 1;
  strip = TAG_GAP + TAG_HEIGHT / zoom;
  tagH = TAG_HEIGHT / zoom;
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
  const candidates = ordered.length > st.maxFigures ? ordered.slice(0, st.maxFigures) : ordered;
  const chipOnly = candidates.length > threshold;
  let hiddenLeads = 0;
  for (let i = candidates.length; i < ordered.length; i++) if (ordered[i].kind === 'lead') hiddenLeads++;

  const used = {}; // station + kind -> how many figures already stand in that zone
  const labels = labelRects(st);
  nBoxes = 0;
  nTags = 0;
  measured = 0;
  stats.maxLead = 0;
  stats.maxSub = 0;
  stats.retries = 0;
  const out = [];
  const centres = [];
  const outAt = []; // the station each figure's zone was found by (for an eviction's retry at its zone)
  const outAsks = []; // whether it is a subagent that asks
  let refusedLeads = 0;
  let retryLeft = RETRY_BUDGET;
  const refusedAsking = [];

  // Looks for a spot for `f` in the zone `station` has for its kind (using up a place of it); returns the record to commit, or null.
  function attempt(f, station, budget) {
    const at = zoneOf(st, station, f.kind);
    const z = at.zone;
    const n = used[at.name] || 0;
    used[at.name] = n + 1;
    const slot = slotOf(z, n);
    const w = SPRITE_WIDTH * slot.px;
    const maxLeft = Math.max(0, st.width - w);
    const left0 = Math.max(0, Math.min(slot.cx - w / 2, maxLeft));
    const tagW = tagWidth(f, slot.px, chipOnly, zoom);
    const before = measured;
    const spot = findSpot(left0, slot.feet - FEET_ROW * slot.px, slot.px, maxLeft, f.kind === 'sub', labels, tagW, st, z.grow,
                          st.bands[bandIndex(st, slot.feet)], budget);
    const spent = measured - before;
    if (f.kind === 'lead') stats.maxLead = Math.max(stats.maxLead, spent);
    else stats.maxSub = Math.max(stats.maxSub, spent);
    return spot === null ? { spent: spent, zone: at.name } : { spent: spent, zone: at.name, f: f, station: station, spot: spot, px: slot.px, w: w, tagW: tagW };
  }
  // The click box, not just the sprite: the name tag strip below it takes clicks too.
  function commit(r, asks) {
    const f = r.f;
    const spot = r.spot;
    BX0[nBoxes] = spot.left;
    BY0[nBoxes] = spot.top;
    BX1[nBoxes] = spot.left + r.w;
    BY1[nBoxes] = spot.top + SPRITE_HEIGHT * r.px + strip;
    nBoxes++;
    const tx0 = spot.left + Math.round((r.w - r.tagW) / 2);
    TX0[nTags] = tx0;
    TX1[nTags] = tx0 + r.tagW;
    TY0[nTags] = spot.top + SPRITE_HEIGHT * r.px + TAG_GAP;
    TY1[nTags] = TY0[nTags] + tagH;
    nTags++;
    centres.push(spot.left + r.w / 2);
    outAt.push(r.station);
    outAsks.push(asks);
    out.push({
      key: f.key, kind: f.kind, sid: f.sid, agentId: f.agentId, station: f.station, pose: f.pose, scarf: f.scarf, label: f.label,
      project: f.project, letter: f.letter, accent: f.accent,
      left: spot.left, top: spot.top, px: r.px, z: 0, tagMode: (f.kind === 'sub' && chipOnly) || chips ? 'chip' : 'full', tagMax: 0, natural: r.tagW,
    });
  }

  const retryFull = {}; // zones where a retry found no spot: the next one for that zone is not tried
  for (let i = 0; i < candidates.length; i++) {
    const f = candidates[i];
    const asks = f.kind === 'sub' && f.station === 'waiting';
    let r = attempt(f, f.station, f.kind === 'lead' ? BUDGET_LEAD : BUDGET_SUB);
    if (r.f === undefined && asks && f.workAt && f.workAt !== 'waiting' && retryLeft > 0 && !retryFull[f.workAt]) {
      // the door has no spot: the zone of its own activity, as the figure that asks
      stats.retries++;
      const second = attempt(f, f.workAt, Math.min(BUDGET_SUB, retryLeft));
      retryLeft -= second.spent;
      if (second.f === undefined) retryFull[f.workAt] = true;
      r = second;
    }
    if (r.f === undefined) {
      if (f.kind === 'lead') refusedLeads++;
      else if (asks) refusedAsking.push(f);
      continue;
    }
    commit(r, asks);
  }
  // A subagent that asks has no spot, and others that do not ask are drawn: they give way, the last placed first. (Taking one out
  // frees room and covers nothing that stands after it, so the others keep what they were measured with.)
  for (let q = 0; q < refusedAsking.length; q++) {
    const f = refusedAsking[q];
    while (retryLeft > 0) {
      let last = out.length - 1;
      while (last >= 0 && (out[last].kind === 'lead' || outAsks[last])) last--;
      if (last < 0) break; // only leads and subagents that ask are drawn: there is nothing to give way
      const at = outAt[last];
      for (const arr of [BX0, BY0, BX1, BY1, TX0, TY0, TX1, TY1]) arr.splice(last, 1);
      nBoxes--;
      nTags--;
      out.splice(last, 1);
      centres.splice(last, 1);
      outAt.splice(last, 1);
      outAsks.splice(last, 1);
      const freed = zoneOf(st, at, 'sub').name;
      used[freed] = Math.max(0, (used[freed] || 0) - 1);
      stats.retries++;
      const r = attempt(f, at, Math.min(BUDGET_SUB, retryLeft));
      retryLeft -= r.spent;
      if (r.f !== undefined) {
        commit(r, true);
        break;
      }
    }
  }
  stats.spots = measured;
  // z: the first on top. The tag room: how wide each tag may be so that no two tags beside each other touch (2 px apart at least). A
  // subagent's tag is at most as wide as its label needs (digits are narrower than the estimate), a lead's at most 98 px; two tags on
  // one line whose widest would touch give way: two subagents or two leads each to the distance between their middles less 2 px, and
  // a lead to what a subagent's tag leaves it. (Below zoom 1 every tag is a chip, which cannot give way.)
  const n = out.length;
  const room = [];
  for (let i = 0; i < n; i++) {
    const f = out[i];
    f.z = n - i;
    room.push(f.tagMode === 'chip' ? TAG_CHIP_ONLY : f.kind === 'lead' ? TAG_LEAD_MAX : Math.min(TAG_SUB_MAX, f.natural));
  }
  for (let mixed = 0; mixed < (chips ? 0 : 2); mixed++) { // first the pairs of one kind, then a lead beside a subagent
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = out[i];
        const b = out[j];
        if ((a.kind !== b.kind) !== (mixed === 1)) continue;
        const ya = a.top + SPRITE_HEIGHT * a.px + TAG_GAP;
        const yb = b.top + SPRITE_HEIGHT * b.px + TAG_GAP;
        if (yb >= ya + TAG_HEIGHT + 2 || yb + TAG_HEIGHT + 2 <= ya) continue; // not on the same line
        const dx = Math.abs(centres[i] - centres[j]);
        if ((room[i] + room[j]) / 2 + 2 <= dx) continue; // their tags fit as they are
        if (mixed === 0) {
          room[i] = Math.min(room[i], Math.max(TAG_CHIP_ONLY, Math.floor(dx - 2)));
          room[j] = Math.min(room[j], Math.max(TAG_CHIP_ONLY, Math.floor(dx - 2)));
        } else {
          const lead = a.kind === 'lead' ? i : j;
          const sub = a.kind === 'lead' ? j : i;
          room[lead] = Math.max(TAG_CHIP_ONLY, Math.min(room[lead], Math.floor(2 * (dx - 2) - room[sub])));
          if ((room[lead] + room[sub]) / 2 + 2 > dx) { // still too near: the subagent's tag is its chip alone, the lead's what is left
            room[sub] = TAG_CHIP_ONLY;
            room[lead] = Math.max(TAG_CHIP_ONLY, Math.min(room[lead], Math.floor(2 * (dx - 2) - TAG_CHIP_ONLY)));
          }
        }
      }
    }
  }
  for (let i = 0; i < n; i++) {
    out[i].tagMax = room[i];
    delete out[i].natural;
  }
  const hiddenSubs = ordered.length - out.length - hiddenLeads - refusedLeads;
  return { figures: out, overflow: ordered.length - out.length, overflowLeads: hiddenLeads + refusedLeads, overflowSubs: hiddenSubs, chipOnly: chipOnly };
}

// --- walks ---
//
// A walk from one spot to another is a straight line, unless the style has a lift (`style.lift`: { cx, feet: [one per band] }) and
// the two spots are on different floors: then the Clawd walks to the lift on its floor, rides it (a straight move in the shaft) to
// the other floor and walks out to its spot. `from` and `to` are sprite corners { left, top }; `px` is the size it will have.
// Returns the points to go through in order, the last one being `to`: [{ left, top, ride }], `ride` true for the move in the shaft.
export function route(style, from, to, px) {
  const st = typeof style === 'string' || style === undefined || style === null ? styleOf(style) : style;
  const direct = [{ left: to.left, top: to.top, ride: false }];
  if (!st.lift || st.bands.length < 2) return direct;
  const a = bandIndex(st, from.top + FEET_ROW * px);
  const b = bandIndex(st, to.top + FEET_ROW * px);
  if (a === b) return direct;
  const left = st.lift.cx - 12 * px;
  return [
    { left: left, top: st.lift.feet[a] - FEET_ROW * px, ride: false },
    { left: left, top: st.lift.feet[b] - FEET_ROW * px, ride: true },
    { left: to.left, top: to.top, ride: false },
  ];
}

// The station labels to show when the office is drawn at `zoom` (1, 0.75 or 0.5). The labels are text at their own size, laid at
// the scaled places, so at a smaller zoom they come closer together and meet the art: below 0.75 none is shown; at 0.75 a label is
// left out when it would touch one before it (by its estimated width), a ceiling lamp, or the bottom of the scene. At 1 they are
// all there. Returns [{ x, y, text }] in the style's coordinates.
export function labelsAt(style, zoom) {
  const st = typeof style === 'string' || style === undefined || style === null ? styleOf(style) : style;
  const z = Number(zoom);
  if (!(z < 1)) return st.labels;
  if (z < 0.75) return [];
  const shown = [];
  const sorted = st.labels.slice().sort((a, b) => (a.y - b.y) || (a.x - b.x));
  for (let i = 0; i < sorted.length; i++) {
    const l = sorted[i];
    const x0 = l.x * z;
    const x1 = x0 + Math.ceil(l.text.length * LABEL_CHAR_WIDTH);
    const y0 = l.y * z;
    let clear = y0 + 15 <= st.height * z; // the text is 15 px tall at its own size
    for (let k = 0; k < shown.length && clear; k++) {
      const o = shown[k];
      const ox0 = o.x * z;
      const ox1 = ox0 + Math.ceil(o.text.length * LABEL_CHAR_WIDTH);
      clear = !(ox0 < x1 + 6 && ox1 + 6 > x0 && Math.abs(o.y * z - y0) < 13);
    }
    for (let k = 0; k < st.lamps.length && clear; k++) {
      const lamp = st.lamps[k];
      clear = !(lamp.x0 * z < x1 + 4 && lamp.x1 * z + 4 > x0 && lamp.y0 * z < y0 + 13 && lamp.y1 * z > y0);
    }
    if (clear) shown.push(l);
  }
  return st.labels.filter((l) => shown.indexOf(l) >= 0);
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
