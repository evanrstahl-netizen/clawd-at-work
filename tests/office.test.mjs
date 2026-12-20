// Tests for package/contents/code/office.mjs: the placement of the figures in a style, and the sky.
// The classic style's lead places are the ACT table of docs/reference/Office.dc.html; sky values are its SKY table. Which
// figures there are (leads, subagents, letters, numbers) is tests/figures.test.mjs's; where a style puts them is
// tests/styles.test.mjs's.
import test from 'node:test';
import assert from 'node:assert/strict';
import { place, sky, route, labelsAt, TAG_CHIP_ONLY } from '../package/contents/code/office.mjs';
import { figuresOf, track } from '../package/contents/code/figures.mjs';
import { STYLES, STYLE_ORDER, slotOf, capacity } from '../package/contents/code/styles.mjs';
import { GOLD, BLUE, sess, NORMAL, STRESS, mulberry32, spriteBox, hitBox, clickable, checkCrowd } from './helpers/office_scenes.mjs';

const classic = STYLES.classic;

// Placement of a session list, as the widget does it.
function placed(sessions, style = classic, options) {
  return place(figuresOf(sessions, track(undefined, sessions)), style, options);
}

// The leads only, in the order given: the figures of the sessions as if none had a subagent.
function leadsOf(sessions, style = classic) {
  return placed(sessions.map((s) => ({ ...s, agents: undefined, subagents: 0 })), style).figures;
}

// One row per lead station: station, left, top, px, pose (the shipped room's places).
const TABLE = [
  ['think', 88, 184, 3, 'working'],
  ['read', 240, 184, 3, 'working'],
  ['write', 376, 184, 3, 'working'],
  ['bash', 576, 184, 3, 'working'],
  ['web', 688, 184, 3, 'working'],
  ['meeting', 400, 304, 4, 'briefing'],
  ['waiting', 40, 304, 4, 'waiting'],
  ['done', 512, 304, 4, 'done'],
  ['error', 616, 316, 4, 'error'],
  ['idle', 720, 284, 4, 'sleeping'],
  ['ready', 148, 304, 4, 'ready'],
];

for (const [station, left, top, px, pose] of TABLE) {
  test(`classic, lead at ${station}: left ${left}, top ${top}, px ${px}, pose ${pose}`, () => {
    const out = leadsOf([sess('a', 'my-project', station)]);
    assert.equal(out.length, 1);
    assert.deepEqual([out[0].left, out[0].top, out[0].px, out[0].pose, out[0].kind], [left, top, px, pose, 'lead']);
  });
}

test('the output has exactly the documented keys', () => {
  const out = placed([sess('a', 'p', 'think', { agents: [['read']] })]);
  assert.deepEqual(Object.keys(out).sort(), ['chipOnly', 'figures', 'overflow', 'overflowLeads', 'overflowSubs']);
  const keys = ['accent', 'agentId', 'key', 'kind', 'label', 'left', 'letter', 'pose', 'project', 'px', 'scarf', 'sid', 'station', 'tagMax', 'tagMode', 'top', 'z'];
  for (const f of out.figures) assert.deepEqual(Object.keys(f).sort(), keys);
});

test('no figures give an empty scene', () => {
  const none = { figures: [], overflow: 0, overflowLeads: 0, overflowSubs: 0, chipOnly: false };
  assert.deepEqual(place([], classic), none);
  assert.deepEqual(place(undefined, 'classic'), none);
});

test('a style given by its id, an unknown id (the default style) or a style object all work', () => {
  const figs = figuresOf([sess('a', 'p', 'think')], undefined);
  assert.deepEqual(place(figs, 'classic'), place(figs, classic));
  assert.equal(place(figs, 'no such style').figures.length, 1);
  assert.equal(place(figs).figures.length, 1);
});

test('order of the input is the order of the output: the leads first, then the subagents', () => {
  const out = leadsOf([sess('c', 'p', 'idle'), sess('a', 'p', 'think'), sess('b', 'p', 'done')]);
  assert.deepEqual(out.map((o) => o.sid), ['c', 'a', 'b']);
  const mixed = placed([sess('a', 'p', 'think', { agents: [['read']] }), sess('b', 'p', 'done', { agents: [['bash']] })]).figures;
  assert.deepEqual(mixed.map((o) => o.key), ['L:a', 'L:b', 'S:a:a-1', 'S:b:b-1']);
  assert.deepEqual(mixed.map((o) => o.z), [4, 3, 2, 1], 'the first entry has the highest z');
});

test('subagents of a session that asks for a permission come before the others', () => {
  const out = placed([sess('a', 'p', 'think', { agents: [['read'], ['bash', { waiting: true }], ['write']] })]).figures;
  assert.deepEqual(out.map((o) => o.key), ['L:a', 'S:a:a-2', 'S:a:a-1', 'S:a:a-3']);
});

