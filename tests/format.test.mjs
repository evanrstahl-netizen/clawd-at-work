// Tests for package/contents/code/format.mjs: state names and colours, the header summary, ages, and the
// shell quoting that keeps a folder name or a session id from becoming a command.
import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import {
  stateLabel, stateColor, poseOfState, summary, formatAge, shellQuote, firstLine, accountColor, stateNote, detailLine,
} from '../package/contents/code/format.mjs';

// ---- shellQuote: what /bin/sh sees must be exactly the text ----

function viaShell(text) {
  return execFileSync('/bin/sh', ['-c', 'printf %s ' + shellQuote(text)], { encoding: 'utf8' });
}

test('shellQuote wraps in single quotes and escapes embedded single quotes', () => {
  assert.equal(shellQuote('plain'), "'plain'");
  assert.equal(shellQuote(''), "''");
  assert.equal(shellQuote("it's"), "'it'\\''s'");
  assert.equal(shellQuote("''"), "''\\'''\\'''");
});

test('shellQuote keeps spaces, quotes, $, backticks, ; & | and newlines as plain text in a real shell', () => {
  // Each of these would run or expand if it reached the shell unquoted; the shell must hand back the same text.
  const nasty = [
    'a b',
    '/home/user/my folder/x y',
    "it's",
    'say "hi"',
    '$HOME',
    '${HOME}',
    '$(echo injected)',
    '`echo injected`',
    '; echo injected',
    'a && b || c | d > e < f &',
    '*?[a-z]~',
    '-n',
    '--help',
    'back\\slash',
    'line one\nline two',
    'tab\there',
    "a'b\"c$d`e",
    '',
    '日本語 ünï',
  ];
  for (const text of nasty) assert.equal(viaShell(text), text, JSON.stringify(text));
});

test('shellQuote turns non-strings into their text', () => {
  assert.equal(shellQuote(42), "'42'");
  assert.equal(viaShell(null), 'null');
});

// ---- formatAge ----

test('formatAge: the boundaries', () => {
  const table = [
    [0, 'just now'], [9, 'just now'], [10, '10 s'], [59, '59 s'], [60, '1 m'], [119, '1 m'], [120, '2 m'],
    [3599, '59 m'], [3600, '1 h'], [3659, '1 h'], [3660, '1 h 1 m'], [7500, '2 h 5 m'], [86399, '23 h 59 m'],
    [86400, '1 d'], [172800, '2 d'], [200000, '2 d'],
  ];
  for (const [seconds, text] of table) assert.equal(formatAge(seconds), text, String(seconds));
});

test('formatAge: bad input reads as just now', () => {
  for (const v of [-5, NaN, undefined, null, 'x', '', {}]) assert.equal(formatAge(v), 'just now', String(v));
  assert.equal(formatAge('42'), '42 s');
  assert.equal(formatAge(42.9), '42 s');
});

// ---- summary ----

test('summary: counts by state in urgency order, labels in lower case, joined by a middle dot', () => {
  const list = [{ state: 'idle' }, { state: 'working' }, { state: 'waiting' }, { state: 'working' }, { state: 'done' },
    { state: 'error' }, { state: 'ready' }];
  assert.equal(summary(list), '1 needs you · 1 error · 2 working · 1 finished · 1 ready · 1 idle');
});

test('summary: the verb agrees with the number of sessions that need you', () => {
  const waiting = (n) => Array.from({ length: n }, () => ({ state: 'waiting' }));
  assert.equal(summary(waiting(1)), '1 needs you');
  assert.equal(summary(waiting(2)), '2 need you');
  assert.equal(summary([...waiting(3), { state: 'working' }]), '3 need you · 1 working');
  // the worst realistic header: every state at once
  const all = [...waiting(2), { state: 'error' }, ...Array(4).fill({ state: 'working' }), ...Array(3).fill({ state: 'done' }),
    ...Array(2).fill({ state: 'idle' })];
  assert.equal(summary(all), '2 need you · 1 error · 4 working · 3 finished · 2 idle');
});

test('summary: nothing, and a state with no sessions, give no part', () => {
  assert.equal(summary([]), '');
  assert.equal(summary(undefined), '');
  assert.equal(summary(null), '');
  assert.equal(summary([{ state: 'working' }]), '1 working');
});

test('summary: unknown states are left out and never break it', () => {
  const list = [
    { state: 'banana' }, { state: 'constructor' }, { state: '__proto__' }, { state: 'toString' }, { state: 'hasOwnProperty' },
    { state: undefined }, { state: null }, {}, null, undefined, 'working',
    { state: 'working' },
  ];
  assert.equal(summary(list), '1 working');
  assert.equal(summary([{ state: 'constructor' }]), '');
});

// ---- stateLabel, stateColor, poseOfState ----

test('stateLabel, stateColor and poseOfState: every known state', () => {
  const table = {
    waiting: ['Needs you', '#f67400', 'waiting'],
    error: ['Error', '#ff6b6b', 'error'],
    working: ['Working', '#3daee9', 'working'],
    done: ['Finished', '#27ae60', 'done'],
    ready: ['Ready', '#a1a9b1', 'ready'],
    idle: ['Idle', '#a1a9b1', 'sleeping'],
  };
  for (const [state, [label, color, pose]] of Object.entries(table)) {
    assert.equal(stateLabel(state), label, state);
    assert.equal(stateColor(state), color, state);
    assert.equal(poseOfState(state), pose, state);
  }
});

