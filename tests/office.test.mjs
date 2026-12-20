// Tests for package/contents/code/office.mjs: placement and sky.
// Station coordinates, rows, offsets and minis are the ACT table of docs/reference/Office.dc.html; sky values are its
// SKY table.
import test from 'node:test';
import assert from 'node:assert/strict';
import { place, sky } from '../package/contents/code/office.mjs';

const GOLD = '#ffe08a';
const BLUE = '#5aa9e6';

function sess(id, station, extra = {}) {
  return {
    session_id: id,
    project: 'project' in extra ? extra.project : 'proj-' + id,
    station,
    subagents: extra.subagents || 0,
    account: extra.account || { label: 'Personal', color: GOLD },
  };
}

// One row per station: station, left, top, px, pose.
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
  test(`station ${station}: left ${left}, top ${top}, px ${px}, pose ${pose}`, () => {
    const out = place([sess('a', station, { project: 'my-project' })]);
    assert.equal(out.length, 1);
    assert.deepEqual(out[0], {
      session_id: 'a', left, top, px, pose, scarf: GOLD, short: 'my-project', minis: [],
    });
  });
}

test('the output has exactly the documented keys', () => {
  const out = place([sess('a', 'think', { subagents: 0 })]);
  assert.deepEqual(Object.keys(out[0]).sort(),
    ['left', 'minis', 'pose', 'px', 'scarf', 'session_id', 'short', 'top']);
});

test('no sessions give an empty list', () => {
  assert.deepEqual(place([]), []);
});

test('order of the input is the order of the output', () => {
  const out = place([sess('c', 'idle'), sess('a', 'think'), sess('b', 'done')]);
  assert.deepEqual(out.map((o) => o.session_id), ['c', 'a', 'b']);
});

test('back row: the second and third Clawd at a station step +80 px', () => {
  const out = place([sess('a', 'read'), sess('b', 'read'), sess('c', 'read')]);
  assert.deepEqual(out.map((o) => o.left), [240, 320, 400]);
  assert.ok(out.every((o) => o.top === 184 && o.px === 3));
});

test('front row: the second and third Clawd at a station step -100 px', () => {
  const out = place([sess('a', 'done'), sess('b', 'done'), sess('c', 'done')]);
  assert.deepEqual(out.map((o) => o.left), [512, 412, 312]);
  assert.ok(out.every((o) => o.top === 304 && o.px === 4));
});

test('offsets count per station: different stations do not share a counter', () => {
  const out = place([sess('a', 'read'), sess('b', 'write'), sess('c', 'read'), sess('d', 'write')]);
  assert.deepEqual(out.map((o) => o.left), [240, 376, 320, 456]);
});

test('the error station is front row too: second Clawd steps -100, top stays 316', () => {
  const out = place([sess('a', 'error'), sess('b', 'error')]);
  assert.deepEqual(out.map((o) => [o.left, o.top, o.px]), [[616, 316, 4], [516, 316, 4]]);
});

test('back row uses px 3 and front row uses px 4 for every station', () => {
  const out = place(TABLE.map(([station], i) => sess('s' + i, station)));
  for (const [i, [, , top, px]] of TABLE.entries()) {
    assert.equal(out[i].px, px);
    assert.equal(out[i].top, top);
    assert.equal(out[i].px, top === 184 ? 3 : 4);
  }
});

test('the second Clawd past an edge is still clamped to the scene: web stops at 748, waiting at 0', () => {
  // web is at 688 and steps +80, but 24*3 = 72 wide sprites end at 820; waiting is at 40 and steps -100.
  assert.deepEqual(place([sess('a', 'web'), sess('b', 'web')]).map((o) => o.left), [688, 748]);
  assert.deepEqual(place([sess('a', 'waiting'), sess('b', 'waiting')]).map((o) => o.left), [40, 0]);
  assert.deepEqual(place([sess('a', 'ready'), sess('b', 'ready')]).map((o) => o.left), [148, 48]);
  assert.deepEqual(place([sess('a', 'bash'), sess('b', 'bash'), sess('c', 'bash')]).map((o) => o.left), [576, 656, 736]);
});