test('back row: the second and third lead at a station step +80 px', () => {
  const out = leadsOf([sess('a', 'p', 'read'), sess('b', 'p', 'read'), sess('c', 'p', 'read')]);
  assert.deepEqual(out.map((o) => o.left), [240, 320, 400]);
  assert.ok(out.every((o) => o.top === 184 && o.px === 3));
});

test('front row: the second and third lead at a station step -100 px', () => {
  const out = leadsOf([sess('a', 'p', 'done'), sess('b', 'p', 'done'), sess('c', 'p', 'done')]);
  assert.deepEqual(out.map((o) => o.left), [512, 412, 312]);
  assert.ok(out.every((o) => o.top === 304 && o.px === 4));
});

test('offsets count per station: different stations do not share a counter', () => {
  const out = leadsOf([sess('a', 'p', 'read'), sess('b', 'p', 'write'), sess('c', 'p', 'read'), sess('d', 'p', 'write')]);
  assert.deepEqual(out.map((o) => o.left), [240, 376, 320, 456]);
});

test('leads and subagents of one station have zones of their own, so they do not share a counter either', () => {
  const out = placed([sess('a', 'p', 'read', { agents: [['read']] }), sess('b', 'p', 'read')]).figures;
  assert.deepEqual(out.map((o) => [o.key, o.left]), [['L:a', 240], ['L:b', 320], ['S:a:a-1', slotLeft('read', 'sub', 0)]]);
});

function slotLeft(station, kind, k, style = classic) {
  const s = slotOf(style.zones[station][kind], k);
  return s.cx - 12 * s.px;
}

test('the error station is front row too: the second lead steps -100, top stays 316', () => {
  const out = leadsOf([sess('a', 'p', 'error'), sess('b', 'p', 'error')]);
  assert.deepEqual(out.map((o) => [o.left, o.top, o.px]), [[616, 316, 4], [516, 316, 4]]);
});

test('the second lead past an edge is still clamped to the scene: web stops at 748, waiting at 0', () => {
  // web is at 688 and steps +80, but 24*3 = 72 wide sprites end at 820; waiting is at 40 and steps -100.
  assert.deepEqual(leadsOf([sess('a', 'p', 'web'), sess('b', 'p', 'web')]).map((o) => o.left), [688, 748]);
  assert.deepEqual(leadsOf([sess('a', 'p', 'waiting'), sess('b', 'p', 'waiting')]).map((o) => o.left), [40, 0]);
  assert.deepEqual(leadsOf([sess('a', 'p', 'ready'), sess('b', 'p', 'ready')]).map((o) => o.left), [148, 48]);
  assert.deepEqual(leadsOf([sess('a', 'p', 'bash'), sess('b', 'p', 'bash'), sess('c', 'p', 'bash')]).map((o) => o.left), [576, 656, 736]);
});

test('subagents are drawn smaller than leads: 2 px per cell in classic, leads 3 or 4', () => {
  const out = placed(NORMAL).figures;
  for (const f of out) assert.equal(f.px, f.kind === 'sub' ? 2 : f.top < 250 ? 3 : 4, f.key);
});

test('the poses: a lead follows its station, a subagent works, is briefed (ready) or asks (waiting)', () => {
  const out = placed(NORMAL).figures;
  const pose = (key) => out.find((o) => o.key === key).pose;
  assert.equal(pose('L:s1'), 'working');
  assert.equal(pose('L:s2'), 'briefing');
  assert.equal(pose('L:s3'), 'waiting');
  assert.equal(pose('S:s1:s1-1'), 'working');
  assert.equal(pose('S:s2:s2-1'), 'ready');
  assert.equal(pose('S:s3:s3-2'), 'waiting');
  const poses = {};
  for (const [station] of TABLE) poses[station] = leadsOf([sess('a', 'p', station)])[0].pose;
  assert.deepEqual(poses, {
    think: 'working', read: 'working', write: 'working', bash: 'working', web: 'working',
    meeting: 'briefing', waiting: 'waiting', done: 'done', error: 'error', idle: 'sleeping', ready: 'ready',
  });
});

test('the tag mode: a lead always shows its project; subagents show their label until the scene is crowded, then the chip alone', () => {
  const calm = placed(NORMAL);
  assert.equal(calm.figures.length, 13);
  assert.equal(calm.chipOnly, false);
  assert.ok(calm.figures.every((f) => f.tagMode === 'full'));
  const crowd = placed(STRESS);
  assert.equal(crowd.figures.length, 30);
  assert.equal(crowd.chipOnly, true);
  assert.ok(crowd.figures.every((f) => f.tagMode === (f.kind === 'lead' ? 'full' : 'chip')));
  // the threshold: 14 figures are not a crowd, 15 are (the option is for a test, the theme has the number)
  const fourteen = [sess('a', 'p', 'think', { agents: Array.from({ length: 13 }, () => ['read']) })];
  assert.equal(placed(fourteen).chipOnly, false);
  fourteen[0].agents.push(fourteen[0].agents[0]);
  fourteen[0].agents = fourteen[0].agents.map((a, i) => ({ ...a, id: 'x' + i }));
  assert.equal(placed(fourteen).chipOnly, true);
  assert.equal(placed(NORMAL, classic, { crowdThreshold: 12 }).chipOnly, true);
});

