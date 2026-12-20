// Tests for package/contents/code/history.mjs: the timeline strip of a session row, the Recently finished list and the note
// "while you were away". Run with `node --test tests/`.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  AWAY_AFTER_S, WINDOW_LABEL, formatDuration, agoText, clockText, cleanSegments, layoutStrip, segmentAt, segmentColor, segmentTip,
  timelineText, windowLabel, liveEntry, enabled, recentSummary, endedText, finalStateText, finalStateColor, endedRows, wasAway,
  awaySummary,
} from '../package/contents/code/history.mjs';
import { colors, sizes } from '../package/contents/code/theme.mjs';
import { stateColor } from '../package/contents/code/format.mjs';

const NOW = 1_800_000_000;
const seg = (state, from, to, detail = '', extra = {}) => ({ state, from, to, detail, ...extra });

// ---- durations and clock times ----

test('durations: seconds under a minute, whole minutes, hours with their minutes, days with their hours', () => {
  const rows = [[0, '0 s'], [3, '3 s'], [59, '59 s'], [60, '1 m'], [100, '1 m'], [719, '11 m'], [720, '12 m'], [3599, '59 m'],
    [3600, '1 h'], [7500, '2 h 5 m'], [86399, '23 h 59 m'], [86400, '1 d'], [93600, '1 d 2 h'], [3 * 86400, '3 d']];
  for (const [s, text] of rows) assert.equal(formatDuration(s), text, String(s));
  for (const bad of [-5, NaN, undefined, null, '12', Infinity]) assert.equal(formatDuration(bad), '0 s', String(bad));
});

test('"ago": just now under ten seconds, then the age as the rows say it', () => {
  assert.equal(agoText(0), 'just now');
  assert.equal(agoText(9), 'just now');
  assert.equal(agoText(10), '10 s ago');
  assert.equal(agoText(240), '4 m ago');
  assert.equal(agoText(7500), '2 h 5 m ago');
  assert.equal(agoText(-3), 'just now');
});

test('clock times with an offset from UTC, and in the local time without one', () => {
  const t = Date.UTC(2026, 11, 19, 14, 2, 30) / 1000;
  assert.equal(clockText(t, 0), '14:02');
  assert.equal(clockText(t, 60), '15:02');
  assert.equal(clockText(t, -330), '08:32');
  assert.equal(clockText(Date.UTC(2026, 11, 19, 9, 5) / 1000, 0), '09:05');
  assert.equal(clockText(t), clockText(t, -new Date(t * 1000).getTimezoneOffset()));
  for (const bad of [undefined, null, 'x', NaN, -1]) assert.equal(clockText(bad, 0), '', String(bad));
});

// ---- the segments ----

test('segments: the open one runs to now, the others are kept as they are', () => {
  const out = cleanSegments([seg('working', 100, 160, 'Edit · a.py'), seg('done', 160, null, 'Finished')], 400);
  assert.deepEqual(out, [
    { state: 'working', from: 100, to: 160, open: false, detail: 'Edit · a.py', n: 0 },
    { state: 'done', from: 160, to: 400, open: true, detail: 'Finished', n: 0 },
  ]);
});

test('segments: what is not a segment is left out, and times that go back are put right', () => {
  const raw = [
    null, 5, 'x', [], {}, seg('sleeping', 1, 2), seg('working', 'a', 5), seg('working', 5, 'b'), seg('working', -1, 5), seg('working', NaN, 5),
    seg('working', 100, 160, 'ok'),
    seg('waiting', 150, 200, 'starts before the last one ended'),
    seg('done', 300, 250, 'ends before it starts'),
    seg('error', 250, undefined, 'no to at all'),
  ];
  const out = cleanSegments(raw, 1000);
  assert.deepEqual(out.map((s) => [s.state, s.from, s.to]), [['working', 100, 160], ['waiting', 160, 200], ['done', 300, 300]]);
});

test('segments: neighbours of one state are one, and a folded one is kept apart', () => {
  const out = cleanSegments([
    seg('working', 0, 10, 'Thinking'), seg('working', 10, 30, 'Edit · a.py'), seg('waiting', 30, 40),
    seg('mixed', 40, 50, '9 earlier changes', { n: 9 }), seg('mixed', 50, 60, '2 earlier changes', { n: 2 }),
  ], 100);
  assert.deepEqual(out.map((s) => [s.state, s.from, s.to, s.detail]), [
    ['working', 0, 30, 'Edit · a.py'], ['waiting', 30, 40, ''], ['mixed', 40, 50, '9 earlier changes'], ['mixed', 50, 60, '2 earlier changes'],
  ]);
  assert.equal(out[2].n, 9);
});

