// The figures of the office: which Clawds there are, and where each one goes, before any coordinates (placement is office.mjs's).
//
// One figure per session (its lead) and one per subagent. Everything here is a pure function of the `clawd-status sessions`
// list and of a small book the widget keeps between polls (the session letters and the subagent numbers). Plain ECMAScript
// only: this file is imported from QML (Qt 6 V4 engine), so no Node or DOM APIs; the only import is the theme.
//
// The data it reads: each session has `station`, `state`, `activity`, `project`, `account` and `subagents` (a count), and,
// from a script that writes them, `agents`: [{id, type, activity, detail, waiting, since}], in start order, at most 64. Every
// string in it is untrusted text from a hook payload: it is cut to a length here and drawn as plain text everywhere. A
// script that has no `agents` but a `subagents` count above 0 gets that many subagents at the meeting table, tagged a1, a2 ...
import { accents, colors } from './theme.mjs';

export const MAX_AGENTS = 64;
export const MAX_SESSIONS = 40;   // sessions the office considers, the first of the list (it is in order of urgency): the work per poll is bounded
export const MAX_ID = 64;
export const MAX_TYPE = 24;
export const MAX_DETAIL = 80;
export const SHORT_LENGTH = 12;     // a lead's tag shows the project cut to this many characters

// The activity of an agent -> the station it works at. `brief` is a subagent that has started and used no tool yet.
export const ACTIVITY_STATION = { brief: 'meeting', think: 'think', read: 'read', write: 'write', bash: 'bash', web: 'web' };
const ACTIVITIES = ['brief', 'think', 'read', 'write', 'bash', 'web'];

// The pose a lead takes at each station (the others are `working` at a work station).
const LEAD_POSE = {
  think: 'working', read: 'working', write: 'working', bash: 'working', web: 'working',
  meeting: 'briefing', waiting: 'waiting', ready: 'ready', done: 'done', error: 'error', idle: 'sleeping',
};
const LEAD_STATIONS = Object.keys(LEAD_POSE);
// A station name that is missing or unknown sits on the couch, the quietest place.
export const FALLBACK_STATION = 'idle';

const OTHER_COLOR = colors.otherAccount;       // an account that is not in accounts.json
const HEX_COLOR = /^#[0-9a-fA-F]{6}$/;         // the only colour spelling the scarf accepts (accounts.json can hold anything)

function has(o, k) {
  return Object.prototype.hasOwnProperty.call(o, k);
}

function text(v, max) {
  return String(v === undefined || v === null ? '' : v).slice(0, max);
}

function scarfOf(s) {
  return s.account && typeof s.account.color === 'string' && HEX_COLOR.test(s.account.color) ? s.account.color : OTHER_COLOR;
}

// The agents of a session as the office and the list use them: cleaned, capped at MAX_AGENTS, ids made unique. [] when there
// are none. `fallback` is true for the agents made up from a bare `subagents` count.
export function normalizeAgents(s) {
  const out = [];
  if (s && Array.isArray(s.agents)) {
    const seen = {};
    for (let i = 0; i < s.agents.length && out.length < MAX_AGENTS; i++) {
      const a = s.agents[i];
      if (a === null || typeof a !== 'object') continue;
      let id = text(a.id, MAX_ID);
      if (id === '' || seen[id]) id = (id === '' ? '#' : id + '#') + i;     // an empty or repeated id still gets a figure of its own
      seen[id] = true;
      out.push({
        id: id,
        type: text(a.type, MAX_TYPE),
        activity: ACTIVITIES.indexOf(a.activity) >= 0 ? a.activity : 'think',
        detail: text(a.detail, MAX_DETAIL),
        waiting: a.waiting === true,
        since: Number(a.since) || 0,
        fallback: false,
      });
    }
    return out;
  }
  const n = Math.max(0, Math.min(MAX_AGENTS, Math.floor(Number(s ? s.subagents : 0)) || 0));
  for (let i = 0; i < n; i++) {
    out.push({ id: 'fallback-' + (i + 1), type: '', activity: 'brief', detail: '', waiting: false, since: 0, fallback: true });
  }
  return out;
}