test('the figures keep what figuresOf gave them: key, sid, label, scarf, chip', () => {
  const sessions = [sess('a', 'docs-site', 'think', { agents: [['read']] })];
  const book = track(undefined, sessions);
  const figs = figuresOf(sessions, book);
  const out = place(figs, classic).figures;
  for (let i = 0; i < figs.length; i++) {
    for (const k of ['key', 'kind', 'sid', 'agentId', 'station', 'pose', 'scarf', 'label', 'project', 'letter', 'accent']) assert.equal(out[i][k], figs[i][k], k);
  }
});

// ---- the shipped room's lead places are the old ones ----
//
// tests/helpers/classic_leads_golden.json holds the positions the office had before the styles existed (the placement of the
// public branch's office.mjs, 5b789ae), for scenes of one or two leads at each station and mixes of them, with realistic
// project names. A style's tag handling and a crowd's budget must not move a lead there.
import { readFileSync } from 'node:fs';
const GOLDEN = JSON.parse(readFileSync(new URL('./helpers/classic_leads_golden.json', import.meta.url), 'utf8'));
const NAMES = ['docs-site', 'api-server', 'sketchbook', 'sandbox', 'my-project', 'blog', 'website', 'notes', 'scripts', 'tools', 'demo-app', 'a-longer-name-1'];

for (const [scene, expected] of Object.entries(GOLDEN)) {
  test(`classic leads: "${scene}" stand where they always did`, () => {
    const sessions = expected.map(([station], i) => sess('g' + i, NAMES[i % NAMES.length], station));
    const out = leadsOf(sessions);
    assert.deepEqual(out.map((o) => [o.left, o.top, o.px]), expected.map(([, l, t2, px]) => [l, t2, px]));
  });
}

test('classic leads keep their places with subagents about, since the subagents are placed after them', () => {
  const sessions = GOLDEN['two of each'].map(([station], i) => sess('g' + i, NAMES[i % NAMES.length], station,
    { agents: station === 'meeting' ? [['brief'], ['bash']] : [['read'], ['bash']] }));
  const out = placed(sessions).figures.filter((f) => f.kind === 'lead');
  assert.deepEqual(out.map((o) => [o.left, o.top, o.px]), GOLDEN['two of each'].map(([, l, t2, px]) => [l, t2, px]));
});

// ---- crowds: no Clawd is ever hidden behind another ----
//
// The first figure is drawn on top (its z is highest), each later one underneath. So entry i is covered by entries 0..i-1 and
// by nothing else. What covers what is the REAL click box of a Clawd (the helper's hitBox): its sprite plus a TAG_STRIP of 16 px.
// The rule is that at least a third of each Clawd's sprite, and of its whole click box, stays free of the click boxes above
// it, and that no two Clawds share a position.

test('idle, idle, idle, done: the done Clawd (512, 304) keeps a third of its sprite clickable', () => {
  // A crowd of three Clawds on the couch step into the front row and their tag strips reach over `done`.
  const out = leadsOf([sess('a', 'p', 'idle'), sess('b', 'p', 'idle'), sess('c', 'p', 'idle'), sess('d', 'p', 'done')]);
  checkCrowd(out, classic, 'idle-idle-idle-done');
});

test('random mixes of 2 to 17 sessions with subagents (seeded): every Clawd keeps a third of its real click box', () => {
  const stations = TABLE.map((row) => row[0]).concat(['sideways', undefined]); // two of them fall back to the couch
  const activities = ['brief', 'think', 'read', 'write', 'bash', 'web'];
  const rand = mulberry32(20261219);
  for (let run = 0; run < 300; run++) {
    const n = 2 + Math.floor(rand() * 16); // 2..17
    const sessions = [];
    for (let i = 0; i < n; i++) {
      const agents = [];
      for (let k = Math.floor(rand() * 4); k > 0; k--) agents.push([activities[Math.floor(rand() * activities.length)], { waiting: rand() < 0.15 }]);
      sessions.push(sess('s' + i, 'proj-' + i, stations[Math.floor(rand() * stations.length)], { agents }));
    }
    const result = placed(sessions);
    const total = n + sessions.reduce((a, s) => a + s.agents.length, 0);
    assert.equal(result.figures.length + result.overflow, total, `mix ${run}: every figure is drawn or counted`);
    assert.ok(result.figures.length <= classic.maxFigures);
    checkCrowd(result.figures, classic, `mix ${run}`);
  }
});

