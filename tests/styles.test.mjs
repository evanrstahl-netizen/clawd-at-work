// Tests for package/contents/code/styles.mjs: every office style is complete and consistent (sizes, room file, windows, labels,
// a zone for every station and kind), has room for the capacity it declares, and holds the scenes of the screenshots, a full
// house and seeded random mixes with the same guarantee: nothing outside the scene, no two Clawds on one spot, and at least a
// third of every Clawd's sprite and of its whole click box uncovered.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { place } from '../package/contents/code/office.mjs';
import { figuresOf, track } from '../package/contents/code/figures.mjs';
import {
  STYLES, STYLE_ORDER, DEFAULT_STYLE, TALL_WINDOW, styleOf, styleList, capacity, slotOf, SPRITE_WIDTH,
} from '../package/contents/code/styles.mjs';
import { sess, NORMAL, STRESS, mulberry32, checkCrowd, spriteBox, hitBox } from './helpers/office_scenes.mjs';

const IMAGES = fileURLToPath(new URL('../package/contents/images/', import.meta.url));
const LEAD_STATIONS = ['think', 'read', 'write', 'bash', 'web', 'meeting', 'waiting', 'ready', 'done', 'error', 'idle'];
const SUB_STATIONS = ['think', 'read', 'write', 'bash', 'web', 'meeting', 'waiting'];
// the fewest of the 40 figures of the "forty" scene that a style must draw (the rest is counted, never piled up)
const MIN_OF_FORTY = { open: 40, classic: 34, wide: 40, floors: 38 };

function placed(sessions, style) {
  return place(figuresOf(sessions, track(undefined, sessions)), style);
}

// A bare figure, for filling one zone without going through the sessions.
function bare(station, kind, i) {
  return {
    key: `${kind}:${station}:${i}`, kind, sid: 's' + i, agentId: kind === 'sub' ? 'a' + i : '', station,
    pose: 'working', scarf: '#ffe08a', label: 'x' + i, project: 'x', letter: 'A', accent: '#ff6fb1',
  };
}

test('the styles: ids, order, default, picker entries', () => {
  assert.deepEqual(Object.keys(STYLES).sort(), STYLE_ORDER.slice().sort());
  for (const id of STYLE_ORDER) assert.equal(STYLES[id].id, id);
  assert.ok(STYLE_ORDER.includes(DEFAULT_STYLE));
  assert.equal(styleOf(DEFAULT_STYLE).id, DEFAULT_STYLE);
  for (const bad of [undefined, null, '', 'nope', '__proto__', 'constructor', 7, {}]) assert.equal(styleOf(bad).id, DEFAULT_STYLE, String(bad));
  assert.deepEqual(styleList().map((s) => s.id), STYLE_ORDER);
  for (const s of styleList()) assert.ok(s.name.length > 0 && s.summary.length > 0 && s.name.length <= 16, s.id);
  assert.equal(new Set(styleList().map((s) => s.name)).size, STYLE_ORDER.length);
});

