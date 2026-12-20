// Tests for package/contents/code/compact.mjs: what the popup gives up, in what order, to fit the screen.
import test from 'node:test';
import assert from 'node:assert/strict';
import { pickLevel, servicesSummary, LEVELS, FRAME_MARGIN, OPEN_ROW } from '../package/contents/code/compact.mjs';

// the classic office at its normal load: a header, 6 rows of list at most, a Recently finished line and three services
const SPEC = {
  chrome: 32 + 54 + 36 + 5 * 12 + 1,
  officeWidth: 820,
  officeHeight: 400,
  side: 32,
  list: { full: 6 * 44 + 5 * 2, compact: 3 * 44 + 2 * 2 },
  services: { full: 190, folded: 44 },
};
const natural = SPEC.chrome + 400 + SPEC.list.full + 190;

test('the levels: full size, then a short list and folded services, then 0.75, then 0.5, then 0.5 with two rows', () => {
  assert.deepEqual(LEVELS.map((l) => [l.zoom, l.rows, l.folded]), [[1, 6, false], [1, 3, true], [0.75, 3, true], [0.5, 3, true], [0.5, 2, true]]);
});

test('with room enough (or no limit) the popup is not compact', () => {
  for (const avail of [null, undefined, {}, { width: 0, height: 0 }, { width: 1e6, height: 1e6 }, { width: NaN, height: NaN }, { width: 3000, height: natural + OPEN_ROW[0] + FRAME_MARGIN }]) {
    const p = pickLevel(SPEC, avail);
    assert.deepEqual([p.index, p.compact, p.zoom, p.rows, p.folded, p.fits], [0, false, 1, 6, false, true], JSON.stringify(avail));
    assert.equal(p.height, natural);
    assert.equal(p.width, 852);
  }
});

test('one pixel short of the height (and of the room for an opened row): a short list and folded services, the office at its size', () => {
  const p = pickLevel(SPEC, { width: 3000, height: natural + OPEN_ROW[0] + FRAME_MARGIN - 1 });
  assert.deepEqual([p.index, p.compact, p.zoom, p.rows, p.folded, p.fits], [1, true, 1, 3, true, true]);
  assert.equal(p.height, SPEC.chrome + 400 + SPEC.list.compact + 44);
});

test('still too tall: the office at 0.75, and only after that at 0.5; the first level that fits wins', () => {
  const compactH = SPEC.chrome + 400 + SPEC.list.compact + 44;
  let p = pickLevel(SPEC, { width: 3000, height: compactH + OPEN_ROW[1] + FRAME_MARGIN - 1 });
  assert.deepEqual([p.index, p.zoom, p.fits], [2, 0.75, true]);
  assert.equal(p.height, compactH - 100);
  assert.equal(p.width, 615 + 32);
  p = pickLevel(SPEC, { width: 3000, height: compactH - 100 + OPEN_ROW[2] + FRAME_MARGIN - 1 });
  assert.deepEqual([p.index, p.zoom, p.fits], [3, 0.5, true]);
  // nothing fits: the smallest, said so
  p = pickLevel(SPEC, { width: 3000, height: 300 });
  assert.deepEqual([p.index, p.zoom, p.fits], [4, 0.5, false]);
  // the last resort, two rows in the list, is taken only when three do not fit (a spec without `tight` has none to offer)
  const tight = { ...SPEC, list: { ...SPEC.list, tight: SPEC.list.compact - 50 } };
  const h3 = SPEC.chrome + 200 + SPEC.list.compact + 44;
  p = pickLevel(tight, { width: 3000, height: h3 + FRAME_MARGIN - 1 });
  assert.deepEqual([p.index, p.rows, p.fits], [4, 2, true]);
  p = pickLevel(SPEC, { width: 3000, height: h3 + FRAME_MARGIN - 1 });
  assert.equal(p.fits, false);
});

test('a popup too wide for the screen is scaled even when it is short enough', () => {
  const wide = { ...SPEC, officeWidth: 1280 };
  let p = pickLevel(wide, { width: 1312 + FRAME_MARGIN, height: 5000 });
  assert.deepEqual([p.index, p.zoom], [0, 1]);
  p = pickLevel(wide, { width: 1312 + FRAME_MARGIN - 1, height: 5000 });
  assert.deepEqual([p.index, p.zoom, p.rows, p.folded, p.width], [2, 0.75, 3, true, 960 + 32], 'the narrower level is the first with the width, and it is compact too');
  p = pickLevel(wide, { width: 1000, height: 5000 });
  assert.deepEqual([p.zoom, p.width], [0.5, 640 + 32]);
});

test('a popup without services has nothing to fold and nothing to add', () => {
  const none = { ...SPEC, services: null };
  const full = pickLevel(none, null);
  assert.equal(full.height, SPEC.chrome + 400 + SPEC.list.full);
  const p = pickLevel(none, { width: 3000, height: full.height + OPEN_ROW[0] + FRAME_MARGIN - 1 });
  assert.deepEqual([p.index, p.folded], [1, false]);
  assert.equal(p.height, SPEC.chrome + 400 + SPEC.list.compact);
});