for (const station of ['waiting', 'web', 'ready', 'bash']) {
  test(`5 leads at ${station}: all inside the scene, all at different spots, each keeps a third clickable`, () => {
    const sessions = [];
    for (let i = 0; i < 5; i++) sessions.push(sess('s' + i, 'p' + i, station));
    const out = leadsOf(sessions);
    assert.equal(out.length, 5);
    checkCrowd(out, classic, station);
    // the most urgent one keeps the station's own spot, and every Clawd keeps the station's pose and size
    const one = leadsOf([sess('a', 'p', station)])[0];
    assert.deepEqual([out[0].left, out[0].top], [one.left, one.top]);
    assert.ok(out.every((o) => o.pose === one.pose && o.px === one.px));
  });
}

test('12 leads on every station in turn: no spot is shared and every Clawd keeps a third clickable', () => {
  const stations = TABLE.map((row) => row[0]);
  const sessions = [];
  for (let i = 0; i < 12; i++) sessions.push(sess('s' + i, 'p' + i, stations[i % stations.length]));
  checkCrowd(leadsOf(sessions), classic, 'turns');
});

test('12 leads at one station, in the back row and in the front row', () => {
  for (const station of ['write', 'web', 'bash', 'waiting', 'ready', 'error', 'idle', 'meeting']) {
    const sessions = [];
    for (let i = 0; i < 12; i++) sessions.push(sess('s' + i, 'p' + i, station));
    checkCrowd(leadsOf(sessions), classic, station);
  }
});

test('12 leads in three crowds at the edges of the scene', () => {
  const sessions = [];
  for (let i = 0; i < 5; i++) sessions.push(sess('w' + i, 'p', 'waiting'));
  for (let i = 0; i < 4; i++) sessions.push(sess('e' + i, 'p', 'web'));
  for (let i = 0; i < 3; i++) sessions.push(sess('b' + i, 'p', 'bash'));
  checkCrowd(leadsOf(sessions), classic, 'edges');
});

test('every order of the same crowd stays valid (the first entry is always on top)', () => {
  const base = ['web', 'web', 'bash', 'bash', 'waiting', 'ready', 'ready', 'waiting', 'web', 'idle', 'done', 'error'];
  for (let shift = 0; shift < base.length; shift++) {
    const order = base.slice(shift).concat(base.slice(0, shift));
    checkCrowd(leadsOf(order.map((st, i) => sess('s' + i, 'p', st))), classic, 'shift ' + shift);
  }
});

test('a crowd of 40 leads at one station: those that fit are drawn, each with a third uncovered, and the rest are counted', () => {
  const sessions = [];
  for (let i = 0; i < 40; i++) sessions.push(sess('s' + i, 'p', 'web'));
  const result = place(figuresOf(sessions.map((s) => ({ ...s, agents: undefined })), undefined), classic);
  assert.equal(result.figures.length + result.overflow, 40);
  assert.ok(result.figures.length >= 3 && result.overflow > 0, `${result.figures.length} drawn`);
  assert.equal(result.overflowLeads, result.overflow);
  assert.equal(result.overflowSubs, 0);
  checkCrowd(result.figures, classic, 'forty at the window');
  assert.equal(new Set(result.figures.map((o) => o.left + ',' + o.top)).size, result.figures.length);
});

test('placement is the same on every call and does not depend on session ids', () => {
  const mk = (prefix) => ['web', 'web', 'web', 'waiting', 'waiting', 'waiting'].map((st, i) => sess(prefix + i, 'p', st, { agents: [['read'], ['brief']] }));
  const where = (sessions) => placed(sessions).figures.map((o) => [o.left, o.top]);
  assert.deepEqual(where(mk('a')), where(mk('zz')));
  assert.deepEqual(where(mk('a')), where(mk('a')));
});

test('a scene narrower than a sprite pins everything at 0 and the width is the style\'s', () => {
  const narrow = { ...classic, width: 50 };
  assert.equal(place(figuresOf([sess('a', 'p', 'web')], undefined), narrow).figures[0].left, 0);
  const small = { ...classic, width: 500 };
  assert.equal(place(figuresOf([sess('a', 'p', 'done')], undefined), small).figures[0].left, 404);   // 500 - 96
  assert.equal(place(figuresOf([sess('a', 'p', 'web')], undefined), small).figures[0].left, 428);     // 500 - 72
});

test('place does not modify its input', () => {
  const sessions = [sess('a', 'p', 'meeting', { agents: [['brief'], ['brief']] }), sess('b', 'p', 'read')];
  const figs = figuresOf(sessions, track(undefined, sessions));
  const copy = JSON.parse(JSON.stringify(figs));
  place(figs, classic);
  assert.deepEqual(figs, copy);
});

test('more figures than the style draws: at most maxFigures are drawn, leads first, and every other one is counted', () => {
  const many = [
    sess('a', 'p', 'think', { agents: Array.from({ length: 64 }, (_, i) => [['read', 'write', 'bash'][i % 3]]) }),
    sess('b', 'p', 'read', { agents: Array.from({ length: 64 }, () => ['web']) }),
  ];
  const out = placed(many);
  assert.ok(out.figures.length <= classic.maxFigures);
  assert.equal(out.figures.length + out.overflow, 2 + 128);
  assert.equal(out.overflowLeads, 0, 'the two leads are drawn');
  assert.equal(out.overflowSubs, out.overflow);
  assert.deepEqual(out.figures.slice(0, 2).map((f) => f.kind), ['lead', 'lead']);
  checkCrowd(out.figures, classic, 'over the cap');
});

