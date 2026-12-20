// Shared by the office's node tests: the invented scenes (the same ones tools/make_screenshots.py draws), a click-box
// check that measures what Office.qml's MouseArea sees, and a seeded random generator.
import assert from 'node:assert/strict';
import { TAG_STRIP } from '../../package/contents/code/office.mjs';
import { STYLES, STYLE_ORDER } from '../../package/contents/code/styles.mjs';

export const GOLD = '#ffe08a';
export const BLUE = '#5aa9e6';
export { TAG_STRIP, STYLES, STYLE_ORDER };

// One session of `clawd-status sessions`. `agents` is a list of [activity, extra] pairs: `['read']`, `['bash', { waiting: true }]`.
export function sess(id, project, station, extra = {}) {
  const s = {
    session_id: id,
    project,
    station,
    state: extra.state || (['waiting', 'done', 'error', 'ready', 'idle'].includes(station) ? station : 'working'),
    activity: extra.activity || (['think', 'read', 'write', 'bash', 'web'].includes(station) ? station : 'none'),
    detail: 'Detail of ' + project,
    subagents: extra.subagents || 0,
    account: 'account' in extra ? extra.account : { label: 'Personal', color: GOLD },
  };
  if (extra.agents) {
    s.agents = extra.agents.map(([activity, more], i) => ({
      id: id + '-' + (i + 1), type: 'general', activity, detail: activity + ' detail', waiting: false, since: 1000 + i, ...(more || {}),
    }));
    s.subagents = s.agents.length;
  }
  return s;
}

// 4 sessions, 9 subagents: docs-site thinks while its subagents read and run tests, api-server is briefing three, blog waits at
// the door (one of its subagents asked for a permission), sketchbook writes with one subagent searching the web.
export const NORMAL = [
  sess('s1', 'docs-site', 'think', { agents: [['read'], ['read'], ['bash']] }),
  sess('s2', 'api-server', 'meeting', { agents: [['brief'], ['brief'], ['brief']], activity: 'think' }),
  sess('s3', 'blog', 'waiting', { agents: [['write'], ['bash', { waiting: true }]], account: { label: 'Personal', color: GOLD } }),
  sess('s4', 'sketchbook', 'write', { agents: [['web']], account: { label: 'Work', color: BLUE } }),
];

// 6 sessions, 24 subagents.
export const STRESS = [
  sess('s1', 'docs-site', 'think', { agents: [['read'], ['read'], ['bash'], ['bash'], ['write']] }),
  sess('s2', 'api-server', 'meeting', { agents: [['brief'], ['brief'], ['brief'], ['brief']], activity: 'think', account: { label: 'Work', color: BLUE } }),
  sess('s3', 'blog', 'waiting', { agents: [['write'], ['write'], ['read'], ['bash', { waiting: true }]] }),
  sess('s4', 'sketchbook', 'write', { agents: [['web'], ['web'], ['write'], ['read']], account: { label: 'Work', color: BLUE } }),
  sess('s5', 'sandbox', 'bash', { agents: [['bash'], ['bash'], ['bash'], ['think']], account: { label: 'Work', color: BLUE } }),
  sess('s6', 'my-project', 'web', { agents: [['web'], ['read'], ['think']] }),
];

// A small seeded generator, so the random mixes are the same on every run.
export function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---- what covers what: the REAL click box of a Clawd is its sprite plus a TAG_STRIP of 16 px (2 px gap, 14 px name tag) ----

export function spriteBox(o) {
  return { x0: o.left, y0: o.top, x1: o.left + 24 * o.px, y1: o.top + 16 * o.px };
}

export function hitBox(o) {
  const b = spriteBox(o);
  return { x0: b.x0, y0: b.y0, x1: b.x1, y1: b.y1 + TAG_STRIP };
}

// How much of `box` no box in `above` covers, counted on a 1 px grid.
function free(box, above) {
  let seen = 0;
  let total = 0;
  for (let y = box.y0; y < box.y1; y += 1) {
    for (let x = box.x0; x < box.x1; x += 1) {
      total++;
      if (!above.some((a) => x >= a.x0 && x < a.x1 && y >= a.y0 && y < a.y1)) seen++;
    }
  }
  return { seen, total };
}

// The share of entry i's sprite, and of its whole click box, that the click boxes of entries 0..i-1 (the ones drawn above it) leave free.
export function clickable(figures, i) {
  const above = figures.slice(0, i).map(hitBox);
  const sprite = free(spriteBox(figures[i]), above);
  const whole = free(hitBox(figures[i]), above);
  return { sprite: sprite.seen / sprite.total, whole: whole.seen / whole.total, spriteSeen: sprite.seen, spriteTotal: sprite.total, wholeSeen: whole.seen, wholeTotal: whole.total };
}

// The guarantee: every figure inside the scene (name tag too), no two on one spot, at least a third of its sprite and of its whole
// click box uncovered by the boxes above it.
export function checkCrowd(figures, style, label) {
  const keys = new Set();
  figures.forEach((o, i) => {
    const b = spriteBox(o);
    const where = `${label} #${i} ${o.key} (left ${o.left}, top ${o.top}, px ${o.px})`;
    assert.ok(Number.isInteger(o.left) && Number.isInteger(o.top), `${where}: not on whole pixels`);
    assert.ok(b.x0 >= 0 && b.x1 <= style.width, `${where}: outside the scene sideways`);
    assert.ok(b.y0 >= 0 && b.y1 <= style.height, `${where}: sprite outside the scene`);
    assert.ok(hitBox(o).y1 <= style.height, `${where}: name tag outside the scene`);
    assert.ok(o.px === 2 || o.px === 3 || o.px === 4, `${where}: px`);
    const key = o.left + ',' + o.top;
    assert.ok(!keys.has(key), `${where}: ${key} is taken by another Clawd`);
    keys.add(key);
    const c = clickable(figures, i);
    assert.ok(c.spriteSeen * 3 >= c.spriteTotal, `${where}: only ${c.sprite.toFixed(2)} of its sprite is clickable`);
    assert.ok(c.wholeSeen * 3 >= c.wholeTotal, `${where}: only ${c.whole.toFixed(2)} of its click box is free`);
  });
}