// --- the book: session letters and subagent numbers ---
//
// A session gets the lowest free letter when it is first seen, keeps it while it exists and gives it back when it ends. The
// letter counts from 0 (A); `chip()` turns it into the text of the chip and the accent. A session's subagents are numbered in
// the order they are first seen (a1, a2 ...), and keep their number until they end; a number that is free again goes to the next
// subagent that starts (the lowest one), so the numbers of a session never run past the number of its subagents at one time,
// and they start again at a1 when a session has no subagent left.

export function emptyBook() {
  return { letters: {}, numbers: {} };
}

// The key of a session or an agent in the book's maps. It is data from a hook payload, so it is never used as a bare property
// name (`__proto__` would be no property at all).
function key(id) {
  return '$' + id;
}

// A figure's key: the lead of a session, or one of its agents. Both ids are untrusted text, so a `:` (and the `%` that escapes it)
// in them is escaped and two different ids never make one key.
function esc(id) {
  return String(id).replace(/%/g, '%25').replace(/:/g, '%3A');
}

export function leadKey(sid) {
  return 'L:' + esc(sid);
}

export function agentKey(sid, agentId) {
  return 'S:' + esc(sid) + ':' + esc(agentId);
}

// The index of the letter of `sid` in a book, or -1 when the book has not seen it.
export function letterIndex(book, sid) {
  return book && book.letters && has(book.letters, key(sid)) ? book.letters[key(sid)] : -1;
}

const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';

// The chip of a letter index: its text and its accent. Past Z the text is a number (1, 2 ...), so it stays short.
export function chip(index) {
  const i = Math.max(0, Math.floor(Number(index) || 0));
  return { letter: i < LETTERS.length ? LETTERS.charAt(i) : String(i - LETTERS.length + 1), accent: accents[i % accents.length] };
}

// The book after a poll: `prev` is the book before it (not changed), `sessions` the new list.
export function track(prev, sessions) {
  const before = prev && prev.letters ? prev : emptyBook();
  const list = sessions || [];
  const letters = {};
  const used = {};
  for (let i = 0; i < list.length; i++) {
    const k = key(list[i].session_id);
    if (has(before.letters, k) && !used[before.letters[k]]) {
      letters[k] = before.letters[k];
      used[before.letters[k]] = true;
    }
  }
  let free = 0;
  for (let i = 0; i < list.length; i++) {
    const k = key(list[i].session_id);
    if (has(letters, k)) continue;
    while (used[free]) free++;
    letters[k] = free;
    used[free] = true;
  }
  const numbers = {};
  for (let i = 0; i < list.length; i++) {
    const sk = key(list[i].session_id);
    const agents = normalizeAgents(list[i]);
    if (agents.length === 0) continue;                // nothing running: the numbers start again
    const was = has(before.numbers, sk) ? before.numbers[sk] : { ids: {} };
    const ids = {};
    const taken = {};
    for (let k = 0; k < agents.length; k++) {           // an agent that is still there keeps its number
      const ak = key(agents[k].id);
      if (has(was.ids, ak) && !taken[was.ids[ak]]) {
        ids[ak] = was.ids[ak];
        taken[was.ids[ak]] = true;
      }
    }
    let free = 1;
    for (let k = 0; k < agents.length; k++) {           // a new one takes the lowest number that is free, in the order of the list
      const ak = key(agents[k].id);
      if (has(ids, ak)) continue;
      while (taken[free]) free++;
      ids[ak] = free;
      taken[free] = true;
    }
    numbers[sk] = { ids: ids };
  }
  return { letters: letters, numbers: numbers };
}