test('a lead is never left out for a subagent: with more sessions than the cap, only leads are drawn and the rest are counted as leads', () => {
  const sessions = [];
  for (let i = 0; i < classic.maxFigures + 5; i++) sessions.push(sess('s' + i, 'p', ['think', 'done', 'idle', 'read'][i % 4], { agents: [['read']] }));
  const out = placed(sessions);
  assert.ok(out.figures.every((f) => f.kind === 'lead'));
  assert.ok(out.figures.length <= classic.maxFigures);
  assert.equal(out.figures.length + out.overflow, 2 * (classic.maxFigures + 5));
  assert.equal(out.overflowSubs, classic.maxFigures + 5);
  assert.equal(out.overflowLeads, classic.maxFigures + 5 - out.figures.length);
  checkCrowd(out.figures, classic, 'leads only');
});

test('a lead the room has no spot for is the only kind left out while subagents are drawn, and then only when the leads alone fill it', () => {
  // thirty leads at the door fill the room round it; the subagents of another session are still drawn (they have places of their own)
  const sessions = [];
  for (let i = 0; i < 30; i++) sessions.push(sess('w' + i, 'p', 'waiting'));
  sessions.push(sess('t', 'p', 'think', { agents: [['read'], ['read']] }));
  const out = placed(sessions);
  assert.ok(out.overflowLeads > 0, 'thirty leads do not fit at one door');
  assert.equal(out.figures.filter((f) => f.kind === 'sub').length, 2);
  checkCrowd(out.figures, classic, 'door');
});

test('a subagent that asks for a permission is drawn before the others: when the room runs out they are left out first', () => {
  const sessions = [sess('a', 'p', 'read', { agents: Array.from({ length: 40 }, (_, i) => ['read', i === 39 ? { waiting: true } : {}]) })];
  const out = placed(sessions);
  assert.ok(out.overflowSubs > 0);
  assert.ok(out.figures.some((f) => f.agentId === 'a-40'), 'the one that asks is drawn although it is the last of the list');
  checkCrowd(out.figures, classic, 'waiting kept');
});

test('placing takes a few milliseconds, even for the worst crowds: one station, a lead with 39 subagents, eight leads with four briefed ones each, 40 leads', () => {
  const crowds = {
    'a lead with 39 subagents at one station': [sess('a', 'p', 'read', { agents: Array.from({ length: 39 }, () => ['read']) })],
    'eight leads with four briefed subagents each': Array.from({ length: 8 }, (_, i) => sess('b' + i, 'p' + i, 'meeting', { agents: Array.from({ length: 4 }, () => ['brief']) })),
    '40 leads at one station': Array.from({ length: 40 }, (_, i) => sess('c' + i, 'p' + i, 'web')),
    '40 leads at the door': Array.from({ length: 40 }, (_, i) => sess('d' + i, 'p' + i, 'waiting')),
    'three leads with twelve subagents that all ask': Array.from({ length: 3 }, (_, i) => sess('e' + i, 'p' + i, 'waiting', { agents: Array.from({ length: 12 }, () => ['bash', { waiting: true }]) })),
    'the stress scene and two more sessions': STRESS.concat([
      sess('s7', 'p7', 'idle', { agents: [['web'], ['web'], ['read'], ['bash']] }),
      sess('s8', 'p8', 'read', { agents: [['read'], ['read'], ['bash'], ['think']] }),
    ]),
  };
  for (const id of STYLE_ORDER) {
    const style = STYLES[id];
    for (const [name, sessions] of Object.entries(crowds)) {
      const figs = figuresOf(sessions, track(undefined, sessions));
      for (let i = 0; i < 5; i++) place(figs, style);   // warm up
      const runs = 40;
      let worst = 0;
      let sum = 0;
      for (let i = 0; i < runs; i++) {
        const t0 = process.hrtime.bigint();
        place(figs, style);
        const ms = Number(process.hrtime.bigint() - t0) / 1e6;
        worst = Math.max(worst, ms);
        sum += ms;
      }
      assert.ok(worst < 15, `${id}, ${name}: ${worst.toFixed(1)} ms at worst`);
      if (process.env.CLAWD_TIMINGS) console.log(`place ${id}, ${name}: mean ${(sum / runs).toFixed(2)} ms, worst ${worst.toFixed(2)} ms`);
    }
  }
});

// ---- tags: how wide a tag may be so that it touches no tag beside it ----