test('segments: a detail is one plain line of at most 80 characters', () => {
  const out = cleanSegments([seg('working', 0, 10, 'a\nb\t<b>c</b>\u2028d' + 'x'.repeat(200)), seg('done', 10, 20, 7)], 30);
  assert.ok(out[0].detail.length <= 80);
  assert.ok(!new RegExp('[\\u0000-\\u001f\\u2028\\u2029]').test(out[0].detail));
  assert.ok(out[0].detail.startsWith('a b <b>c</b> d'));   // markup stays text: the QML shows it as plain text
  assert.equal(out[1].detail, '');
});

test('segments: nothing, or not a list, is nothing', () => {
  for (const x of [undefined, null, 5, 'x', {}, []]) assert.deepEqual(cleanSegments(x, 10), []);
});

// ---- the strip ----

const total = (strip) => strip.reduce((a, s) => a + s.w, 0);

test('the strip: widths follow the time and add up to the width, with no gap', () => {
  const segs = cleanSegments([seg('working', 0, 600), seg('waiting', 600, 800), seg('done', 800, null)], 1000);
  const strip = layoutStrip(segs, 800, 3);
  assert.deepEqual(strip.map((s) => [s.x, s.w]), [[0, 480], [480, 160], [640, 160]]);
  assert.equal(total(strip), 800);
  assert.deepEqual(strip.map((s) => s.state), ['working', 'waiting', 'done']);
});

test('the strip: every x and width is a whole number, and the widths add up whatever the proportions', () => {
  for (let trial = 0; trial < 300; trial++) {
    const count = 1 + (trial % 40);
    const raw = [];
    let t = 0;
    for (let i = 0; i < count; i++) {
      const len = ((trial * 7919 + i * 104729) % 5000) + (i % 3 === 0 ? 0 : 1);
      raw.push(seg(['working', 'waiting', 'done', 'error', 'ready'][i % 5], t, t + len));
      t += len;
    }
    const strip = layoutStrip(cleanSegments(raw, t), 100 + (trial % 7) * 120, sizes.timelineMin);
    assert.equal(total(strip), 100 + (trial % 7) * 120, `trial ${trial}`);
    let x = 0;
    for (const s of strip) {
      assert.ok(Number.isInteger(s.x) && Number.isInteger(s.w) && s.w >= 0, `trial ${trial}`);
      assert.equal(s.x, x);
      x += s.w;
    }
  }
});

test('the strip: a three second wait in an hour is still as wide as the minimum, taken off the widest', () => {
  const segs = cleanSegments([seg('working', 0, 1800), seg('waiting', 1800, 1803), seg('working', 1803, 3600)], 3600);
  const strip = layoutStrip(segs, 820, sizes.timelineMin);
  assert.equal(strip[1].w, sizes.timelineMin);
  assert.equal(total(strip), 820);
  assert.ok(Math.abs(strip[0].w - strip[2].w) <= 2);   // the two long ones gave about the same
  // a zero-length one is seen as well
  const zero = layoutStrip(cleanSegments([seg('working', 0, 500), seg('waiting', 500, 500), seg('done', 500, 1000)], 1000), 820, 3);
  assert.equal(zero[1].w, 3);
  assert.equal(total(zero), 820);
});

test('the strip: with more segments than the minimum allows, each gets what there is', () => {
  const raw = [];
  for (let i = 0; i < 20; i++) raw.push(seg(i % 2 ? 'waiting' : 'working', i * 10, i * 10 + 10));
  const strip = layoutStrip(cleanSegments(raw, 200), 50, 5);    // 20 x 5 would be 100 px
  assert.equal(total(strip), 50);
  assert.ok(strip.every((s) => s.w >= 2));
});

test('the strip: no time at all, one segment, no width, no segments', () => {
  assert.deepEqual(layoutStrip(cleanSegments([seg('working', 5, 5)], 5), 100, 3).map((s) => s.w), [100]);
  assert.deepEqual(layoutStrip(cleanSegments([seg('working', 5, null)], 5), 100, 3).map((s) => s.w), [100]);
  assert.deepEqual(layoutStrip(cleanSegments([seg('working', 5, 5), seg('waiting', 5, 5)], 5), 100, 3).map((s) => s.w), [50, 50]);
  assert.deepEqual(layoutStrip([], 100, 3), []);
  assert.deepEqual(layoutStrip(cleanSegments([seg('working', 0, 5)], 5), 0, 3), []);
  assert.deepEqual(layoutStrip(null, 100, 3), []);
  assert.deepEqual(layoutStrip(cleanSegments([seg('working', 0, 5)], 5), 100.9, 3).map((s) => s.w), [100]);
});

