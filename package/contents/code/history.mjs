// The pure logic of the popup's history: the timeline strip of an opened session row, the "Recently finished" list, and the
// note "while you were away". Plain ECMAScript (imported from QML's V4 engine and from `node --test`); no QML in here.
//
// The data is `bin/clawd-status history` (see docs/INTERNALS.md):
//   {enabled, now, since, live: [{session_id, project, account, started_at, clipped, segments, totals}],
//    ended: [{session_id, project, account, final_state, detail, ended_at, started_at, duration_s, working_s, waiting_s, lost}],
//    ended_count}
// A segment is {state, from, to, detail}: `to` is null for the one that goes on, and a `mixed` segment ({n} earlier changes) is
// what the script made of the oldest ones when there were too many. Everything here treats the document as untrusted: a segment
// or an entry that is not what the script writes is left out, and every text that comes from it is returned as text, never as
// markup (the QML shows it with textFormat PlainText).
import { formatAge, accountColor, stateColor } from './format.mjs';
import { colors } from './theme.mjs';

// how long the popup must have been closed before it notes what changed meanwhile (seconds)
export const AWAY_AFTER_S = 600;
// what the history covers, as the script's default window says it
export const WINDOW_LABEL = 'last 24 h';

const STATES = ['ready', 'working', 'waiting', 'done', 'error'];
const WORDS = { ready: 'Ready', working: 'Working', waiting: 'Waiting', done: 'Finished', error: 'Error', mixed: 'Earlier' };

function isTime(x) {
  return typeof x === 'number' && Number.isFinite(x) && x >= 0;
}

function text(value, max) {
  if (typeof value !== 'string') return '';
  const t = value.replace(/[\u0000-\u001f\u007f\u2028\u2029]+/g, ' ').trim();
  return t.length > max ? t.slice(0, max - 1) + '…' : t;
}

function seconds(x) {
  return isTime(x) ? Math.floor(x) : 0;
}

// "40 s", "12 m", "2 h 5 m", "1 d 3 h": a length of time as the strip's line and the list say it. Minutes are whole (a total
// of 100 s is "1 m"); under a minute it is seconds.
export function formatDuration(value) {
  const s = seconds(value);
  if (s < 60) return s + ' s';
  if (s < 3600) return Math.floor(s / 60) + ' m';
  if (s < 86400) {
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    return m ? h + ' h ' + m + ' m' : h + ' h';
  }
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  return h ? d + ' d ' + h + ' h' : d + ' d';
}

// "just now", "4 m ago", "2 h 5 m ago": how long ago, for a time that is over
export function agoText(value) {
  const s = seconds(value);
  return s < 10 ? 'just now' : formatAge(s) + ' ago';
}

// "14:02" for an epoch (seconds), in the local time of the machine, or with an explicit offset from UTC in minutes (east
// positive): the tests use that, the QML does not.
export function clockText(epoch, offsetMinutes) {
  if (!isTime(epoch)) return '';
  const ms = Math.floor(epoch) * 1000;
  let h;
  let m;
  if (typeof offsetMinutes === 'number') {
    const d = new Date(ms + offsetMinutes * 60000);
    h = d.getUTCHours();
    m = d.getUTCMinutes();
  } else {
    const d = new Date(ms);
    h = d.getHours();
    m = d.getMinutes();
  }
  return (h < 10 ? '0' : '') + h + ':' + (m < 10 ? '0' : '') + m;
}