test('a lead\'s tag may be as wide as a chip and 12 letters, except where a neighbour stands too near', () => {
  const alone = leadsOf([sess('a', 'sketchbooks12', 'think')])[0];
  assert.ok(alone.tagMax >= 90, `alone: ${alone.tagMax}`);
  // two leads at one back-row station stand 80 px apart: their tags may not be wider than 78
  const two = leadsOf([sess('a', 'sketchbooks12', 'read'), sess('b', 'documentation', 'read')]);
  assert.deepEqual(two.map((o) => o.left), [240, 320]);
  for (const o of two) assert.ok(o.tagMax <= 78 && o.tagMax >= 70, `${o.key}: ${o.tagMax}`);
  // front row: 100 px apart
  const front = leadsOf([sess('a', 'sketchbooks12', 'done'), sess('b', 'documentation', 'done')]);
  for (const o of front) assert.ok(o.tagMax <= 98 && o.tagMax >= 90, `${o.key}: ${o.tagMax}`);
});

test('no two tags touch when each is as wide as its tagMax and its name is as long as it can be, in every scene of every style', () => {
  for (const id of STYLE_ORDER) {
    const style = STYLES[id];
    for (const [name, scene] of [['normal', NORMAL], ['stress', STRESS]]) {
      const sessions = scene.map((s) => ({ ...s, project: 'wwwwwwwwwwww' }));
      checkTagRoom(placed(sessions, style).figures, `${id} ${name}`);
    }
    // seeded random mixes, names of every length
    const rand = mulberry32(777 + id.length);
    for (let run = 0; run < 60; run++) {
      const sessions = [];
      for (let i = 0, n = 1 + Math.floor(rand() * 10); i < n; i++) {
        const agents = [];
        for (let k = Math.floor(rand() * 7); k > 0; k--) agents.push([['brief', 'think', 'read', 'write', 'bash', 'web'][Math.floor(rand() * 6)], { waiting: rand() < 0.1 }]);
        sessions.push(sess('s' + i, 'w'.repeat(1 + Math.floor(rand() * 12)), ['think', 'read', 'write', 'bash', 'web', 'meeting', 'waiting', 'done', 'idle'][Math.floor(rand() * 9)], { agents }));
      }
      checkTagRoom(placed(sessions, style).figures, `${id} mix ${run}`);
    }
  }
});

// No two tags touch (2 px apart at least) when each is as wide as its tagMax (a chip alone as wide as a chip)
function checkTagRoom(out, name) {
  const rects = out.map((f) => {
    const w = f.tagMode === 'chip' ? TAG_CHIP_ONLY : f.tagMax;
    const x0 = f.left + Math.round((24 * f.px - w) / 2);
    const y0 = f.top + 16 * f.px + 2;
    return { f, x0, x1: x0 + w, y0, y1: y0 + 14 };
  });
  for (let i = 0; i < rects.length; i++) {
    for (let j = i + 1; j < rects.length; j++) {
      const a = rects[i];
      const b = rects[j];
      const touch = a.x0 < b.x1 + 2 && a.x1 + 2 > b.x0 && a.y0 < b.y1 + 2 && a.y1 + 2 > b.y0;
      assert.ok(!touch, `${name}: the tags of ${a.f.key} (${a.x0}-${a.x1}) and ${b.f.key} (${b.x0}-${b.x1}) touch`);
    }
  }
}

// ---- walks: through the lift between floors ----

test('route: a straight walk on one floor, and through the lift between two (walk to it, ride, walk out)', () => {
  const floors = STYLES.floors;
  const loft = { left: 100, top: 176 };       // feet 206 at 2 px a cell
  const ground = { left: 300, top: 608 };
  assert.deepEqual(route(floors, loft, { left: 400, top: 176 }, 2), [{ left: 400, top: 176, ride: false }]);
  const down = route(floors, loft, ground, 2);
  assert.equal(down.length, 3);
  const left = floors.lift.cx - 24;
  assert.deepEqual(down[0], { left, top: floors.lift.feet[0] - 30, ride: false }, 'to the lift on the loft');
  assert.deepEqual(down[1], { left, top: floors.lift.feet[1] - 30, ride: true }, 'down the shaft');
  assert.deepEqual(down[2], { left: 300, top: 608, ride: false }, 'out to its spot');
  const up = route(floors, ground, loft, 2);
  assert.deepEqual(up.map((p) => p.ride), [false, true, false]);
  assert.equal(up[0].top, floors.lift.feet[1] - 30);
  assert.deepEqual(up[2], { left: 100, top: 176, ride: false });
  // a style with no lift walks straight whatever it is told
  assert.deepEqual(route(STYLES.open, loft, ground, 2), [{ left: 300, top: 608, ride: false }]);
  assert.deepEqual(route('classic', { left: 0, top: 0 }, { left: 5, top: 6 }, 3), [{ left: 5, top: 6, ride: false }]);
});