for (const id of STYLE_ORDER) {
  const style = STYLES[id];

  test(`${id}: size on the 4 px grid, a room image that exists, windows, lamps, labels, door and badge inside the scene`, () => {
    assert.ok(style.width % 4 === 0 && style.height % 4 === 0, 'the size is on the grid');
    assert.ok(style.width >= 820 && style.width <= 1280 && style.height >= 400 && style.height <= 672);
    assert.match(style.room, /^[a-z0-9-]+\.svg$/);
    assert.ok(existsSync(IMAGES + style.room), `${style.room} is not in package/contents/images`);
    assert.ok(style.windows.length >= 1);
    for (const w of style.windows) {
      assert.ok(w.kind === 'tall' || w.kind === 'ribbon', 'window kind');
      assert.ok([w.x, w.y, w.w, w.h].every((v) => v % 4 === 0), 'window on the grid');
      assert.ok(w.x >= 0 && w.y >= 0 && w.x + w.w <= style.width && w.y + w.h <= style.height, 'window inside the scene');
      if (w.kind === 'tall') assert.deepEqual([w.w, w.h], [TALL_WINDOW.w, TALL_WINDOW.h], 'a tall window is the shipped one');
    }
    for (const l of style.lamps) assert.ok(l.x0 >= 0 && l.x1 <= style.width && l.x1 > l.x0, 'lamp');
    assert.ok(style.labels.length >= 5);
    const seen = new Set();
    for (const l of style.labels) {
      assert.ok(Number.isInteger(l.x) && Number.isInteger(l.y) && l.x >= 0 && l.y >= 0 && l.x < style.width && l.y + 13 <= style.height, `label '${l.text}'`);
      assert.ok(l.text.length > 0 && !seen.has(l.text), `label '${l.text}' is repeated`);
      seen.add(l.text);
    }
    assert.ok(style.door.cx > 0 && style.door.feet > 0 && style.door.feet + 16 <= style.height);
    assert.ok(style.badge.x >= 0 && style.badge.y >= 0 && style.badge.x + 40 <= style.width && style.badge.y + 16 <= style.height);
    assert.ok(Number.isInteger(style.maxFigures) && style.maxFigures >= 30 && style.maxFigures <= 40);
    assert.ok(style.bands.length >= 1);
    for (const b of style.bands) assert.ok(Number.isInteger(b.min) && Number.isInteger(b.max) && b.min > 0 && b.max > b.min && b.max <= style.height, 'a floor band');
    for (const l of style.lamps) assert.ok(Number.isInteger(l.y0) && l.y1 > l.y0, 'a lamp has its y range');
  });

  test(`${id}: a zone for every station and kind, each with places on the floor, in the scene and of a legal size`, () => {
    for (const st of LEAD_STATIONS) assert.ok(style.zones[st] && style.zones[st].lead, `${st} lead`);
    for (const st of SUB_STATIONS) assert.ok(style.zones[st].sub, `${st} sub`);
    for (const st of Object.keys(style.zones)) {
      for (const kind of Object.keys(style.zones[st])) {
        const z = style.zones[st][kind];
        const where = `${id} ${st} ${kind}`;
        assert.ok(z.grow === 1 || z.grow === -1, `${where}: grow`);
        assert.ok(z.rows.length >= 1);
        assert.ok(capacity(z) >= 1, `${where}: capacity`);
        // the largest zones: the loft's writing benches have 30 places
        assert.ok(capacity(z) <= 32, `${where}: capacity ${capacity(z)}`);
        for (let k = 0; k < capacity(z); k++) {
          const s = slotOf(z, k);
          assert.ok(Number.isInteger(s.cx) && Number.isInteger(s.feet), `${where}: place ${k}`);
          assert.ok([2, 3, 4].includes(s.px), `${where}: px`);
          if (kind === 'sub') assert.ok(s.px <= 3, `${where}: a subagent is drawn smaller than a lead`);
          const top = s.feet - 15 * s.px;
          assert.ok(top >= 0 && top + 16 * s.px + 16 <= style.height, `${where}: place ${k} leaves the scene`);
          assert.ok(style.bands.some((b) => s.feet >= b.min && s.feet <= b.max), `${where}: place ${k} (feet ${s.feet}) is on no floor`);
        }
      }
    }
  });

  // A zone's declared capacity: that many figures alone in the scene each stand exactly at a place, and keep a third uncovered.
  for (const kind of ['lead', 'sub']) {
    for (const st of kind === 'lead' ? LEAD_STATIONS : SUB_STATIONS) {
      test(`${id}: ${kind} zone ${st} holds its capacity at its places`, () => {
        const z = style.zones[st][kind];
        const n = capacity(z);
        const figs = Array.from({ length: n }, (_, i) => bare(st, kind, i));
        const out = place(figs, style);
        assert.equal(out.figures.length, n);
        assert.equal(out.overflow, 0);
        checkCrowd(out.figures, style, `${id} ${st} ${kind}`);
        out.figures.forEach((f, i) => {
          const s = slotOf(z, i);
          const w = SPRITE_WIDTH * s.px;
          const left = Math.max(0, Math.min(s.cx - w / 2, style.width - w));
          assert.deepEqual([f.left, f.top, f.px], [left, s.feet - 15 * s.px, s.px], `${id} ${st} ${kind} place ${i} is moved from its place`);
        });
        // one more than the capacity still gets a spot of its own
        const more = place(figs.concat([bare(st, kind, n)]), style);
        checkCrowd(more.figures, style, `${id} ${st} ${kind} +1`);
      });
    }
  }

  test(`${id}: a full house (every zone at capacity, up to the cap) keeps the guarantee`, () => {
    const figs = [];
    for (const st of LEAD_STATIONS) for (let i = 0; i < capacity(style.zones[st].lead); i++) figs.push(bare(st, 'lead', figs.length));
    for (const st of SUB_STATIONS) for (let i = 0; i < capacity(style.zones[st].sub); i++) figs.push(bare(st, 'sub', figs.length));
    const out = place(figs, style);
    assert.equal(out.figures.length + out.overflow, figs.length);
    assert.ok(out.figures.length <= style.maxFigures);
    assert.ok(out.figures.length >= Math.min(figs.length, style.maxFigures) - 4, `${id}: ${out.figures.length} of ${figs.length} drawn at a full house`);
    checkCrowd(out.figures, style, `${id} full house`);
  });

  test(`${id}: the normal scene (4 sessions, 9 subagents) is drawn whole, uncrowded, with full tags`, () => {
    const out = placed(NORMAL, style);
    assert.equal(out.figures.length, 13);
    assert.equal(out.overflow, 0);
    assert.equal(out.chipOnly, false);
    checkCrowd(out.figures, style, `${id} normal`);
    // the lead of api-server is in the meeting room with its three subagents; the briefed ones are at the table, the others at their stations
    const by = Object.fromEntries(out.figures.map((f) => [f.key, f]));
    assert.equal(by['L:s2'].station, 'meeting');
    for (const k of ['S:s2:s2-1', 'S:s2:s2-2', 'S:s2:s2-3']) assert.equal(by[k].station, 'meeting');
    assert.equal(by['S:s3:s3-2'].station, 'waiting');
    assert.equal(by['S:s1:s1-1'].station, 'read');
  });

  test(`${id}: the stress scene (6 sessions, 24 subagents) is drawn whole, crowded, with chip-only subagent tags`, () => {
    const out = placed(STRESS, style);
    assert.equal(out.figures.length, 30);
    assert.equal(out.overflow, 0);
    assert.equal(out.chipOnly, true);
    checkCrowd(out.figures, style, `${id} stress`);
  });

  test(`${id}: 40 figures: the room holds them or counts what it cannot; over 40 only the cap is drawn and the rest are counted`, () => {
    const sessions = [];
    for (let i = 0; i < 8; i++) sessions.push(sess('s' + i, 'proj-' + i, ['think', 'read', 'write', 'bash', 'web', 'waiting', 'done', 'idle'][i], { agents: Array.from({ length: 4 }, (_, k) => [['read', 'write', 'bash', 'web', 'think'][(i + k) % 5]]) }));
    const forty = placed(sessions, style);
    assert.equal(forty.figures.length + forty.overflow, 40);
    assert.ok(forty.figures.length >= MIN_OF_FORTY[id], `${id}: only ${forty.figures.length} of 40 are drawn`);
    assert.equal(forty.overflowLeads, 0, 'every lead is drawn');
    checkCrowd(forty.figures, style, `${id} 40`);
    sessions.push(sess('s9', 'proj-9', 'read', { agents: Array.from({ length: 14 }, () => ['read']) }));
    const over = placed(sessions, style);
    assert.ok(over.figures.length <= style.maxFigures);
    assert.equal(over.figures.length + over.overflow, 40 + 15);
    assert.equal(over.overflowLeads, 0, 'every lead is drawn');
    assert.equal(over.figures.filter((f) => f.kind === 'lead').length, 9);
    checkCrowd(over.figures, style, `${id} over the cap`);
  });

  test(`${id}: seeded random mixes (leads and subagents at every station, some at the door) keep the guarantee`, () => {
    const stations = LEAD_STATIONS.concat(['sideways']);
    const activities = ['brief', 'think', 'read', 'write', 'bash', 'web'];
    const rand = mulberry32(20261220 + id.length);
    for (let run = 0; run < 150; run++) {
      const n = 1 + Math.floor(rand() * 9);
      const sessions = [];
      for (let i = 0; i < n; i++) {
        const agents = [];
        for (let k = Math.floor(rand() * 8); k > 0; k--) agents.push([activities[Math.floor(rand() * activities.length)], { waiting: rand() < 0.15 }]);
        sessions.push(sess('s' + i, 'proj-' + i, stations[Math.floor(rand() * stations.length)], { agents }));
      }
      checkCrowd(placed(sessions, style).figures, style, `${id} mix ${run}`);
    }
  });

  // ---- adversarial: whatever is thrown at a style, every figure that is drawn keeps a third of its sprite and of its whole click box
  // uncovered by the boxes above it (measured on the real boxes, exactly), the rest are counted, and it takes a few milliseconds ----

  function adversarial(label, sessions) {
    const total = sessions.reduce((n, s) => n + 1 + (s.agents ? s.agents.length : 0), 0);
    const figs = figuresOf(sessions, track(undefined, sessions));
    place(figs, style);
    const t0 = process.hrtime.bigint();
    const out = place(figs, style);
    const ms = Number(process.hrtime.bigint() - t0) / 1e6;
    assert.equal(out.figures.length + out.overflow, total, `${id} ${label}: every figure is drawn or counted`);
    assert.equal(out.overflow, out.overflowLeads + out.overflowSubs, `${id} ${label}`);
    assert.ok(out.figures.length <= style.maxFigures, `${id} ${label}: more than the cap is drawn`);
    checkCrowd(out.figures, style, `${id} ${label}`);
    // the leads come before the subagents, and a subagent that asks comes before the others
    const kinds = out.figures.map((f) => f.kind).join('').replace(/l/g, 'L');
    assert.ok(/^(lead)*(sub)*$/.test(out.figures.map((f) => f.kind).join('')), `${id} ${label}: order ${kinds}`);
    assert.ok(ms < 15, `${id} ${label}: place() took ${ms.toFixed(1)} ms`);
    return out;
  }

  test(`${id}: adversarial: 40 at one station, every station, as leads and as subagents`, () => {
    for (const st of LEAD_STATIONS) {
      adversarial(`40 leads at ${st}`, Array.from({ length: 40 }, (_, i) => sess('l' + i, 'p' + i, st)));
    }
    for (const st of SUB_STATIONS) {
      const activity = st === 'meeting' ? 'brief' : st === 'waiting' ? 'bash' : st;
      const agents = Array.from({ length: 39 }, () => [activity, st === 'waiting' ? { waiting: true } : {}]);
      const out = adversarial(`1 lead and 39 subagents at ${st}`, [sess('a', 'p', st === 'meeting' ? 'meeting' : 'idle', { agents, activity: 'none' })]);
      assert.equal(out.overflowLeads, 0);
    }
  });

  test(`${id}: adversarial: 12 leads at the door, with and without company`, () => {
    const door = Array.from({ length: 12 }, (_, i) => sess('w' + i, 'project-' + i, 'waiting'));
    adversarial('12 leads at the door', door);
    adversarial('12 leads at the door with subagents asking beside them', door.map((s, i) => (i < 4 ? { ...sess(s.session_id, s.project, 'waiting', { agents: [['bash', { waiting: true }], ['bash', { waiting: true }]] }) } : s)));
  });

  test(`${id}: adversarial: three times the capacity of every zone, in one scene and zone by zone`, () => {
    const figs = [];
    for (const st of LEAD_STATIONS) for (let i = 0; i < 3 * capacity(style.zones[st].lead); i++) figs.push(bare(st, 'lead', figs.length));
    for (const st of SUB_STATIONS) for (let i = 0; i < 3 * capacity(style.zones[st].sub); i++) figs.push(bare(st, 'sub', figs.length));
    const out = place(figs, style);
    assert.equal(out.figures.length + out.overflow, figs.length);
    checkCrowd(out.figures, style, `${id} 3x everywhere`);
    for (const kind of ['lead', 'sub']) {
      for (const st of kind === 'lead' ? LEAD_STATIONS : SUB_STATIONS) {
        const n = 3 * capacity(style.zones[st][kind]);
        const one = place(Array.from({ length: n }, (_, i) => bare(st, kind, i)), style);
        assert.equal(one.figures.length + one.overflow, n);
        checkCrowd(one.figures, style, `${id} 3x ${kind} ${st}`);
        assert.ok(one.figures.length >= capacity(style.zones[st][kind]), `${id} ${kind} ${st}: the capacity is not drawn`);
      }
    }
  });

  test(`${id}: adversarial: seeded biased mixes of up to 12 sessions with up to 12 subagents each`, () => {
    const stations = LEAD_STATIONS;
    const activities = ['brief', 'think', 'read', 'write', 'bash', 'web'];
    const rand = mulberry32(20261221 + id.length * 7);
    for (let run = 0; run < 60; run++) {
      // a bias: most sessions and most of their subagents go to one or two places
      const favourStation = [stations[Math.floor(rand() * stations.length)], stations[Math.floor(rand() * stations.length)]];
      const favourActivity = [activities[Math.floor(rand() * activities.length)], activities[Math.floor(rand() * activities.length)]];
      const n = 1 + Math.floor(rand() * 12);
      const sessions = [];
      for (let i = 0; i < n; i++) {
        const agents = [];
        for (let k = Math.floor(rand() * 13); k > 0; k--) {
          agents.push([rand() < 0.75 ? favourActivity[k % 2] : activities[Math.floor(rand() * activities.length)], { waiting: rand() < 0.1 }]);
        }
        sessions.push(sess('s' + i, 'proj-' + i, rand() < 0.7 ? favourStation[i % 2] : stations[Math.floor(rand() * stations.length)], { agents }));
      }
      adversarial(`biased mix ${run} (${n} sessions)`, sessions);
    }
  });

  test(`${id}: a figure never stands on a station label (leads' and subagents' sprites, in the normal and stress scenes)`, () => {
    // The widest estimate of a label's box: 6.4 px per character at 11 px (tst_layout.qml measures the real text).
    for (const [name, scene] of [['normal', NORMAL], ['stress', STRESS]]) {
      const out = placed(scene, style).figures;
      for (const l of style.labels) {
        const box = { x0: l.x, x1: l.x + Math.ceil(l.text.length * 6.4), y0: l.y, y1: l.y + 13 };
        for (const f of out) {
          const b = hitBox(f);
          const hit = b.x0 < box.x1 && b.x1 > box.x0 && b.y0 < box.y1 && b.y1 > box.y0;
          assert.ok(!hit, `${id} ${name}: ${f.key} (${b.x0},${b.y0},${b.x1},${b.y1}) covers the label '${l.text}'`);
        }
      }
    }
  });
}