// The segments of one timeline as this widget can draw them, oldest first, in whole seconds: {state, from, to, open, detail,
// n}. What is not a segment is dropped (an unknown state, a time that is not a time, a `to` before the `from`: that one is
// cut to zero length); `to` null becomes `now` and `open` true; a segment that starts before the one before it ended starts
// where that one ended; neighbours of one state are joined (the script does that too; a document from anywhere else may not).
export function cleanSegments(raw, now) {
  const end = isTime(now) ? Math.floor(now) : 0;
  const list = Array.isArray(raw) ? raw : [];
  const out = [];
  for (let i = 0; i < list.length; i++) {
    const s = list[i];
    if (!s || typeof s !== 'object') continue;
    if (s.state !== 'mixed' && STATES.indexOf(s.state) < 0) continue;
    if (!isTime(s.from) || !(s.to === null || isTime(s.to))) continue;
    let from = Math.floor(s.from);
    const open = s.to === null;
    let to = open ? Math.max(end, from) : Math.floor(s.to);
    if (out.length > 0 && from < out[out.length - 1].to) from = out[out.length - 1].to;
    if (to < from) to = from;
    const seg = { state: s.state, from, to, open, detail: text(s.detail, 80), n: s.state === 'mixed' && isTime(s.n) ? Math.floor(s.n) : 0 };
    const last = out[out.length - 1];
    if (last && last.state === seg.state && seg.state !== 'mixed') {
      last.to = seg.to;
      last.open = seg.open;
      if (seg.state === 'working' || last.detail === '') last.detail = seg.detail;
    } else {
      out.push(seg);
    }
  }
  return out;
}

// The strip: the segments laid out over `width` whole pixels, from the start of the first to the end of the last, each as wide
// as its share of the time, but never narrower than `minWidth` pixels, so a wait of three seconds in an hour is still there.
// What the narrow ones take extra comes off the widest ones, a pixel at a time. The widths add up to `width` exactly (no gap,
// no overlap), and every x and width is an integer. {index, x, w, state, from, to, open, detail, n} per segment.
export function layoutStrip(segments, width, minWidth) {
  const segs = segments || [];
  const total = Math.max(0, Math.floor(Number(width) || 0));
  const n = segs.length;
  if (n === 0 || total === 0) return [];
  const floor = Math.min(Math.max(0, Math.floor(Number(minWidth) || 0)), Math.floor(total / n));
  const length = segs.map((s) => Math.max(0, s.to - s.from));
  const sum = length.reduce((a, b) => a + b, 0);
  // no time at all (every segment is empty): the same share each
  const share = length.map((l) => (sum > 0 ? l / sum : 1 / n) * total);
  const w = share.map((r) => Math.max(floor, Math.floor(r)));
  let used = w.reduce((a, b) => a + b, 0);
  // too few pixels left over by the rounding: one more to the ones that lost the most to it (never to a clamped one first)
  if (used < total) {
    const order = share.map((r, i) => i).sort((a, b) => (share[b] - w[b]) - (share[a] - w[a]) || a - b);
    for (let k = 0; used < total; k++) {
      w[order[k % n]] += 1;
      used += 1;
    }
  }
  // too many, because the narrow ones were widened: one pixel at a time off the widest
  while (used > total) {
    let widest = -1;
    for (let i = 0; i < n; i++) {
      if (w[i] > floor && (widest < 0 || w[i] > w[widest])) widest = i;
    }
    if (widest < 0) break;
    w[widest] -= 1;
    used -= 1;
  }
  const out = [];
  let x = 0;
  for (let i = 0; i < n; i++) {
    out.push({ index: i, x, w: w[i], state: segs[i].state, from: segs[i].from, to: segs[i].to, open: segs[i].open, detail: segs[i].detail, n: segs[i].n });
    x += w[i];
  }
  return out;
}

// The segment of a laid-out strip that covers pixel x, or null
export function segmentAt(strip, x) {
  const list = strip || [];
  for (let i = 0; i < list.length; i++) {
    if (x >= list[i].x && x < list[i].x + list[i].w) return list[i];
  }
  return null;
}

// The colour a segment is drawn in: its state's colour, and a muted one for the oldest ones that were folded into one
export function segmentColor(state) {
  return state === 'mixed' ? colors.cardBorder : stateColor(state);
}