test('the strip: a segment is found by the pixel it covers', () => {
  const strip = layoutStrip(cleanSegments([seg('working', 0, 600), seg('waiting', 600, 800), seg('done', 800, null)], 1000), 800, 3);
  assert.equal(segmentAt(strip, 0).state, 'working');
  assert.equal(segmentAt(strip, 479).state, 'working');
  assert.equal(segmentAt(strip, 480).state, 'waiting');
  assert.equal(segmentAt(strip, 799).state, 'done');
  assert.equal(segmentAt(strip, 800), null);
  assert.equal(segmentAt(strip, -1), null);
  assert.equal(segmentAt(null, 5), null);
});

test('segment colours: the state colours of the theme, a muted one for the folded ones', () => {
  for (const state of ['working', 'waiting', 'done', 'error', 'ready']) assert.equal(segmentColor(state), colors[state], state);
  assert.equal(segmentColor('working'), stateColor('working'));
  assert.equal(segmentColor('mixed'), colors.cardBorder);
  assert.notEqual(segmentColor('mixed'), segmentColor('ready'));
});

// ---- tooltips and the line under the strip ----

test('tooltips: state, times and what it was doing', () => {
  const clean = cleanSegments([seg('working', Date.UTC(2026, 11, 19, 14, 2) / 1000, Date.UTC(2026, 11, 19, 14, 14) / 1000, 'Edit · index.md'),
    seg('waiting', Date.UTC(2026, 11, 19, 14, 14) / 1000, Date.UTC(2026, 11, 19, 14, 14, 3) / 1000, 'Wants to run Bash: git push'),
    seg('done', Date.UTC(2026, 11, 19, 14, 14, 3) / 1000, null, 'Finished · 12 m 3 s')], Date.UTC(2026, 11, 19, 14, 30) / 1000);
  assert.equal(segmentTip(clean[0], 0), 'Working 14:02–14:14 · Edit · index.md');
  assert.equal(segmentTip(clean[1], 0), 'Waiting 14:14–14:14 (3 s) · Wants to run Bash: git push');
  assert.equal(segmentTip(clean[2], 0), 'Finished 14:14–now · Finished · 12 m 3 s');
  const folded = cleanSegments([seg('mixed', 0, 3600, '12 earlier changes', { n: 12 })], 3600)[0];
  assert.equal(segmentTip(folded, 0), '12 earlier changes 00:00–01:00');
  assert.equal(segmentTip(null, 0), '');
  assert.equal(segmentTip(cleanSegments([seg('working', 0, 600)], 600)[0], 0), 'Working 00:00–00:10');   // no detail: nothing after
});

test('the line under the strip: working, waiting and how long it has been finished', () => {
  const entry = {
    totals: { ready: 10, working: 720, waiting: 60, done: 240, error: 0 },
    segments: [seg('working', NOW - 1020, NOW - 300), seg('waiting', NOW - 300, NOW - 240), seg('done', NOW - 240, null)],
  };
  assert.equal(timelineText(entry, NOW), 'Working 12 m · waiting 1 m · finished 4 m ago');
  // a session that works now, after an earlier wait
  assert.equal(timelineText({ totals: { working: 3000, waiting: 30 }, segments: [seg('working', NOW - 3030, null)] }, NOW), 'Working 50 m · waiting 30 s');
  // errors, and a first state that is not working
  assert.equal(timelineText({ totals: { waiting: 90, error: 5 }, segments: [seg('error', NOW - 5, null)] }, NOW), 'Waiting 1 m · error 5 s');
  // done for a moment
  assert.equal(timelineText({ totals: { working: 60 }, segments: [seg('working', NOW - 65, NOW - 5), seg('done', NOW - 5, null)] }, NOW),
               'Working 1 m · finished just now');
  // ready, doing nothing yet; and nothing at all
  assert.equal(timelineText({ totals: { ready: 190 }, segments: [seg('ready', NOW - 190, null)] }, NOW), 'Ready 3 m');
  assert.equal(timelineText({ totals: {}, segments: [] }, NOW), 'No activity recorded yet');
  assert.equal(timelineText(null, NOW), '');
  // a session that finished long ago has its finish in days
  assert.equal(timelineText({ totals: { working: 120 }, segments: [seg('working', 0, 120), seg('done', 120, null)] }, 120 + 2 * 86400), 'Working 2 m · finished 2 d ago');
});