test('the lead zones of the classic style are the shipped room\'s places', () => {
  const z = STYLES.classic.zones;
  const left = (st) => slotOf(z[st].lead, 0).cx - 12 * slotOf(z[st].lead, 0).px;
  const top = (st) => slotOf(z[st].lead, 0).feet - 15 * slotOf(z[st].lead, 0).px;
  const table = { think: [88, 184], read: [240, 184], write: [376, 184], bash: [576, 184], web: [688, 184], meeting: [400, 304], waiting: [40, 304], ready: [148, 304], done: [512, 304], error: [616, 316], idle: [720, 284] };
  for (const [st, [l, t]] of Object.entries(table)) assert.deepEqual([left(st), top(st)], [l, t], st);
});

test('slotOf: places in order across the rows, and past the last one the last row carries on', () => {
  const z = { grow: 1, rows: [{ cx: 100, feet: 200, px: 2, dx: 40, dy: 0, n: 2 }, { cx: 100, feet: 260, px: 3, dx: -50, dy: 4, n: 2 }] };
  assert.equal(capacity(z), 4);
  assert.deepEqual([0, 1, 2, 3, 4, 5].map((k) => slotOf(z, k)), [
    { cx: 100, feet: 200, px: 2 }, { cx: 140, feet: 200, px: 2 }, { cx: 100, feet: 260, px: 3 }, { cx: 50, feet: 264, px: 3 },
    { cx: 0, feet: 268, px: 3 }, { cx: -50, feet: 272, px: 3 },
  ]);
});