// ---- crowds: no Clawd is ever hidden behind another ----
//
// The list is most urgent first, and Office.qml stacks it that way: the first entry is drawn on top (its
// z is highest), each later one underneath. So entry i is covered by entries 0..i-1 and by nothing else.
//
// What covers what is the REAL click box of a Clawd, not just its sprite: Office.qml's delegate (and its
// MouseArea) is the 24 x 16 cell sprite plus a TAG_STRIP of 16 px below it (2 px gap, 14 px name tag). So an
// upper Clawd's box reaches 16 px below its sprite and takes clicks that look like they land on the lower
// Clawd's sprite. The rule is that at least a third of each Clawd's sprite, and of its whole click box, stays
// free of the click boxes above it, and that no two Clawds share a position.

const SCENE_W = 820;
const SCENE_H = 400;
const TAG_STRIP = 16; // keep equal to Office.qml's tagStrip and office.mjs's TAG_STRIP

function spriteBox(o) {
  return { x0: o.left, y0: o.top, x1: o.left + 24 * o.px, y1: o.top + 16 * o.px };
}

function hitBox(o) {
  const b = spriteBox(o);
  return { x0: b.x0, y0: b.y0, x1: b.x1, y1: b.y1 + TAG_STRIP };
}

// How much of `box` no box in `above` covers, as { seen, total } counted on a 2 px grid (every coordinate in
// these layouts is even, so the count is exact).
function free(box, above) {
  let seen = 0;
  let total = 0;
  for (let y = box.y0; y < box.y1; y += 2) {
    for (let x = box.x0; x < box.x1; x += 2) {
      total++;
      if (!above.some((a) => x >= a.x0 && x < a.x1 && y >= a.y0 && y < a.y1)) seen++;
    }
  }
  return { seen, total };
}

// The share of entry i's sprite, and of its whole click box, that the click boxes of entries 0..i-1 leave free.
function clickable(out, i) {
  const above = out.slice(0, i).map(hitBox);
  const sprite = free(spriteBox(out[i]), above);
  const whole = free(hitBox(out[i]), above);
  return { sprite: sprite.seen / sprite.total, whole: whole.seen / whole.total, spriteSeen: sprite.seen, spriteTotal: sprite.total, wholeSeen: whole.seen, wholeTotal: whole.total };
}

function checkCrowd(out, label) {
  const keys = new Set();
  out.forEach((o, i) => {
    const b = spriteBox(o);
    const where = `${label} #${i} (left ${o.left}, top ${o.top}, px ${o.px})`;
    assert.ok(b.x0 >= 0 && b.x1 <= SCENE_W, `${where}: outside the scene sideways`);
    assert.ok(b.y0 >= 0 && b.y1 <= SCENE_H, `${where}: sprite outside the scene`);
    // The name tag stays in the scene too.
    assert.ok(hitBox(o).y1 <= SCENE_H, `${where}: name tag outside the scene`);
    assert.ok(o.px === 3 || o.px === 4, `${where}: px`);
    const key = o.left + ',' + o.top;
    assert.ok(!keys.has(key), `${where}: ${key} is taken by another Clawd`);
    keys.add(key);
    const c = clickable(out, i);
    assert.ok(c.spriteSeen * 3 >= c.spriteTotal, `${where}: only ${c.sprite.toFixed(2)} of its sprite is clickable`);
    assert.ok(c.wholeSeen * 3 >= c.wholeTotal, `${where}: only ${c.whole.toFixed(2)} of its click box is free`);
  });
}

// A small seeded generator, so the random mixes are the same on every run.
function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

test('idle, idle, idle, done: the done Clawd (512, 304) keeps a third of its sprite clickable', () => {
  // A crowd of three Clawds on the couch step into the front row and their tag strips reach over `done`.
  const out = place([sess('a', 'idle'), sess('b', 'idle'), sess('c', 'idle'), sess('d', 'done')]);
  checkCrowd(out, 'idle-idle-idle-done');
  const c = clickable(out, 3);
  assert.ok(c.spriteSeen * 3 >= c.spriteTotal, `done: ${c.sprite.toFixed(2)} of its sprite is clickable`);
});

