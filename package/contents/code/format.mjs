// Small pure helpers for the widget's QML: state names, colours, the header summary, ages and
// shell quoting. Plain ECMAScript only (imported from QML's V4 engine; named exports).
import { colors } from './theme.mjs';

// state -> [label, colour, pose]. The labels and colours are the META table of the design reference
// (docs/reference/Office.dc.html); `idle` is drawn as the sleeping pose.
const META = {
  waiting: ['Needs you', colors.waiting, 'waiting'],
  error: ['Error', colors.error, 'error'],
  working: ['Working', colors.working, 'working'],
  done: ['Finished', colors.done, 'done'],
  ready: ['Ready', colors.ready, 'ready'],
  idle: ['Idle', colors.idle, 'sleeping'],
};
const ORDER = ['waiting', 'error', 'working', 'done', 'ready', 'idle'];
const FALLBACK_COLOR = colors.idle;
const OTHER_COLOR = colors.otherAccount; // an account that is not in accounts.json

function known(state) {
  return Object.prototype.hasOwnProperty.call(META, state);
}

// An unknown state shows as its own text, no state at all as nothing.
export function stateLabel(state) {
  if (known(state)) return META[state][0];
  return state === undefined || state === null ? '' : String(state);
}

export function stateColor(state) {
  return known(state) ? META[state][1] : FALLBACK_COLOR;
}

// The pose of the panel's Clawd for the most urgent state; no sessions (or a state this
// widget does not know) is the sleeping pose.
export function poseOfState(state) {
  return known(state) ? META[state][2] : 'sleeping';
}

// "1 needs you · 2 working": counts by state in urgency order, labels in lower case ("2 need you": the verb agrees).
export function summary(sessions) {
  const counts = Object.create(null); // no inherited keys: a state called "constructor" is just unknown
  const list = sessions || [];
  for (let i = 0; i < list.length; i++) {
    if (list[i] === undefined || list[i] === null) continue;
    const s = list[i].state;
    counts[s] = (counts[s] || 0) + 1;
  }
  const parts = [];
  for (let i = 0; i < ORDER.length; i++) {
    const n = counts[ORDER[i]];
    if (!n) continue;
    parts.push(n + ' ' + (ORDER[i] === 'waiting' && n > 1 ? 'need you' : META[ORDER[i]][0].toLowerCase()));
  }
  return parts.join(' · ');
}

// Time in the current state, as the row shows it: "just now", "42 s", "5 m", "2 h 5 m", "3 d".
export function formatAge(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  if (s < 10) return 'just now';
  if (s < 60) return s + ' s';
  if (s < 3600) return Math.floor(s / 60) + ' m';
  if (s < 86400) {
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    return m ? h + ' h ' + m + ' m' : h + ' h';
  }
  return Math.floor(s / 86400) + ' d';
}

// What `clawd-status sessions` adds when it corrects or marks the hook's picture of a session (see docs/INTERNALS.md):
// `state_source: "inferred"` (with `inferred`: approved or interrupted) when the state shown is not the hook's, and
// `stale: true` with `stale_s` when the hook has said nothing for a long time. The note is the short plain text the row and
// the Clawd's tooltip put in front of the detail; '' when the state is the hook's own and current.
export function stateNote(session) {
  if (!session || typeof session !== 'object') return '';
  if (session.state_source === 'inferred') {
    if (session.inferred === 'approved') return 'inferred: approved';
    if (session.inferred === 'interrupted') return 'inferred: interrupted';
    return 'inferred';
  }
  if (session.stale === true) {
    const s = Number(session.stale_s);
    return s > 0 ? 'no activity for ' + formatAge(s) : 'no activity for a while';
  }
  return '';
}

// The detail line of a session as the row and the tooltip show it: the note, then the hook's detail.
export function detailLine(session) {
  const detail = session && session.detail !== undefined && session.detail !== null ? String(session.detail) : '';
  const note = stateNote(session);
  if (!note) return detail;
  return detail ? note + ' · ' + detail : note;
}

// An account's colour as the rows draw it: `#rrggbb` as it is (it comes from accounts.json by way of the hook, so it can be
// anything), else the grey of an account that is not configured.
export function accountColor(value) {
  return typeof value === 'string' && /^#[0-9a-fA-F]{6}$/.test(value) ? value : OTHER_COLOR;
}

// A word for /bin/sh: always single-quoted, so spaces, $ and quotes in a folder name stay text.
export function shellQuote(text) {
  return "'" + String(text).replace(/'/g, "'\\''") + "'";
}

// The first non-empty line of a command's output ('' when there is none).
export function firstLine(text) {
  const lines = String(text === undefined || text === null ? '' : text).split('\n');
  for (let i = 0; i < lines.length; i++) {
    const t = lines[i].trim();
    if (t) return t;
  }
  return '';
}