test('the sizes the owner cares about: every style at 1920 x 1080 and 1366 x 768 ends with a popup that fits', () => {
  // the popup's measured parts per style (the office size is the style's)
  const styles = { classic: [820, 400], wide: [1280, 400], floors: [872, 640], open: [1040, 560] };
  for (const [id, [w, h]] of Object.entries(styles)) {
    const spec = { ...SPEC, officeWidth: w, officeHeight: h };
    const hd = pickLevel(spec, { width: 1920, height: 1080 - 44 });
    assert.ok(hd.fits, `${id} at 1920 x 1080 leaves ${hd.height} px`);
    assert.ok(hd.compact, `${id} at 1080p is compact`);
    const small = pickLevel(spec, { width: 1366, height: 768 - 44 });
    assert.ok(small.fits, `${id} at 1366 x 768 leaves ${small.height} px`);
  }
});

test('servicesSummary says how many run and how many are stopped', () => {
  assert.equal(servicesSummary(2, 1), '2 running · 1 stopped');
  assert.equal(servicesSummary(3, 0), '3 running');
  assert.equal(servicesSummary(0, 2), '2 stopped');
  assert.equal(servicesSummary(0, 0), '');
});

test('on a small screen with no room for an opened row, the most compact level that fits with every row closed is taken (the last one: the list takes the room that is left)', () => {
  const h3 = SPEC.chrome + 200 + SPEC.list.compact + 44;
  const p = pickLevel(SPEC, { width: 3000, height: h3 + 10 + FRAME_MARGIN });
  assert.deepEqual([p.index, p.zoom, p.fits, p.roomy], [4, 0.5, true, false]);
  const roomy = pickLevel(SPEC, { width: 3000, height: h3 + OPEN_ROW[3] + FRAME_MARGIN });
  assert.deepEqual([roomy.index, roomy.roomy], [3, true]);
  // an earlier level that is roomy beats a later one: the order is the order of giving up
  const early = pickLevel(SPEC, { width: 3000, height: SPEC.chrome + 400 + SPEC.list.compact + 44 + OPEN_ROW[1] + FRAME_MARGIN });
  assert.deepEqual([early.index, early.roomy], [1, true]);
});

test('the popup is never narrower than its minimum content width, and a smaller office is centred on that', () => {
  const spec = { ...SPEC, minWidth: 700 };
  assert.equal(pickLevel(spec, null).width, 852);                    // a wide office is as wide as itself
  const small = pickLevel(spec, { width: 1366, height: 700 });
  assert.equal(small.zoom, 0.5);
  assert.equal(small.width, 700 + 32);                                // 410 px of office on a 700 px band
  // a screen narrower than the minimum cannot be helped: the smallest level, said not to fit
  const none = pickLevel(spec, { width: 600, height: 5000 });
  assert.deepEqual([none.zoom, none.fits], [0.5, false]);
  // without the key nothing is added
  assert.equal(pickLevel(SPEC, { width: 3000, height: SPEC.chrome + 400 + SPEC.list.compact + 44 + OPEN_ROW[1] + FRAME_MARGIN }).width, 852);
});

test('the level never gets more compact as the room grows: a sweep of heights and widths in every style, usage on and off', async () => {
  const { STYLES, STYLE_ORDER } = await import('../package/contents/code/styles.mjs');
  for (const id of STYLE_ORDER) {
    const st = STYLES[id];
    for (const footer of [0, 22]) {
      const spec = { ...SPEC, officeWidth: st.width, officeHeight: st.height, chrome: SPEC.chrome + footer, list: { ...SPEC.list, tight: SPEC.list.compact - 50 } };
      let last = -1;
      for (let h = 300; h <= 2200; h += 4) {
        const index = pickLevel(spec, { width: 3000, height: h }).index;
        assert.ok(last < 0 || index <= last, `${id} footer ${footer}: at height ${h} the level went from ${last} to ${index}`);
        last = index;
      }
      last = -1;
      for (let w = 400; w <= 2400; w += 4) {
        const index = pickLevel(spec, { width: w, height: 3000 }).index;
        assert.ok(last < 0 || index <= last, `${id} footer ${footer}: at width ${w} the level went from ${last} to ${index}`);
        last = index;
      }
      last = -1;
      for (let h = 300; h <= 1300; h += 10) { // and with both growing together (a screen size)
        const index = pickLevel(spec, { width: Math.round(h * 16 / 9), height: h }).index;
        assert.ok(last < 0 || index <= last, `${id} footer ${footer}: at ${h} (16:9) the level went from ${last} to ${index}`);
        last = index;
      }
    }
  }
});