test('random mixes of 2 to 17 sessions (seeded): every Clawd keeps a third of its real click box', () => {
  const stations = TABLE.map((row) => row[0]).concat(['sideways', undefined]); // two of them fall back to the couch
  const rand = mulberry32(20261219);
  let worst = 1;
  for (let run = 0; run < 300; run++) {
    const n = 2 + Math.floor(rand() * 16); // 2..17
    const sessions = [];
    for (let i = 0; i < n; i++) sessions.push(sess('s' + i, stations[Math.floor(rand() * stations.length)], { subagents: Math.floor(rand() * 3) }));
    const out = place(sessions);
    assert.equal(out.length, n);
    checkCrowd(out, `mix ${run} (${sessions.map((x) => x.station).join(',')})`);
    for (let i = 0; i < n; i++) worst = Math.min(worst, clickable(out, i).sprite);
  }
  assert.ok(worst >= 1 / 3, `the least clickable sprite share was ${worst}`);
});

for (const station of ['waiting', 'web', 'ready', 'bash']) {
  test(`5 sessions at ${station}: all inside the scene, all at different spots, each keeps a third clickable`, () => {
    const sessions = [];
    for (let i = 0; i < 5; i++) sessions.push(sess('s' + i, station));
    const out = place(sessions);
    assert.equal(out.length, 5);
    checkCrowd(out, station);
    // the most urgent one keeps the station's own spot, and every Clawd keeps the station's pose and size
    const one = place([sess('a', station)])[0];
    assert.deepEqual([out[0].left, out[0].top], [one.left, one.top]);
    assert.ok(out.every((o) => o.pose === one.pose && o.px === one.px));
  });
}

test('12 sessions on every station in turn: no spot is shared and every Clawd keeps a third clickable', () => {
  const stations = TABLE.map((row) => row[0]);
  const sessions = [];
  for (let i = 0; i < 12; i++) sessions.push(sess('s' + i, stations[i % stations.length]));
  checkCrowd(place(sessions), 'turns');
});

test('12 sessions at one station, in the back row and in the front row', () => {
  for (const station of ['write', 'web', 'bash', 'waiting', 'ready', 'error', 'idle', 'meeting']) {
    const sessions = [];
    for (let i = 0; i < 12; i++) sessions.push(sess('s' + i, station));
    checkCrowd(place(sessions), station);
  }
});

test('12 sessions in three crowds at the edges of the scene', () => {
  const sessions = [];
  for (let i = 0; i < 5; i++) sessions.push(sess('w' + i, 'waiting'));
  for (let i = 0; i < 4; i++) sessions.push(sess('e' + i, 'web'));
  for (let i = 0; i < 3; i++) sessions.push(sess('b' + i, 'bash'));
  checkCrowd(place(sessions), 'edges');
});

test('every order of the same crowd stays valid (the first entry is always on top)', () => {
  const base = ['web', 'web', 'bash', 'bash', 'waiting', 'ready', 'ready', 'waiting', 'web', 'idle', 'done', 'error'];
  for (let shift = 0; shift < base.length; shift++) {
    const order = base.slice(shift).concat(base.slice(0, shift));
    checkCrowd(place(order.map((st, i) => sess('s' + i, st))), 'shift ' + shift);
  }
});

test('a crowd of 40 at one station still gets 40 different spots inside the scene', () => {
  const sessions = [];
  for (let i = 0; i < 40; i++) sessions.push(sess('s' + i, 'web'));
  const out = place(sessions);
  assert.equal(out.length, 40);
  const keys = new Set(out.map((o) => o.left + ',' + o.top));
  assert.equal(keys.size, 40);
  for (const o of out) {
    const b = spriteBox(o);
    assert.ok(b.x0 >= 0 && b.x1 <= SCENE_W && b.y0 >= 0 && b.y1 <= SCENE_H, `${o.left},${o.top}`);
    assert.ok(hitBox(o).y1 <= SCENE_H, `name tag of ${o.left},${o.top}`);
  }
});

