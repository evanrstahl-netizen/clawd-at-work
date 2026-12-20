// Tests for package/contents/code/sprite.mjs.
// The golden tests do not hold copied cell lists: they run the reference
// component from docs/reference/Clawd.dc.html (tests/helpers/reference_clawd.mjs)
// and compare cell for cell, in order.
import test from 'node:test';
import assert from 'node:assert/strict';
import { frame, needsTimer } from '../package/contents/code/sprite.mjs';
import { referenceFrame } from './helpers/reference_clawd.mjs';

const POSES = ['ready', 'working', 'briefing', 'waiting', 'done', 'error', 'sleeping'];
// Every pose's animation repeats within lcm(4, 12, 24, 16, 30) = 240 ticks.
const CYCLE = 240;
const SCARF = '#5aa9e6';

function assertMatchesReference(pose, t, still) {
  const want = referenceFrame(pose, t, still, SCARF);
  const got = frame(pose, t, still);
  const where = `${pose} t=${t} still=${still}`;
  assert.deepEqual(got.body, want.body, `body cells, ${where}`);
  assert.deepEqual(got.eye, want.eye, `eye cells, ${where}`);
  assert.deepEqual(got.accent, want.accent, `accent cells, ${where}`);
  assert.deepEqual(got.scarfRow, want.scarfRow, `scarf row cells, ${where}`);
  assert.equal(got.accentColor, want.accentColor, `accent colour, ${where}`);
}

test('golden: every pose at t = 0 matches the reference', () => {
  for (const pose of POSES) assertMatchesReference(pose, 0, false);
});

test('golden: every pose at one animated t matches the reference', () => {
  // t = 7: working s=3, waiting arm down, briefing dot at (7>>1)%3 = 0 and arm down,
  // done mid-hop, error neither shake tick, sleeping k=1, ready eyes open.
  for (const pose of POSES) assertMatchesReference(pose, 7, false);
});

test('golden: every pose at every t of its full cycle (and far beyond) matches the reference', () => {
  for (const pose of POSES) {
    for (let t = 0; t < CYCLE + 30; t++) assertMatchesReference(pose, t, false);
    for (const t of [1000, 12345, 999983]) assertMatchesReference(pose, t, false);
  }
});

test('golden: still = true matches the reference in reduced-motion mode, for any t', () => {
  for (const pose of POSES) {
    for (const t of [0, 1, 2, 5, 13, 29, 30, 31, 100, 239]) assertMatchesReference(pose, t, true);
  }
});

test('frame(..., still = true) is the same frame for all t', () => {
  for (const pose of POSES) {
    const first = frame(pose, 0, true);
    for (let t = 0; t < CYCLE + 30; t++) {
      assert.deepEqual(frame(pose, t, true), first, `${pose} t=${t}`);
    }
  }
});

test('animated poses really move: working, waiting, briefing, done, error, sleeping and ready change over a cycle', () => {
  for (const pose of POSES) {
    const seen = new Set();
    for (let t = 0; t < CYCLE; t++) seen.add(JSON.stringify(frame(pose, t, false)));
    assert.ok(seen.size > 1, `${pose} never changes`);
  }
});

test('offset convention: body, eye and scarfRow are already shifted by ox, oy; accent is absolute', () => {
  // ready, t = 5 (eyes open): the top-left body cell of the reference grid is (3, 0).
  const ready = frame('ready', 5, false);
  assert.equal(ready.ox, 3);
  assert.equal(ready.oy, 5);
  assert.deepEqual(ready.body[0], [3 + 3, 0 + 5]);
  // eyes at x 5 and 12, y 2 and 3, shifted
  assert.deepEqual(ready.eye, [[5 + 3, 2 + 5], [12 + 3, 2 + 5], [5 + 3, 3 + 5], [12 + 3, 3 + 5]]);
  // ready blinks on t % 30 < 2: only the lower eye cells remain
  assert.deepEqual(frame('ready', 0, false).eye, [[5 + 3, 3 + 5], [12 + 3, 3 + 5]]);
  assert.deepEqual(frame('ready', 0, true).eye, ready.eye);
  // scarf: 12 cells on body row 6
  assert.equal(ready.scarfRow.length, 12);
  assert.deepEqual(ready.scarfRow[0], [3 + 3, 6 + 5]);
  assert.deepEqual(ready.scarfRow[11], [14 + 3, 6 + 5]);
  // sleeping, still: accent "z" cells are not shifted
  const sleeping = frame('sleeping', 0, true);
  assert.deepEqual(sleeping.accent[0], [18 + 1 + 0, 2 - 1 + 0]);
  assert.equal(sleeping.accentColor, '#a1a9b1');
});

test('ox and oy follow the reference: error shake and hop, working bob', () => {
  assert.deepEqual([frame('error', 0, false).ox, frame('error', 0, false).oy], [4, 7]);
  assert.equal(frame('error', 1, false).ox, 2);
  assert.equal(frame('error', 2, false).ox, 3);
  assert.equal(frame('error', 0, true).ox, 3);
  assert.equal(frame('working', 0, false).oy, 5);
  assert.equal(frame('working', 1, false).oy, 6);
  assert.equal(frame('done', 3, false).oy, 5 - 3); // top of the hop: reference hop[3] = -3
  assert.equal(frame('done', 3, true).oy, 5); // reduced motion sits still
});

test('accent colours per pose', () => {
  const want = {
    ready: '#3daee9', working: '#3daee9', briefing: '#fcfcfc', waiting: '#f67400',
    done: '#27ae60', error: '#ff6b6b', sleeping: '#a1a9b1',
  };
  for (const pose of POSES) assert.equal(frame(pose, 0, false).accentColor, want[pose], pose);
});

test('an unknown pose draws like the reference does (default body, no accent)', () => {
  const want = referenceFrame('nonsense', 3, false, SCARF);
  const got = frame('nonsense', 3, false);
  assert.deepEqual(got.body, want.body);
  assert.deepEqual(got.eye, want.eye);
  assert.deepEqual(got.accent, want.accent);
  assert.equal(got.accentColor, want.accentColor);
});

test('every call returns fresh arrays: mutating a result does not change the next one', () => {
  for (const pose of POSES) {
    const before = structuredClone(frame(pose, 5, false));
    const a = frame(pose, 5, false);
    a.body.length = 0;
    a.eye.push([99, 99]);
    a.accent.push([99, 99]);
    a.scarfRow.length = 0;
    assert.deepEqual(frame(pose, 5, false), before, pose);
  }
});

test('every cell lies inside the 24x16 grid for every pose and tick', () => {
  for (const pose of POSES) {
    for (let t = 0; t < CYCLE; t++) {
      const f = frame(pose, t, false);
      for (const list of [f.body, f.eye, f.accent, f.scarfRow]) {
        for (const [x, y] of list) {
          assert.ok(x >= 0 && x < 24 && y >= 0 && y < 16, `${pose} t=${t} cell ${x},${y}`);
        }
      }
    }
  }
});

test('needsTimer: true for working, briefing and waiting only', () => {
  assert.equal(needsTimer('working'), true);
  assert.equal(needsTimer('briefing'), true);
  assert.equal(needsTimer('waiting'), true);
  for (const pose of ['ready', 'done', 'error', 'sleeping', 'nonsense', undefined]) {
    assert.equal(needsTimer(pose), false, String(pose));
  }
});