// The tooltip of a segment: "Working 14:02–14:14 · Edit · index.md". The one that goes on ends in "now"; one shorter than a
// minute says its seconds (its two clock times would be the same); the oldest, folded ones say how many changes they hold.
export function segmentTip(seg, offsetMinutes) {
  if (!seg || typeof seg !== 'object') return '';
  const span = clockText(seg.from, offsetMinutes) + '–' + (seg.open ? 'now' : clockText(seg.to, offsetMinutes));
  if (seg.state === 'mixed') return (seg.n > 0 ? seg.n + ' earlier changes ' : 'Earlier ') + span;
  const word = WORDS[seg.state] || text(seg.state, 20);
  const length = seg.to - seg.from;
  let out = word + ' ' + span;
  if (length < 60) out += ' (' + formatDuration(length) + ')';
  if (seg.detail) out += ' · ' + seg.detail;
  return out;
}

function capital(s) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

// The line under the strip: "Working 12 m · waiting 1 m · finished 4 m ago". The totals are the script's (counted before the
// oldest segments were folded); `finished … ago` is there while the session is done, `ready …` for a session that has done
// nothing yet. With nothing to say it says so.
export function timelineText(entry, now) {
  if (!entry || typeof entry !== 'object') return '';
  const totals = entry.totals && typeof entry.totals === 'object' ? entry.totals : {};
  const parts = [];
  for (const key of ['working', 'waiting', 'error']) {
    if (seconds(totals[key]) >= 1) parts.push(key + ' ' + formatDuration(totals[key]));
  }
  const segs = cleanSegments(entry.segments, now);
  const last = segs[segs.length - 1];
  if (last && last.open) {
    if (last.state === 'done') parts.push('finished ' + agoText(last.to - last.from));
    else if (last.state === 'ready' && parts.length === 0) parts.push('ready ' + formatDuration(last.to - last.from));
  }
  return parts.length ? capital(parts.join(' · ')) : 'No activity recorded yet';
}

// What the strip covers, when it is not the whole life of the session: "last 24 h" (the script cut the timeline there)
export function windowLabel(entry) {
  return entry && entry.clipped === true ? WINDOW_LABEL : '';
}

// The entry of a history document for one session: the document's own, or null
export function liveEntry(doc, sid) {
  const list = doc && typeof doc === 'object' && Array.isArray(doc.live) ? doc.live : [];
  for (let i = 0; i < list.length; i++) {
    if (list[i] && typeof list[i] === 'object' && list[i].session_id === sid) return list[i];
  }
  return null;
}

// Whether the document says the history is on (a missing or damaged document says nothing: the popup then shows no history)
export function enabled(doc) {
  return !!doc && typeof doc === 'object' && doc.enabled === true;
}

// ---- Recently finished ----

// "3 sessions ended in the last 24 h"
export function recentSummary(count) {
  const n = Math.max(0, Math.floor(Number(count) || 0));
  if (n === 0) return 'No sessions ended in the ' + WINDOW_LABEL;
  return n + (n === 1 ? ' session' : ' sessions') + ' ended in the ' + WINDOW_LABEL;
}

// "ended just now", "ended 2 h 5 m ago"
export function endedText(age) {
  const a = agoText(age);
  return a === 'just now' ? 'ended just now' : 'ended ' + a;
}

// the final state of an ended session as the list says it: the ones that finished or failed say so, the others were closed
// in the middle of something
export function finalStateText(state) {
  switch (state) {
    case 'done': return 'Finished';
    case 'error': return 'Error';
    case 'working': return 'Closed while working';
    case 'waiting': return 'Closed while waiting for you';
    default: return 'Closed';
  }
}

export function finalStateColor(state) {
  return state === 'done' || state === 'error' ? stateColor(state) : stateColor('idle');
}