test('placement is the same on every call and does not depend on session ids', () => {
  const mk = (prefix) => ['web', 'web', 'web', 'waiting', 'waiting', 'waiting'].map((st, i) => sess(prefix + i, st));
  const a = place(mk('a')).map((o) => [o.left, o.top]);
  const b = place(mk('zz')).map((o) => [o.left, o.top]);
  assert.deepEqual(a, b);
  assert.deepEqual(place(mk('a')).map((o) => [o.left, o.top]), a);
});

test('clamp honours sceneWidth and px', () => {
  // front row: max left = 500 - 96 = 404; back row: 500 - 72 = 428.
  assert.equal(place([sess('a', 'done')], 500)[0].left, 404);
  assert.equal(place([sess('a', 'web')], 500)[0].left, 428);
  assert.equal(place([sess('a', 'web')], 500)[0].top, 184);
  // a scene narrower than a sprite pins everything at 0
  assert.equal(place([sess('a', 'web')], 50)[0].left, 0);
});

test('test_many_sessions_stay_on_screen: 12 sessions at one station, all returned, all on screen', () => {
  const sessions = [];
  for (let i = 0; i < 12; i++) sessions.push(sess('s' + i, 'write'));
  const out = place(sessions);
  assert.equal(out.length, 12);
  assert.deepEqual(out.map((o) => o.session_id), sessions.map((s) => s.session_id));
  for (const o of out) {
    assert.ok(o.left >= 0 && o.left <= 820 - 72, `left ${o.left}`);
  }
});

test('many sessions in the front row also stay on screen', () => {
  const sessions = [];
  for (let i = 0; i < 12; i++) sessions.push(sess('s' + i, i % 2 ? 'waiting' : 'idle'));
  const out = place(sessions);
  assert.equal(out.length, 12);
  for (const o of out) assert.ok(o.left >= 0 && o.left <= 820 - 96, `left ${o.left}`);
});

test('scarf is the account colour', () => {
  const out = place([
    sess('a', 'think', { account: { label: 'Personal', color: GOLD } }),
    sess('b', 'think', { account: { label: 'Work', color: BLUE } }),
  ]);
  assert.deepEqual(out.map((o) => o.scarf), [GOLD, BLUE]);
});

test('short is the project cut to 12 characters, without an ellipsis', () => {
  const name = (project) => place([sess('a', 'think', { project })])[0].short;
  assert.equal(name('my-project'), 'my-project');
  assert.equal(name('123456789012'), '123456789012');
  assert.equal(name('1234567890123'), '123456789012');
  assert.equal(name('demos playground'), 'demos playgr');
  assert.equal(name('demo-site-api-and-more'), 'demo-site-ap');
  assert.equal(name(''), '');
});

test('poses: meeting is briefing, waiting is waiting, idle is sleeping, the rest follow the station table', () => {
  const poses = {};
  for (const [station, , , , pose] of TABLE) poses[station] = place([sess('a', station)])[0].pose;
  assert.deepEqual(poses, {
    think: 'working', read: 'working', write: 'working', bash: 'working', web: 'working',
    meeting: 'briefing', waiting: 'waiting', done: 'done', error: 'error', idle: 'sleeping', ready: 'ready',
  });
});

test('minis: one per subagent at left 252 + 50 i, top 336', () => {
  const m = (n) => place([sess('a', 'meeting', { subagents: n })])[0].minis;
  assert.deepEqual(m(0), []);
  assert.deepEqual(m(1), [{ left: 252, top: 336 }]);
  assert.deepEqual(m(2), [{ left: 252, top: 336 }, { left: 302, top: 336 }]);
  assert.deepEqual(m(3), [{ left: 252, top: 336 }, { left: 302, top: 336 }, { left: 352, top: 336 }]);
});

test('minis are capped at 3', () => {
  for (const n of [4, 5, 9, 100]) {
    const minis = place([sess('a', 'meeting', { subagents: n })])[0].minis;
    assert.deepEqual(minis.map((x) => x.left), [252, 302, 352], `subagents ${n}`);
  }
});

test('minis belong to the first meeting session only; a second one gets none', () => {
  const out = place([
    sess('a', 'meeting', { subagents: 2 }),
    sess('b', 'meeting', { subagents: 3 }),
  ]);
  assert.equal(out[0].minis.length, 2);
  assert.deepEqual(out[1].minis, []);
  assert.deepEqual(out.map((o) => o.left), [400, 300]);
});