// The agents of `s` with the tag each one wears (`a1`), for the office's tooltips and the session list.
export function agentsOf(s, book) {
  const agents = normalizeAgents(s);
  const nums = book && book.numbers && has(book.numbers, key(s.session_id)) ? book.numbers[key(s.session_id)].ids : {};
  for (let i = 0; i < agents.length; i++) {
    const ak = key(agents[i].id);
    agents[i].tag = 'a' + (has(nums, ak) ? nums[ak] : i + 1);
  }
  return agents;
}

// The chip of a session: { letter, accent } (A and the first accent for a session the book has not seen).
export function chipOf(s, book) {
  return chip(Math.max(0, letterIndex(book, s.session_id)));
}

// --- figures ---

// Where the lead of `s` stands. A working lead is in the meeting room while any of its subagents is being briefed there;
// otherwise it is at the station its own state or activity says. A lead whose script says `meeting` while no agent is
// briefing (a script that writes `agents` says `meeting` only for a briefing) stands where its own activity puts it.
export function leadStation(s, agents) {
  const list = agents || normalizeAgents(s);
  const own = LEAD_STATIONS.indexOf(s.station) >= 0 ? s.station : FALLBACK_STATION;      // indexOf: a station name is data
  if (Array.isArray(s.agents)) {
    const briefing = list.some((a) => a.activity === 'brief');
    if (own === 'meeting' && !briefing) return has(ACTIVITY_STATION, s.activity) ? ACTIVITY_STATION[s.activity] : 'think';
    if (own !== 'meeting' && briefing && s.state === 'working') return 'meeting';
  }
  return own;
}

// Where a subagent stands: the door when it asks for a permission, the station of its activity otherwise.
export function agentStation(a) {
  return a.waiting ? 'waiting' : ACTIVITY_STATION[a.activity];
}

// The pose of a subagent at a station: briefed ones are `ready`, one that asks is `waiting`, the rest work.
export function agentPose(station) {
  return station === 'waiting' ? 'waiting' : station === 'meeting' ? 'ready' : 'working';
}

// The sessions the office draws from: the first MAX_SESSIONS of the list, whatever its length (each has at most MAX_AGENTS agents
// through normalizeAgents), so the cost of a poll does not grow with the input. [] for anything that is not a list.
export function capSessions(list) {
  if (!Array.isArray(list)) return [];
  return list.length > MAX_SESSIONS ? list.slice(0, MAX_SESSIONS) : list;
}

// The figures of a poll, leads first (in the list's order, most urgent first) then the subagents of each session in turn.
// A figure: { key, kind: 'lead' | 'sub', sid, agentId, station, pose, scarf, label, project, letter, accent }; a subagent that asks
// (station 'waiting') also has `workAt`, the station of its own activity (where office.mjs puts it when the door has no room).
// `label` is what the tag says: a lead's project cut to SHORT_LENGTH characters, a subagent's `a1`.
export function figuresOf(sessions, book) {
  const list = sessions || [];
  const leads = [];
  const subs = [];
  for (let i = 0; i < list.length; i++) {
    const s = list[i];
    const agents = agentsOf(s, book);
    const c = chipOf(s, book);
    const scarf = scarfOf(s);
    const project = text(s.project, 200);
    const station = leadStation(s, agents);
    leads.push({
      key: leadKey(s.session_id), kind: 'lead', sid: s.session_id, agentId: '', station: station, pose: LEAD_POSE[station], scarf: scarf,
      label: project.slice(0, SHORT_LENGTH), project: project, letter: c.letter, accent: c.accent,
    });
    for (let k = 0; k < agents.length; k++) {
      const a = agents[k];
      const at = agentStation(a);
      const fig = {
        key: agentKey(s.session_id, a.id), kind: 'sub', sid: s.session_id, agentId: a.id, station: at, pose: agentPose(at),
        scarf: scarf, label: a.tag, project: project, letter: c.letter, accent: c.accent,
      };
      if (at === 'waiting') fig.workAt = ACTIVITY_STATION[a.activity];
      subs.push(fig);
    }
  }
  return leads.concat(subs);
}
