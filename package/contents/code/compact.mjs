// The popup's compact mode: how much to give up so that the popup fits the screen.
//
// The popup for an office style is as tall as its parts: the header and the lines between the sections, the office, the session
// list, the Recently finished line and the Services section. When all of it at full size would not fit the room the screen leaves
// (its height, and its width: the office is as wide as its style), the popup gives up, in this order:
//   1. fewer rows of the session list before it scrolls (3, not 6), and the Services section folded into one line that opens on a click;
//   2. the office drawn at 0.75 of its size (nearest-neighbour, so the pixel art stays crisp: the room's 4 px cells become 3 px cells
//      and a lead's 4 px sprite cells 3 px; the 2 and 3 px cells of the smaller ones are sampled, not drawn on a new grid);
//   3. only when that is still too much, 0.5 (every cell exactly half).
// The first of these with room for the popup and an opened session row is taken, else the first that fits with every row closed, else the last. Plain ECMAScript only: this file is imported from QML (Qt 6 V4
// engine) and from `node --test`.

export const LEVELS = [
  { zoom: 1, rows: 6, folded: false },
  { zoom: 1, rows: 3, folded: true },
  { zoom: 0.75, rows: 3, folded: true },
  { zoom: 0.5, rows: 3, folded: true },
  { zoom: 0.5, rows: 2, folded: true },   // the last resort: two rows in the list (it scrolls), for a small screen with the tokens line reserved
];

// The room a popup needs around it on the screen (its frame, and its gap to the panel it opens from), in px.
export const FRAME_MARGIN = 40;

// What an opened session row takes on top of the popup's collapsed height (its timeline, agents and buttons): the popup has to fit
// the screen with a row open too. At full size the list grows by the whole row (up to about 200 px for an ordinary one); in
// compact mode the list is held to the room that is left, with at least this much beyond its three rows.
export const OPEN_ROW = [200, 80, 80, 80, 80];

// spec: {
//   chrome         the height of everything that does not change with the level: padding, header, lines between sections, spacing
//   officeWidth, officeHeight   the office at full size
//   minWidth       the narrowest the popup's content is (a smaller office is centred on a band of that width)
//   side           the popup's width less the office's (the card's padding)
//   list           { full, compact }: the session list's height at 6 rows and at 3
//   services       { full, folded } the Services section's height unfolded and folded, or null when there are no services
// }
// avail: { width, height } the room the screen leaves, or null/undefined for no limit.
// Returns { index, zoom, rows, folded, compact, width, height, fits, roomy }: `height` is the popup's height with every session row
// closed, `fits` says that and the width are within the screen's, `roomy` that there is room for an opened row (OPEN_ROW) too. The first
// level that is roomy is taken; on a small screen where none is, the first that fits.
export function pickLevel(spec, avail) {
  const limitH = avail && isFinite(Number(avail.height)) && Number(avail.height) > 0 ? Number(avail.height) - FRAME_MARGIN : Infinity;
  const limitW = avail && isFinite(Number(avail.width)) && Number(avail.width) > 0 ? Number(avail.width) - FRAME_MARGIN : Infinity;
  const all = [];
  for (let i = 0; i < LEVELS.length; i++) {
    const lv = LEVELS[i];
    const services = spec.services ? (lv.folded ? spec.services.folded : spec.services.full) : 0;
    const height = spec.chrome + Math.round(spec.officeHeight * lv.zoom) + (lv.rows === 6 ? spec.list.full : lv.rows === 2 && spec.list.tight !== undefined ? spec.list.tight : spec.list.compact) + services;
    const width = Math.max(Math.round(spec.officeWidth * lv.zoom), spec.minWidth || 0) + spec.side;
    all.push({
      index: i, zoom: lv.zoom, rows: lv.rows, folded: lv.folded && !!spec.services, compact: i > 0, width: width, height: height,
      fits: height <= limitH && width <= limitW, roomy: height + OPEN_ROW[i] <= limitH && width <= limitW,
    });
  }
  // the first level with room for an opened row too; else (a small screen) the first that fits with every row closed, and the list
  // takes what room is left when a row opens: the most compact level that fits, scanning from the last; else the smallest. (This keeps the
  // choice monotonic: more room never gives a more compact level. The first roomy level only moves toward the first as the room grows, and
  // a level that is merely the first to fit would not: a more compact level can turn roomy before a less compact one does.)
  for (let i = 0; i < all.length; i++) if (all[i].roomy) return all[i];
  for (let i = all.length - 1; i >= 0; i--) if (all[i].fits) return all[i];
  return all[all.length - 1];
}

// The Services line of compact mode: `2 running · 1 stopped`.
export function servicesSummary(running, stopped) {
  const parts = [];
  if (running > 0) parts.push(running + ' running');
  if (stopped > 0) parts.push(stopped + ' stopped');
  return parts.join(' · ');
}