test('route: every place of a subagent in Two floors is reached from every other without a point outside the scene, and the lift is in the shaft', () => {
  const floors = STYLES.floors;
  const spots = [];
  for (const st of ['think', 'read', 'write', 'bash', 'web', 'meeting', 'waiting']) {
    const z = floors.zones[st].sub;
    for (let k = 0; k < capacity(z); k += 5) {
      const s = slotOf(z, k);
      spots.push({ left: s.cx - 24, top: s.feet - 30 });
    }
  }
  for (const a of spots) {
    for (const b of spots) {
      const legs = route(floors, a, b, 2);
      assert.deepEqual([legs[legs.length - 1].left, legs[legs.length - 1].top], [b.left, b.top]);
      for (const p of legs) assert.ok(p.left >= 0 && p.left + 48 <= floors.width && p.top >= 0 && p.top + 32 <= floors.height);
      if (legs.length === 3) {
        assert.equal(legs[0].left, legs[1].left, 'the ride is vertical');
        assert.ok(legs[0].left >= 820 && legs[0].left + 48 <= 872, 'in the lift tower');
      }
    }
  }
});

// ---- the station labels at a smaller zoom ----

test('labelsAt: all of them at full size, none below 0.75, and at 0.75 only those that touch no label, lamp or edge', () => {
  for (const id of STYLE_ORDER) {
    const style = STYLES[id];
    assert.equal(labelsAt(style, 1).length, style.labels.length);
    assert.deepEqual(labelsAt(style, 0.5), []);
    const some = labelsAt(style, 0.75);
    assert.ok(some.length >= 2 && some.length < style.labels.length, `${id}: ${some.length} labels at 0.75`);
    // none is left that would stand on a lamp or run off the bottom of the scene
    for (const l of some) {
      assert.ok(l.y * 0.75 + 15 <= style.height * 0.75, `${id}: '${l.text}' runs off the bottom`);
      for (const lamp of style.lamps) {
        const x1 = l.x * 0.75 + Math.ceil(l.text.length * 5.6);
        assert.ok(!(lamp.x0 * 0.75 < x1 + 4 && lamp.x1 * 0.75 + 4 > l.x * 0.75 && lamp.y0 * 0.75 < l.y * 0.75 + 13 && lamp.y1 * 0.75 > l.y * 0.75), `${id}: '${l.text}' is on a lamp`);
      }
    }
    for (const l of some) assert.ok(style.labels.includes(l));
    for (let i = 0; i < some.length; i++) {
      for (let j = i + 1; j < some.length; j++) {
        const a = some[i];
        const b = some[j];
        if (Math.abs(a.y - b.y) * 0.75 >= 13) continue;
        const [first, second] = a.x <= b.x ? [a, b] : [b, a];
        assert.ok(first.x * 0.75 + Math.ceil(first.text.length * 5.6) + 6 <= second.x * 0.75, `${id}: '${first.text}' touches '${second.text}' at 0.75`);
      }
    }
  }
  assert.deepEqual(labelsAt(STYLES.classic, 'x').length, STYLES.classic.labels.length);
});

// ---- sky ----

const SKY = {
  night: { sky: '#0c1b33', sky2: '#0c1b33', orb: '#ffe08a', orbX: 186, orbY: 12, nightOp: 1, dayOp: 0, litOp: 1, bld: '#16284a' },
  dawn: { sky: '#5a6fa8', sky2: '#f2a65a', orb: '#ffd27a', orbX: 175, orbY: 20, nightOp: 0, dayOp: 0, litOp: 0.6, bld: '#3a3f66' },
  day: { sky: '#5aa9e6', sky2: '#a8d8f8', orb: '#ffe08a', orbX: 185, orbY: 11, nightOp: 0, dayOp: 1, litOp: 0, bld: '#5f7896' },
  dusk: { sky: '#4a3f7a', sky2: '#e8734a', orb: '#ffb347', orbX: 188, orbY: 21, nightOp: 0, dayOp: 0, litOp: 1, bld: '#2b2548' },
};

function at(h, m, s = 0) {
  return new Date(2026, 11, 19, h, m, s); // local time
}

const BOUNDARIES = [
  [5, 29, 'night'], [5, 30, 'dawn'], [7, 59, 'dawn'], [8, 0, 'day'],
  [16, 59, 'day'], [17, 0, 'dusk'], [19, 59, 'dusk'], [20, 0, 'night'],
];
for (const [h, m, phase] of BOUNDARIES) {
  test(`sky at ${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')} is ${phase}`, () => {
    assert.deepEqual(sky(at(h, m)), { phase, ...SKY[phase] });
  });
}

test('sky: midnight and noon', () => {
  assert.equal(sky(at(0, 0)).phase, 'night');
  assert.equal(sky(at(23, 59, 59)).phase, 'night');
  assert.equal(sky(at(12, 0)).phase, 'day');
});

test('sky: seconds do not move a boundary (05:29:59 is still night, 07:59:59 still dawn)', () => {
  assert.equal(sky(at(5, 29, 59)).phase, 'night');
  assert.equal(sky(at(7, 59, 59)).phase, 'dawn');
  assert.equal(sky(at(16, 59, 59)).phase, 'day');
  assert.equal(sky(at(19, 59, 59)).phase, 'dusk');
});

