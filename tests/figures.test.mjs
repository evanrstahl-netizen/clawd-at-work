// Tests for package/contents/code/figures.mjs: which Clawds there are (a lead per session, a subagent per agent), the session
// letters and subagent numbers the widget keeps, the briefing rule, and what is done with the untrusted text of an agent.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  normalizeAgents, track, emptyBook, chip, chipOf, agentsOf, leadStation, figuresOf, letterIndex, leadKey, agentKey, MAX_AGENTS, MAX_ID, MAX_TYPE, MAX_DETAIL,
} from '../package/contents/code/figures.mjs';
import { accents, colors } from '../package/contents/code/theme.mjs';
import { GOLD, BLUE, sess } from './helpers/office_scenes.mjs';

const GOLD_ACCOUNT = { label: 'Personal', color: GOLD };

// [session id, letter index] of every session of the book, for the ids given
function ids(book, sids) {
  return sids.filter((sid) => letterIndex(book, sid) >= 0).map((sid) => [sid, letterIndex(book, sid)]);
}

// ---- agents ----

test('agents are cleaned: strings are cut, an unknown activity is thinking, waiting is true only for true', () => {
  const long = 'x'.repeat(500);
  const out = normalizeAgents({ agents: [
    { id: long, type: long, activity: 'read', detail: long, waiting: true, since: 12 },
    { id: 'b', type: 7, activity: 'fly', detail: null, waiting: 'yes', since: 'soon' },
    { id: 'c', activity: '__proto__' },
  ] });
  assert.equal(out.length, 3);
  assert.equal(out[0].id.length, MAX_ID);
  assert.equal(out[0].type.length, MAX_TYPE);
  assert.equal(out[0].detail.length, MAX_DETAIL);
  assert.deepEqual([out[0].activity, out[0].waiting, out[0].since], ['read', true, 12]);
  assert.deepEqual([out[1].type, out[1].activity, out[1].detail, out[1].waiting, out[1].since], ['7', 'think', '', false, 0]);
  assert.equal(out[2].activity, 'think');
});

test('at most 64 agents, entries that are not objects are skipped, and every id is unique', () => {
  const many = Array.from({ length: 100 }, (_, i) => ({ id: 'a' + i, activity: 'read' }));
  assert.equal(normalizeAgents({ agents: many }).length, MAX_AGENTS);
  assert.equal(normalizeAgents({ agents: [null, 'x', 4, [], { id: 'a' }] }).length, 2);   // an array is an object: it gets an id of its own
  const dup = normalizeAgents({ agents: [{ id: 'a' }, { id: 'a' }, { id: '' }, {}, { id: 'a#1' }] });
  assert.equal(new Set(dup.map((a) => a.id)).size, 5);
});

test('without `agents` a count of subagents gives that many subagents being briefed (the older script), at most 64', () => {
  const out = normalizeAgents({ subagents: 3 });
  assert.deepEqual(out.map((a) => [a.id, a.activity, a.fallback]), [['fallback-1', 'brief', true], ['fallback-2', 'brief', true], ['fallback-3', 'brief', true]]);
  assert.equal(normalizeAgents({ subagents: 500 }).length, MAX_AGENTS);
  for (const bad of [undefined, null, -2, 'x', NaN, 0, {}]) assert.deepEqual(normalizeAgents({ subagents: bad }), [], String(bad));
  // an `agents` list wins over the count, even an empty one
  assert.deepEqual(normalizeAgents({ subagents: 3, agents: [] }), []);
  assert.deepEqual(normalizeAgents(null), []);
});

// ---- letters ----

test('letters: the lowest free one when a session is first seen, kept for its life, given back when it ends', () => {
  const all = ['a', 'b', 'c', 'd', 'e', 'f'];
  let book = track(undefined, [{ session_id: 'a' }, { session_id: 'b' }, { session_id: 'c' }]);
  assert.deepEqual(ids(book, all), [['a', 0], ['b', 1], ['c', 2]]);
  // b ends: a and c keep theirs, and the next new session takes B
  book = track(book, [{ session_id: 'a' }, { session_id: 'c' }]);
  assert.deepEqual(ids(book, all), [['a', 0], ['c', 2]]);
  book = track(book, [{ session_id: 'd' }, { session_id: 'a' }, { session_id: 'c' }]);
  assert.deepEqual(ids(book, all), [['a', 0], ['c', 2], ['d', 1]]);
  // the order of the list does not move a letter
  book = track(book, [{ session_id: 'c' }, { session_id: 'd' }, { session_id: 'a' }]);
  assert.deepEqual(ids(book, all), [['a', 0], ['c', 2], ['d', 1]]);
  // two new sessions in one poll: in the order of the list
  book = track(book, [{ session_id: 'e' }, { session_id: 'f' }, { session_id: 'a' }]);
  assert.deepEqual(ids(book, all), [['a', 0], ['e', 1], ['f', 2]]);
  // an empty list frees everything
  assert.deepEqual(track(book, []).letters, {});
});