test('the first meeting session owns the minis even when it has no subagents', () => {
  // Only the first meeting session draws minis; a later one never does.
  const out = place([sess('a', 'meeting', { subagents: 0 }), sess('b', 'meeting', { subagents: 2 })]);
  assert.deepEqual(out.map((o) => o.minis), [[], []]);
});

test('subagents on a session that is not in the meeting room draw no minis', () => {
  const out = place([sess('a', 'write', { subagents: 2 }), sess('b', 'waiting', { subagents: 1 })]);
  assert.deepEqual(out.map((o) => o.minis), [[], []]);
});

test('a meeting session later in the list still gets the minis', () => {
  const out = place([sess('a', 'think'), sess('b', 'meeting', { subagents: 1 })]);
  assert.deepEqual(out[1].minis, [{ left: 252, top: 336 }]);
});

test('minis are not clamped or shifted by the Clawd offsets', () => {
  const out = place([sess('a', 'meeting', { subagents: 3 })], 820);
  assert.deepEqual(out[0].minis.map((x) => x.top), [336, 336, 336]);
});

test('bad subagents values count as zero', () => {
  for (const subagents of [undefined, null, -2, 'x', NaN]) {
    const s = sess('a', 'meeting');
    s.subagents = subagents;
    assert.deepEqual(place([s])[0].minis, [], String(subagents));
  }
});

// `clawd-status sessions` also gives each session the `agents` list (what each subagent is doing). This office does not draw
// them: the minis are the station's and the count's. The lead is in the meeting room only while an agent is being briefed
// (the status script decides), so once the agents work the station is the lead's own and no mini is drawn.
test('the agents of a session do not change where it stands or how many minis it gets', () => {
  const agents = [{ id: 'x', type: '', activity: 'brief', detail: 'Briefing', waiting: false, since: 1 },
                  { id: 'y', type: 'Explore', activity: 'bash', detail: 'Bash · npm test', waiting: false, since: 2 }];
  const withAgents = (id, station, subagents) => ({ ...sess(id, station, { subagents }), agents });
  const out = place([withAgents('a', 'meeting', 2), withAgents('b', 'write', 2)]);
  const plain = place([sess('a', 'meeting', { subagents: 2 }), sess('b', 'write', { subagents: 2 })]);
  assert.deepEqual(out, plain);
  assert.equal(out[0].minis.length, 2);
  assert.deepEqual(out[1].minis, []);
});

test('agents of any shape are ignored', () => {
  for (const agents of [undefined, null, 'text', 7, {}, [], [null, 7, 'x', {}], [{ id: 5, activity: ['brief'] }]]) {
    const s = { ...sess('a', 'meeting', { subagents: 1 }), agents };
    assert.deepEqual(place([s]), place([sess('a', 'meeting', { subagents: 1 })]), JSON.stringify(agents));
  }
});

test('an unknown or missing station sits on the couch (idle) rather than crashing', () => {
  const out = place([sess('a', 'sideways'), sess('b', undefined)]);
  assert.deepEqual(out.map((o) => [o.pose, o.top, o.px]), [['sleeping', 284, 4], ['sleeping', 284, 4]]);
});

test('a missing account falls back to the "Other" scarf colour', () => {
  const s = sess('a', 'think');
  delete s.account;
  assert.equal(place([s])[0].scarf, '#c8ced4');
});

test('a scarf colour that is not #rrggbb falls back to the "Other" colour', () => {
  for (const bad of ['gold', '#fff', '#12345', '#1234567', '#ggggggg', '', null, 7, {}, ['#ffe08a']]) {
    const s = sess('a', 'think', { account: { label: 'X', color: bad } });
    assert.equal(place([s])[0].scarf, '#c8ced4', String(bad));
  }
  assert.equal(place([sess('a', 'think', { account: { label: 'X', color: '#AbCdEf' } })])[0].scarf, '#AbCdEf');
});

test('place does not modify its input', () => {
  const input = [sess('a', 'meeting', { subagents: 2 }), sess('b', 'read')];
  const copy = JSON.parse(JSON.stringify(input));
  place(input);
  assert.deepEqual(input, copy);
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