test('the window label says so only when the script cut the timeline', () => {
  assert.equal(windowLabel({ clipped: true }), WINDOW_LABEL);
  assert.equal(windowLabel({ clipped: false }), '');
  assert.equal(windowLabel(null), '');
  assert.equal(WINDOW_LABEL, 'last 24 h');
});

test('an entry is found by its session id, and the history is on only when the document says so', () => {
  const doc = { enabled: true, live: [null, { session_id: 'a', segments: [] }, { session_id: 'b' }] };
  assert.equal(liveEntry(doc, 'b').session_id, 'b');
  assert.equal(liveEntry(doc, 'c'), null);
  assert.equal(liveEntry(null, 'a'), null);
  assert.equal(liveEntry({ live: 'x' }, 'a'), null);
  assert.equal(enabled(doc), true);
  for (const bad of [null, undefined, {}, { enabled: 'yes' }, { enabled: false }, 5]) assert.equal(enabled(bad), false);
});

// ---- Recently finished ----

test('the summary line of the list', () => {
  assert.equal(recentSummary(0), 'No sessions ended in the last 24 h');
  assert.equal(recentSummary(1), '1 session ended in the last 24 h');
  assert.equal(recentSummary(3), '3 sessions ended in the last 24 h');
  assert.equal(recentSummary(undefined), 'No sessions ended in the last 24 h');
  assert.equal(recentSummary(-4), 'No sessions ended in the last 24 h');
});

test('how an ended session is described', () => {
  assert.equal(endedText(3), 'ended just now');
  assert.equal(endedText(7500), 'ended 2 h 5 m ago');
  assert.equal(finalStateText('done'), 'Finished');
  assert.equal(finalStateText('error'), 'Error');
  assert.equal(finalStateText('working'), 'Closed while working');
  assert.equal(finalStateText('waiting'), 'Closed while waiting for you');
  assert.equal(finalStateText('ready'), 'Closed');
  assert.equal(finalStateText('what'), 'Closed');
  assert.equal(finalStateColor('done'), colors.done);
  assert.equal(finalStateColor('error'), colors.error);
  assert.equal(finalStateColor('working'), colors.idle);
});

const ended = (id, over = {}) => ({
  session_id: id, project: 'blog', account: { label: 'Personal', color: '#ffe08a' }, final_state: 'done', detail: 'Finished · 8 m 20 s',
  ended_at: NOW - 7500, started_at: NOW - 9000, duration_s: 1500, working_s: 900, waiting_s: 60, lost: false, ...over,
});

test('the rows of the list: project, account in its colour, final state, when, how long', () => {
  const rows = endedRows({ ended: [ended('a'), ended('b', { project: 'api-server', final_state: 'working', account: { label: 'Work', color: '#5aa9e6' }, ended_at: NOW - 20, lost: true })] }, NOW);
  assert.equal(rows.length, 2);
  assert.deepEqual({ ...rows[0], tip: undefined }, {
    key: 'a', project: 'blog', acctLabel: 'Personal', acctColor: '#ffe08a', stateText: 'Finished', stateColor: colors.done,
    endedText: 'ended 2 h 5 m ago', totalText: '25 m in all', tip: undefined,
  });
  assert.equal(rows[0].tip, 'blog · Finished\nWorked 15 m, waited for you 1 m, 25 m in all\nFinished · 8 m 20 s');
  assert.equal(rows[1].stateText, 'Closed while working');
  assert.equal(rows[1].endedText, 'ended 20 s ago');
  assert.ok(rows[1].tip.startsWith('api-server · Closed while working (the session was closed without saying so)'));
});

test('the rows of the list: an entry the script would not write is left out, and the texts are plain', () => {
  const rows = endedRows({ ended: [
    null, 5, 'x', {}, { session_id: 5 }, ended('a', { ended_at: 'soon' }), ended('b', { duration_s: -1 }), ended('c'), ended('c'),
    ended('d', { project: '<b>x</b>\nname', account: { label: 5, color: 'red' }, final_state: 7 }),
  ] }, NOW);
  assert.deepEqual(rows.map((r) => r.key), ['c', 'd']);
  assert.equal(rows[1].project, '<b>x</b> name');
  assert.equal(rows[1].acctLabel, 'Other');
  assert.equal(rows[1].acctColor, colors.otherAccount);
  assert.equal(rows[1].stateText, 'Closed');
  assert.deepEqual(endedRows(null, NOW), []);
  assert.deepEqual(endedRows({ ended: 'x' }, NOW), []);
});