test('letters: the chip is the letter and an accent; six accents, then the letters go on and the accents cycle', () => {
  assert.equal(accents.length, 6);
  for (let i = 0; i < 6; i++) assert.deepEqual(chip(i), { letter: 'ABCDEF'[i], accent: accents[i] });
  assert.deepEqual(chip(6), { letter: 'G', accent: accents[0] });
  assert.deepEqual(chip(7), { letter: 'H', accent: accents[1] });
  assert.equal(chip(25).letter, 'Z');
  assert.deepEqual(chip(26), { letter: '1', accent: accents[26 % 6] });      // past Z the chip is a number
  assert.deepEqual(chip(-3), chip(0));
  assert.deepEqual(chip('x'), chip(0));
  const sessions = Array.from({ length: 8 }, (_, i) => ({ session_id: 's' + i }));
  const book = track(undefined, sessions);
  assert.deepEqual(sessions.map((s) => chipOf(s, book).letter), ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']);
  assert.equal(chipOf({ session_id: 'unknown' }, book).letter, 'A');
  assert.equal(chipOf({ session_id: 'x' }, undefined).letter, 'A');
});

test('letters: a session id that is also an Object.prototype name is an ordinary id', () => {
  const book = track(undefined, [{ session_id: '__proto__' }, { session_id: 'constructor' }, { session_id: 'toString' }]);
  const names = ['__proto__', 'constructor', 'toString'];
  assert.deepEqual(ids(book, names), [['__proto__', 0], ['constructor', 1], ['toString', 2]]);
  assert.equal(letterIndex(book, 'hasOwnProperty'), -1);
  assert.equal(chipOf({ session_id: 'hasOwnProperty' }, book).letter, 'A');
  // and an agent whose id is one of them keeps its number
  const s = { session_id: 'a', agents: [{ id: '__proto__', activity: 'read' }, { id: 'toString', activity: 'read' }] };
  assert.deepEqual(agentsOf(s, track(track(undefined, [s]), [s])).map((a) => a.tag), ['a1', 'a2']);
});

test('track does not change the book it is given', () => {
  const first = track(undefined, [{ session_id: 'a', subagents: 2 }]);
  const copy = JSON.parse(JSON.stringify(first));
  track(first, [{ session_id: 'b', subagents: 5 }]);
  assert.deepEqual(first, copy);
});

// ---- subagent numbers ----

test('numbers: a1, a2 ... in the order the agents are first seen; a number stays with its agent; a free one is reused', () => {
  const s = (agents) => ({ session_id: 'a', agents: agents.map((id) => ({ id, activity: 'read' })) });
  const tags = (agents, book) => agentsOf(s(agents), book).map((a) => a.tag);
  let book = track(undefined, [s(['x', 'y', 'z'])]);
  assert.deepEqual(tags(['x', 'y', 'z'], book), ['a1', 'a2', 'a3']);
  // x ends: y and z keep their numbers
  book = track(book, [s(['y', 'z'])]);
  assert.deepEqual(tags(['y', 'z'], book), ['a2', 'a3']);
  // a new one takes the lowest number that is free (a1), not the next one up
  book = track(book, [s(['y', 'z', 'w'])]);
  assert.deepEqual(tags(['y', 'z', 'w'], book), ['a2', 'a3', 'a1']);
  // two new ones in one poll are numbered in the list's order: the next free numbers
  book = track(book, [s(['y', 'z', 'w', 'p', 'q'])]);
  assert.deepEqual(tags(['y', 'z', 'w', 'p', 'q'], book), ['a2', 'a3', 'a1', 'a4', 'a5']);
  // none left: the numbers start again
  book = track(book, [s([])]);
  assert.deepEqual(book.numbers, {});
  book = track(book, [s(['m', 'n'])]);
  assert.deepEqual(tags(['m', 'n'], book), ['a1', 'a2']);
});

test('numbers never run past the number of subagents a session has at one time, however many come and go', () => {
  const s = (ids) => ({ session_id: 'a', agents: ids.map((id) => ({ id, activity: 'read' })) });
  let book;
  let live = [];
  let top = 0;
  for (let i = 0; i < 400; i++) {
    live = live.concat(['n' + i]);
    if (live.length > 3) live = live.slice(1);        // always at most three running: a new one starts as the oldest ends
    book = track(book, [s(live)]);
    const nums = agentsOf(s(live), book).map((a) => Number(a.tag.slice(1)));
    top = Math.max(top, ...nums);
    assert.equal(new Set(nums).size, nums.length, `step ${i}: two agents share a number`);
  }
  assert.ok(top <= 4, `the highest number was a${top}`);
});

test('numbers count per session', () => {
  const sessions = [
    { session_id: 'a', agents: [{ id: '1', activity: 'read' }, { id: '2', activity: 'read' }] },
    { session_id: 'b', agents: [{ id: '1', activity: 'read' }] },
  ];
  const book = track(undefined, sessions);
  assert.deepEqual(agentsOf(sessions[0], book).map((a) => a.tag), ['a1', 'a2']);
  assert.deepEqual(agentsOf(sessions[1], book).map((a) => a.tag), ['a1']);
});

test('numbers also work for the fallback agents of an older script', () => {
  let book = track(undefined, [{ session_id: 'a', subagents: 3 }]);
  assert.deepEqual(agentsOf({ session_id: 'a', subagents: 3 }, book).map((a) => a.tag), ['a1', 'a2', 'a3']);
  book = track(book, [{ session_id: 'a', subagents: 2 }]);
  assert.deepEqual(agentsOf({ session_id: 'a', subagents: 2 }, book).map((a) => a.tag), ['a1', 'a2']);
  // an agent the book has not seen is still tagged, by its place in the list
  assert.deepEqual(agentsOf({ session_id: 'z', agents: [{ id: 'q' }, { id: 'r' }] }, emptyBook()).map((a) => a.tag), ['a1', 'a2']);
});

// ---- where the lead stands: the briefing rule ----

test('a lead stands in the meeting room while any of its subagents is being briefed, and at its own station otherwise', () => {
  const lead = (extra) => figuresOf([sess('a', 'p', extra.station || 'read', extra)], undefined)[0];
  // the script says `meeting` while an agent briefs
  assert.equal(lead({ station: 'meeting', activity: 'think', agents: [['brief'], ['read']] }).station, 'meeting');
  // the briefing is over: the script says what the lead does, and the lead is there
  assert.equal(lead({ station: 'think', activity: 'think', agents: [['read'], ['read']] }).station, 'think');
  assert.equal(lead({ station: 'bash', activity: 'bash', agents: [['read']] }).station, 'bash');
  // a script that still says `meeting` with nobody briefing (a count only, or a lag): the lead's own activity
  assert.equal(lead({ station: 'meeting', activity: 'write', agents: [['read']] }).station, 'write');
  assert.equal(lead({ station: 'meeting', activity: 'none', agents: [['read']] }).station, 'think');
  // a working lead goes to the meeting room when an agent is briefed, even if the script has not said so yet
  assert.equal(lead({ station: 'read', activity: 'read', agents: [['brief']] }).station, 'meeting');
  // a lead that waits for you, or has finished, stays where it is: only a working lead briefs
  assert.equal(lead({ station: 'waiting', agents: [['brief']] }).station, 'waiting');
  assert.equal(lead({ station: 'done', agents: [['brief']] }).station, 'done');
  assert.equal(lead({ station: 'error', agents: [['brief']] }).station, 'error');
  // one briefed subagent among many keeps the lead there; when it leaves for its station the lead goes back
  assert.equal(lead({ station: 'meeting', activity: 'think', agents: [['read'], ['brief'], ['bash']] }).station, 'meeting');
  assert.equal(lead({ station: 'think', activity: 'think', agents: [['read'], ['read'], ['bash']] }).station, 'think');
});

test('a script without `agents`: the lead is where the script puts it, and the subagents are at the meeting table', () => {
  const s = { session_id: 'a', project: 'p', station: 'meeting', state: 'working', activity: 'think', subagents: 2, account: GOLD_ACCOUNT };
  const out = figuresOf([s], undefined);
  assert.deepEqual(out.map((f) => [f.kind, f.station, f.pose, f.label]), [['lead', 'meeting', 'briefing', 'p'], ['sub', 'meeting', 'ready', 'a1'], ['sub', 'meeting', 'ready', 'a2']]);
  // no subagents: no figure but the lead
  assert.equal(figuresOf([{ ...s, subagents: 0, station: 'think' }], undefined).length, 1);
});

test('an unknown or missing lead station is the couch', () => {
  for (const station of ['sideways', undefined, null, 'constructor', '__proto__', 7]) {
    const out = figuresOf([{ session_id: 'a', project: 'p', station }], undefined);
    assert.deepEqual([out[0].station, out[0].pose], ['idle', 'sleeping'], String(station));
  }
});

// ---- figures ----

test('a subagent goes to the station of its activity, to the door when it waits, and is briefed at the meeting table', () => {
  const out = figuresOf([sess('a', 'p', 'think', { agents: [['brief'], ['think'], ['read'], ['write'], ['bash'], ['web'], ['read', { waiting: true }]] })], undefined);
  assert.deepEqual(out.slice(1).map((f) => [f.station, f.pose]), [
    ['meeting', 'ready'], ['think', 'working'], ['read', 'working'], ['write', 'working'], ['bash', 'working'], ['web', 'working'], ['waiting', 'waiting'],
  ]);
});

test('a subagent wears its lead\'s scarf and chip; its label is its number; a lead\'s label is its project cut to 12 characters', () => {
  const sessions = [
    sess('a', 'a-very-long-project-name', 'read', { agents: [['read']], account: { label: 'Work', color: BLUE } }),
    sess('b', 'sandbox', 'read', { agents: [['bash'], ['bash']] }),
  ];
  const out = figuresOf(sessions, track(undefined, sessions));
  const by = Object.fromEntries(out.map((f) => [f.key, f]));
  assert.equal(by['L:a'].label, 'a-very-long-');
  assert.equal(by['L:a'].project, 'a-very-long-project-name');
  assert.equal(by['L:b'].label, 'sandbox');
  assert.deepEqual([by['S:a:a-1'].scarf, by['S:a:a-1'].letter, by['S:a:a-1'].accent, by['S:a:a-1'].label], [BLUE, 'A', accents[0], 'a1']);
  assert.deepEqual([by['S:b:b-2'].scarf, by['S:b:b-2'].letter, by['S:b:b-2'].accent, by['S:b:b-2'].label], [GOLD, 'B', accents[1], 'a2']);
  assert.deepEqual([by['L:b'].letter, by['L:b'].accent], ['B', accents[1]]);
});

test('the leads come first, in the list order, then the subagents of each session in turn', () => {
  const sessions = [sess('a', 'p', 'read', { agents: [['bash'], ['web']] }), sess('b', 'p', 'read', { agents: [['bash']] })];
  assert.deepEqual(figuresOf(sessions, undefined).map((f) => f.key), ['L:a', 'L:b', 'S:a:a-1', 'S:a:a-2', 'S:b:b-1']);
});

test('the scarf is the account colour; one that is not #rrggbb, or no account, is the colour of an account that is not known', () => {
  const scarf = (account) => figuresOf([sess('a', 'p', 'think', { account })], undefined)[0].scarf;
  assert.equal(scarf({ label: 'Personal', color: GOLD }), GOLD);
  assert.equal(scarf({ label: 'X', color: '#AbCdEf' }), '#AbCdEf');
  for (const bad of ['gold', '#fff', '#12345', '#1234567', '#ggggggg', '', null, 7, {}, ['#ffe08a']]) {
    assert.equal(scarf({ label: 'X', color: bad }), colors.otherAccount, String(bad));
  }
  const s = sess('a', 'p', 'think');
  delete s.account;
  assert.equal(figuresOf([s], undefined)[0].scarf, colors.otherAccount);
});

test('a project name is cut to 12 characters without an ellipsis, and a missing one is empty', () => {
  const label = (project) => figuresOf([sess('a', project, 'think')], undefined)[0].label;
  assert.equal(label('my-project'), 'my-project');
  assert.equal(label('123456789012'), '123456789012');
  assert.equal(label('1234567890123'), '123456789012');
  assert.equal(label('demos playground'), 'demos playgr');
  assert.equal(label(''), '');
  const s = sess('a', 'p', 'think');
  for (const project of [undefined, null]) assert.equal(figuresOf([{ ...s, project }], undefined)[0].label, '');
});

test('leadStation does not change what it is given', () => {
  const s = sess('a', 'p', 'meeting', { agents: [['brief']] });
  const copy = JSON.parse(JSON.stringify(s));
  leadStation(s, normalizeAgents(s));
  figuresOf([s], track(undefined, [s]));
  assert.deepEqual(s, copy);
});

test('figure keys: an id with a colon or a percent sign never makes the key of another figure', () => {
  assert.equal(leadKey('a'), 'L:a');
  assert.equal(agentKey('a', 'x'), 'S:a:x');
  // ('a:b', 'c') and ('a', 'b:c') are different figures
  assert.notEqual(agentKey('a:b', 'c'), agentKey('a', 'b:c'));
  assert.notEqual(agentKey('a%3Ab', 'c'), agentKey('a:b', 'c'));
  assert.notEqual(leadKey('a:b'), leadKey('a%3Ab'));
  const sessions = [
    { session_id: 'a:b', project: 'p', station: 'think', agents: [{ id: 'c', activity: 'read' }] },
    { session_id: 'a', project: 'p', station: 'think', agents: [{ id: 'b:c', activity: 'read' }] },
    { session_id: 'a%3Ab', project: 'p', station: 'think', agents: [{ id: 'c', activity: 'read' }] },
  ];
  const keys = figuresOf(sessions, track(undefined, sessions)).map((f) => f.key);
  assert.equal(new Set(keys).size, keys.length, keys.join(' | '));
  assert.equal(keys.length, 6);
});