test('sky: every minute of a day maps to the phase the sky boundaries say', () => {
  for (let min = 0; min < 24 * 60; min++) {
    const want = min < 330 || min >= 1200 ? 'night' : min < 480 ? 'dawn' : min < 1020 ? 'day' : 'dusk';
    assert.equal(sky(at(Math.floor(min / 60), min % 60)).phase, want, `minute ${min}`);
  }
});

test('sky uses local hours: a UTC instant read through getHours', () => {
  const d = new Date(2026, 5, 1, 21, 15); // 21:15 local
  assert.equal(sky(d).phase, 'night');
});

test('sky returns a fresh object each time', () => {
  const a = sky(at(12, 0));
  a.sky = 'changed';
  assert.equal(sky(at(12, 0)).sky, '#5aa9e6');
});

test('sky without an argument uses the current time and returns a valid phase', () => {
  assert.ok(['night', 'dawn', 'day', 'dusk'].includes(sky().phase));
});

test('sky with an invalid date falls back to now, not to a fixed phase', () => {
  const v = sky(new Date(NaN));
  assert.ok(['night', 'dawn', 'day', 'dusk'].includes(v.phase));
  assert.equal(typeof v.sky, 'string');
});

// ---- the sky of a ribbon window ----

import { ribbonRects } from '../package/contents/code/office.mjs';

test('ribbonRects: rectangles inside the opening, on whole cells, the sky first and the mullions last', () => {
  for (const [w, h] of [[60, 48], [112, 36], [28, 12], [400, 100]]) {
    for (const [hh, mm] of [[3, 0], [6, 0], [12, 0], [18, 0], [22, 0]]) {
      const rects = ribbonRects(w, h, sky(at(hh, mm)));
      assert.ok(rects.length >= 5, `${w}x${h}`);
      assert.deepEqual([rects[0].x, rects[0].y, rects[0].w, rects[0].h], [0, 0, w, h], 'the first rectangle is the sky');
      for (const r of rects) {
        assert.ok(r.x >= 0 && r.y >= 0 && r.x + r.w <= w && r.y + r.h <= h, `${w}x${h}: ${JSON.stringify(r)} leaves the opening`);
        assert.ok([r.x, r.y, r.w, r.h].every((v) => Number.isInteger(v) && v % 4 === 0 && v >= 0), `${JSON.stringify(r)} is off the 4 px grid`);
        assert.match(r.color, /^#[0-9a-fA-F]{6}$/);
        assert.ok(r.opacity > 0 && r.opacity <= 1);
      }
    }
  }
  const last = ribbonRects(112, 36, sky(at(12, 0))).slice(-1);
  assert.ok(last.every((r) => r.color === '#8a939d' && r.w === 4 && r.h === 36), 'mullions: one cell wide, the opening tall');
});

test('ribbonRects: the colours of the time of day, stars at night, clouds by day, lit windows at dusk', () => {
  const colors = (h) => new Set(ribbonRects(112, 36, sky(at(h, 0))).map((r) => r.color));
  assert.ok(colors(12).has('#5aa9e6') && colors(12).has('#a8d8f8') && colors(12).has('#fcfcfc'), 'day: two bands of sky and clouds');
  assert.ok(colors(23).has('#0c1b33') && colors(23).has('#fcfcfc'), 'night: dark sky and stars');
  assert.ok(colors(18).has('#4a3f7a') && colors(18).has('#e8734a'), 'dusk');
  assert.ok(colors(6).has('#5a6fa8') && colors(6).has('#f2a65a'), 'dawn');
  const white = (h) => ribbonRects(112, 36, sky(at(h, 0))).filter((r) => r.color === '#fcfcfc');
  assert.ok(white(12).every((r) => r.opacity === 1) && white(12).length === 2 && white(23).every((r) => r.w === 4 && r.h === 4), 'clouds by day (2), 1 cell stars at night');
  const lit = (h) => ribbonRects(112, 36, sky(at(h, 0))).filter((r) => r.color === '#ffe08a' && r.w === 4 && r.h === 4 && r.opacity < 1).length;
  assert.ok(lit(6) > 0, 'dawn: some lights are on');
  // the sun is a 4 x 4 cell square of the orb colour; at night it is the moon
  for (const h of [3, 6, 12, 18]) assert.ok(ribbonRects(112, 36, sky(at(h, 0))).some((r) => r.color === sky(at(h, 0)).orb && r.w === 16 && r.h === 16), String(h));
});

test('ribbonRects is the same every time, takes any size and builds on a missing sky', () => {
  const a = ribbonRects(60, 48, sky(at(12, 0)));
  assert.deepEqual(ribbonRects(60, 48, sky(at(12, 0))), a);
  assert.ok(ribbonRects(4, 4, sky(at(12, 0))).length >= 1);
  assert.ok(ribbonRects(60, 48).length >= 5);
  assert.ok(ribbonRects(0, 0, sky(at(12, 0))).length >= 1);
});