// ---- while you were away ----

test('away: only after more than ten minutes closed, and only when the popup was seen closed', () => {
  assert.equal(AWAY_AFTER_S, 600);
  assert.equal(wasAway(1000, 1600), false);
  assert.equal(wasAway(1000, 1601), true);
  assert.equal(wasAway(1000, 1700, 60), true);
  assert.equal(wasAway(0, 99999), false);
  assert.equal(wasAway(undefined, 99999), false);
  assert.equal(wasAway(1000, 'x'), false);
  assert.equal(wasAway(-5, 99999), false);
});

const SINCE = NOW - 3600;
const live = (id, segments) => ({ session_id: id, project: id, account: {}, started_at: segments.length ? segments[0].from : 0, clipped: false, segments, totals: {} });

test('away: what finished and what needs you since you last looked', () => {
  const doc = {
    now: NOW,
    live: [
      live('a', [seg('working', SINCE - 600, SINCE + 600), seg('waiting', SINCE + 600, null)]),                       // needs you, new
      live('b', [seg('working', SINCE - 600, SINCE + 100), seg('done', SINCE + 100, null)]),                        // finished
      live('c', [seg('working', SINCE - 600, SINCE + 100), seg('done', SINCE + 100, SINCE + 200), seg('working', SINCE + 200, SINCE + 300), seg('done', SINCE + 300, null)]),   // finished, twice
      live('d', [seg('working', SINCE - 600, null)]),                                                              // nothing new
      live('e', [seg('waiting', SINCE - 600, null)]),                                                              // was waiting when you left
      live('f', [seg('working', SINCE - 600, SINCE + 100), seg('error', SINCE + 100, null)]),                       // an error
    ],
    ended: [ended('x', { ended_at: SINCE + 50 }), ended('y', { ended_at: SINCE - 50 })],
  };
  assert.equal(awaySummary(doc, SINCE), '1 needs you · 1 error · 2 finished · 1 ended since you last looked');
});

test('away: the words follow the numbers', () => {
  const two = { now: NOW, live: [live('a', [seg('waiting', SINCE + 5, null)]), live('b', [seg('waiting', SINCE + 6, null)]),
    live('c', [seg('error', SINCE + 5, null)]), live('d', [seg('error', SINCE + 5, null)])], ended: [] };
  assert.equal(awaySummary(two, SINCE), '2 need you · 2 errors since you last looked');
  assert.equal(awaySummary({ now: NOW, live: [live('a', [seg('done', SINCE + 5, null)])], ended: [] }, SINCE), '1 finished since you last looked');
});

test('away: a session that was waiting and went on is not asking for you now', () => {
  const doc = { now: NOW, live: [live('a', [seg('waiting', SINCE + 5, SINCE + 50), seg('working', SINCE + 50, null)])], ended: [] };
  assert.equal(awaySummary(doc, SINCE), '');
});

test('away: nothing happened, or nothing to go by, says nothing', () => {
  assert.equal(awaySummary({ now: NOW, live: [], ended: [] }, SINCE), '');
  assert.equal(awaySummary({ now: NOW, live: [live('a', [seg('working', SINCE - 5, null)])], ended: [ended('x', { ended_at: SINCE - 1 })] }, SINCE), '');
  for (const bad of [null, undefined, 5, 'x', {}, { live: 'x', ended: 5 }]) assert.equal(awaySummary(bad, SINCE), '', String(bad));
  assert.equal(awaySummary({ now: NOW, live: [], ended: [ended('x')] }, 0), '');
  assert.equal(awaySummary({ now: NOW, live: [], ended: [ended('x')] }, undefined), '');
  assert.equal(awaySummary({ now: NOW, live: [null, 5, { segments: 'x' }], ended: [null, {}] }, SINCE), '');
});

test('away: the folded oldest segment never counts', () => {
  const doc = { now: NOW, live: [live('a', [seg('mixed', SINCE + 1, SINCE + 100, '5 earlier changes', { n: 5 }), seg('working', SINCE + 100, null)])], ended: [] };
  assert.equal(awaySummary(doc, SINCE), '');
});