test('poseOfState: no state, null, and names that exist on every object all read as sleeping', () => {
  for (const v of ['', null, undefined, 'constructor', '__proto__', 'toString', 'hasOwnProperty', 'banana', 0]) {
    assert.equal(poseOfState(v), 'sleeping', String(v));
  }
});

test('stateColor: unknown states are the idle grey', () => {
  for (const v of ['', null, undefined, 'constructor', '__proto__', 'banana']) assert.equal(stateColor(v), '#a1a9b1', String(v));
});

test('stateLabel: an unknown state shows as its own text; no state shows as nothing', () => {
  assert.equal(stateLabel('constructor'), 'constructor');
  assert.equal(stateLabel('banana'), 'banana');
  assert.equal(stateLabel(''), '');
  assert.equal(stateLabel(null), '');
  assert.equal(stateLabel(undefined), '');
});

// ---- accountColor: accounts.json can hold anything, the rows take #rrggbb only ----

test('accountColor passes #rrggbb through and falls back to the "Other" grey for anything else', () => {
  assert.equal(accountColor('#ffe08a'), '#ffe08a');
  assert.equal(accountColor('#5AA9E6'), '#5AA9E6');
  const other = '#c8ced4';
  for (const bad of ['gold', 'red', '#fff', '#ffe08', '#ffe08a0', '#ffe08g', 'ffe08a', '#ffe08a ', ' #ffe08a', 'rgb(1,2,3)',
    '#ffe08a;', '', '#', null, undefined, 12, true, {}, [], ['#ffe08a']]) {
    assert.equal(accountColor(bad), other, String(bad));
  }
});

// ---- firstLine ----

test('firstLine: the first non-empty trimmed line, or nothing', () => {
  assert.equal(firstLine('tab closed\n'), 'tab closed');
  assert.equal(firstLine('\n  \n  tab closed  \nmore'), 'tab closed');
  assert.equal(firstLine('tab closed\r\nmore'), 'tab closed');
  assert.equal(firstLine(''), '');
  assert.equal(firstLine('\n\n \t \n'), '');
  assert.equal(firstLine(undefined), '');
  assert.equal(firstLine(null), '');
  assert.equal(firstLine(12), '12');
});

// ---- stateNote and detailLine: a state that clawd-status corrected or marked says so ----

test('stateNote: nothing for a state that is the hook\'s own', () => {
  for (const s of [{}, { state: 'working', detail: 'Bash · ls' }, { state_source: 'hook' }, { stale: false, stale_s: 900 }, null, undefined, 'x']) {
    assert.equal(stateNote(s), '', JSON.stringify(s));
  }
});

test('stateNote: a corrected state says what the correction was', () => {
  assert.equal(stateNote({ state_source: 'inferred', inferred: 'approved' }), 'inferred: approved');
  assert.equal(stateNote({ state_source: 'inferred', inferred: 'interrupted' }), 'inferred: interrupted');
  // a reason this widget does not know is still shown as inferred, never as the hook's word
  assert.equal(stateNote({ state_source: 'inferred', inferred: 'something-new' }), 'inferred');
  assert.equal(stateNote({ state_source: 'inferred' }), 'inferred');
});

test('stateNote: a session with no events for a while says for how long', () => {
  assert.equal(stateNote({ stale: true, stale_s: 600 }), 'no activity for 10 m');
  assert.equal(stateNote({ stale: true, stale_s: 7500 }), 'no activity for 2 h 5 m');
  assert.equal(stateNote({ stale: true, stale_s: 200000 }), 'no activity for 2 d');
  assert.equal(stateNote({ stale: true }), 'no activity for a while');
  // only the exact boolean counts, so a stray value in the document cannot dim a row
  for (const v of ['true', 1, 'yes', {}, null]) assert.equal(stateNote({ stale: v, stale_s: 900 }), '', String(v));
});

test('stateNote: a correction wins over a marker, and the note is plain text', () => {
  assert.equal(stateNote({ state_source: 'inferred', inferred: 'approved', stale: true, stale_s: 900 }), 'inferred: approved');
  for (const s of [{ state_source: 'inferred', inferred: '<b>x</b>' }, { stale: true, stale_s: '<b>9</b>' }]) {
    assert.ok(!stateNote(s).includes('<'), JSON.stringify(s));
  }
});

test('detailLine: the hook\'s detail, with the note in front when there is one', () => {
  assert.equal(detailLine({ detail: 'Bash · ls' }), 'Bash · ls');
  assert.equal(detailLine({ detail: 'Bash · sleep 40', state_source: 'inferred', inferred: 'interrupted' }),
    'inferred: interrupted · Bash · sleep 40');
  assert.equal(detailLine({ detail: 'Thinking', stale: true, stale_s: 900 }), 'no activity for 15 m · Thinking');
  assert.equal(detailLine({ stale: true, stale_s: 900 }), 'no activity for 15 m');
  assert.equal(detailLine({}), '');
  assert.equal(detailLine(null), '');
  assert.equal(detailLine({ detail: 12 }), '12');
});