// The rows of the Recently finished list, newest first: {key, project, acctLabel, acctColor, stateText, stateColor, endedText,
// totalText, tip}. An entry that is not what the script writes is left out.
export function endedRows(doc, now) {
  const list = doc && typeof doc === 'object' && Array.isArray(doc.ended) ? doc.ended : [];
  const at = isTime(now) ? Math.floor(now) : 0;
  const rows = [];
  const seen = {};
  for (let i = 0; i < list.length; i++) {
    const e = list[i];
    if (!e || typeof e !== 'object' || typeof e.session_id !== 'string' || seen[e.session_id]) continue;
    if (!isTime(e.ended_at) || !isTime(e.duration_s)) continue;
    seen[e.session_id] = true;
    const account = e.account && typeof e.account === 'object' ? e.account : {};
    const project = text(e.project, 120) || 'Claude Code';
    const state = typeof e.final_state === 'string' ? e.final_state : '';
    const tip = [
      project + ' · ' + finalStateText(state) + (e.lost === true ? ' (the session was closed without saying so)' : ''),
      'Worked ' + formatDuration(e.working_s) + ', waited for you ' + formatDuration(e.waiting_s) + ', ' + formatDuration(e.duration_s) + ' in all',
    ];
    const detail = text(e.detail, 80);
    if (detail) tip.push(detail);
    rows.push({
      key: e.session_id,
      project,
      acctLabel: text(account.label, 40) || 'Other',
      acctColor: accountColor(account.color),
      stateText: finalStateText(state),
      stateColor: finalStateColor(state),
      endedText: endedText(at - Math.floor(e.ended_at)),
      totalText: formatDuration(e.duration_s) + ' in all',
      tip: tip.join('\n'),
    });
  }
  return rows;
}

// ---- While you were away ----

// Whether the popup has been closed long enough to say what changed: `closedAt` is when it was closed (0 or missing: it was not
// seen closed, so there is nothing to say), `now` the time it opens, both in seconds.
export function wasAway(closedAt, now, afterSeconds = AWAY_AFTER_S) {
  return isTime(closedAt) && closedAt > 0 && isTime(now) && now - closedAt > afterSeconds;
}

// "1 needs you · 1 error · 2 finished · 1 ended since you last looked", from the history since `since` (epoch seconds), or '' when
// nothing changed. Each count is of sessions, not of changes: a session that finished three turns is one finished. `needs you`
// counts the sessions that are waiting for you now and began to wait after `since`; `error` and `finished` the ones that went
// into that state after `since` (whatever they do now); `ended` the ones that ended after it.
export function awaySummary(doc, since) {
  if (!doc || typeof doc !== 'object' || !isTime(since) || since <= 0) return '';
  const now = isTime(doc.now) ? doc.now : 0;
  const live = Array.isArray(doc.live) ? doc.live : [];
  let needs = 0;
  let errors = 0;
  let finished = 0;
  for (let i = 0; i < live.length; i++) {
    if (!live[i] || typeof live[i] !== 'object') continue;
    const segs = cleanSegments(live[i].segments, now);
    let fin = false;
    let err = false;
    for (let j = 0; j < segs.length; j++) {
      if (segs[j].from <= since) continue;
      if (segs[j].state === 'done') fin = true;
      if (segs[j].state === 'error') err = true;
    }
    const last = segs[segs.length - 1];
    if (last && last.open && last.state === 'waiting' && last.from > since) needs += 1;
    if (fin) finished += 1;
    if (err) errors += 1;
  }
  let ended = 0;
  const gone = Array.isArray(doc.ended) ? doc.ended : [];
  for (let i = 0; i < gone.length; i++) {
    if (gone[i] && typeof gone[i] === 'object' && isTime(gone[i].ended_at) && gone[i].ended_at > since) ended += 1;
  }
  const parts = [];
  if (needs) parts.push(needs + (needs > 1 ? ' need you' : ' needs you'));
  if (errors) parts.push(errors + ' error' + (errors > 1 ? 's' : ''));
  if (finished) parts.push(finished + ' finished');
  if (ended) parts.push(ended + ' ended');
  return parts.length ? parts.join(' · ') + ' since you last looked' : '';
}
