// What `clawd-status usage` says about tokens and context, as the popup writes it: 124k, 1.8M, 62%, an estimate, the colour of the
// context meter, the tooltips and the line of the opened row. Pure logic, plain ECMAScript only (imported from QML's V4 engine and
// from `node --test`). A document comes from a script, so nothing in it is trusted: a number that is not one counts as nothing, a
// text is cut to one plain line, and a document that is not one gives no entry at all.
import { colors, thresholds } from './theme.mjs';
import { accountColor } from './format.mjs';

// One line of plain text, at most `max` characters: control characters and line breaks fold into single blanks.
function plain(value, max) {
  if (typeof value !== 'string') return '';
  const text = value.slice(0, 400).replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]+/g, ' ').replace(/ +/g, ' ').trim();
  return text.length > max ? text.slice(0, max - 1) + '…' : text;
}

// A count: a number (or the digits of one) from 0 up, else 0.
function count(value) {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? Math.floor(value) : 0;
}

// A number that may be missing: null when it is not a usable one.
function maybe(value, min) {
  return typeof value === 'number' && Number.isFinite(value) && value >= min ? value : null;
}

const UNITS = [[1e9, 'G'], [1e6, 'M'], [1e3, 'k']];

// 7, 999, 1k, 1.2k, 9.9k, 12k, 124k, 999k, 1M, 1.8M, 9.1M, 12M, 352M, 2G: one decimal below 10 of a unit and none above, a trailing
// ".0" left out, a number that would round up to 1000 of a unit written in the next one. '' for what is not a count.
export function formatTokens(value) {
  let n;
  if (typeof value === 'number') n = value;
  else if (typeof value === 'string' && /^[0-9]+(\.[0-9]+)?$/.test(value)) n = Number(value);
  else return '';
  if (!Number.isFinite(n) || n < 0) return '';
  const whole = Math.round(n);
  if (whole < 1000) return String(whole);
  let at = UNITS.length - 1;
  while (at > 0 && whole >= UNITS[at - 1][0]) at -= 1;
  if (Math.round(whole / UNITS[at][0]) >= 1000 && at > 0) at -= 1;      // 999.5k is 1M
  const [size, letter] = UNITS[at];
  const tenths = Math.round(whole / (size / 10));
  if (tenths < 100) return (tenths / 10).toFixed(1).replace(/\.0$/, '') + letter;
  return String(Math.round(whole / size)) + letter;
}

// ---- the context meter ----

// The context over the window, in percent; null when either is not known. It can be above 100 when the window is a wrong one.
export function percentOf(entry) {
  if (!entry || typeof entry !== 'object') return null;
  const tokens = maybe(entry.contextTokens, 0);
  const limit = maybe(entry.contextLimit, 1);
  return tokens === null || limit === null ? null : (tokens / limit) * 100;
}

// "62%"; "<1%" for something above 0 and under 1.
export function percentText(pct) {
  if (typeof pct !== 'number' || !Number.isFinite(pct) || pct < 0) return '';
  if (pct > 0 && pct < 1) return '<1%';
  return Math.round(pct) + '%';
}

// 'ok' up to 80 %, 'warn' above 80, 'error' above 95: judged on the whole percent that is written, so that 80.4 (written 80%) is not
// drawn in the colour of "above 80".
export function levelOf(pct) {
  if (typeof pct !== 'number' || !Number.isFinite(pct)) return 'ok';
  const shown = Math.round(pct);
  if (shown > thresholds.contextError) return 'error';
  if (shown > thresholds.contextWarn) return 'warn';
  return 'ok';
}

export function meterColor(entry) {
  const level = levelOf(percentOf(entry));
  return level === 'error' ? colors.error : level === 'warn' ? colors.waiting : colors.textMuted;
}

// How much of the bar is full (0 to 1); null when there is no window to be a share of.
export function meterFill(entry) {
  const pct = percentOf(entry);
  return pct === null ? null : Math.min(pct / 100, 1);
}

// The text in the row: "62% ctx", or "124k ctx" when the window is not known, or nothing when the context is not.
export function contextText(entry) {
  if (!entry || typeof entry !== 'object') return '';
  const pct = percentOf(entry);
  if (pct !== null) return percentText(pct) + ' ctx';
  const tokens = maybe(entry.contextTokens, 0);
  return tokens === null ? '' : formatTokens(tokens) + ' ctx';
}

// ---- estimates, tooltips and the opened row's line ----

// "≈ $1.20", always written as an estimate; "< $0.01" for less than a cent; nothing for what is not an amount.
export function estimateText(cost, currency) {
  if (typeof cost !== 'number' || !Number.isFinite(cost) || cost < 0) return '';
  const sign = plain(currency, 3) || '$';
  if (cost > 0 && cost < 0.005) return '< ' + sign + '0.01';
  return '≈ ' + sign + cost.toFixed(2);
}

// "Context 124k of 200k (62%) · 1.8M tokens this session (400k in subagents) · model example-model-large · ≈ $1.20". The tokens are
// the new ones (input, output, cache writes); the opened row has the split, cache reads included.
export function tooltip(entry) {
  if (!entry) return '';
  const parts = [];
  const pct = percentOf(entry);
  if (entry.contextTokens === null) parts.push('Context not known yet');
  else if (entry.contextLimit !== null) parts.push('Context ' + formatTokens(entry.contextTokens) + ' of ' + formatTokens(entry.contextLimit) + ' (' + percentText(pct) + ')');
  else parts.push('Context ' + formatTokens(entry.contextTokens));
  parts.push(formatTokens(entry.tokens) + ' tokens ' + (entry.complete ? 'this session' : 'so far') +
             (entry.agentTokens > 0 ? ' (' + formatTokens(entry.agentTokens) + ' in subagents)' : ''));
  if (entry.model) parts.push('model ' + entry.model);
  const estimate = estimateText(entry.cost, entry.currency);
  if (estimate) parts.push(estimate);
  return parts.join(' · ');
}

// "in 1.2M · out 84k · cache read 9.1M · cache write 310k"
export function splitText(entry) {
  if (!entry) return '';
  return 'in ' + formatTokens(entry.input) + ' · out ' + formatTokens(entry.output) + ' · cache read ' + formatTokens(entry.cacheRead) +
         ' · cache write ' + formatTokens(entry.cacheWrite);
}

// ---- the document ----

// Whether the document is a usable answer that says usage is on.
export function enabled(doc) {
  return !!doc && typeof doc === 'object' && !Array.isArray(doc) && doc.enabled !== false && Array.isArray(doc.sessions);
}

function currencyOf(doc) {
  return doc.priced === true && typeof doc.currency === 'string' ? plain(doc.currency, 3) || '$' : '$';
}

function totals(value) {
  const t = value && typeof value === 'object' ? value : {};
  return { input: count(t.input), output: count(t.output), cacheRead: count(t.cache_read), cacheWrite: count(t.cache_write) };
}

// One session of the document with every number made safe, or null.
export function entryOf(doc, sid) {
  if (!enabled(doc)) return null;
  for (let i = 0; i < doc.sessions.length; i++) {
    const s = doc.sessions[i];
    if (!s || typeof s !== 'object' || s.session_id !== sid) continue;
    const t = totals(s.total_tokens);
    return {
      sid: sid,
      account: s.account && typeof s.account === 'object'
        ? { label: plain(s.account.label, 40) || 'Other', color: accountColor(s.account.color) } : { label: 'Other', color: accountColor(null) },
      model: plain(s.model, 64),
      contextTokens: maybe(s.context_tokens, 0) === null ? null : Math.floor(s.context_tokens),
      contextLimit: maybe(s.context_limit, 1) === null ? null : Math.floor(s.context_limit),
      tokens: count(s.tokens),
      input: t.input, output: t.output, cacheRead: t.cacheRead, cacheWrite: t.cacheWrite,
      agentTokens: count(s.agent_tokens),
      cost: doc.priced === true ? maybe(s.cost_estimate, 0) : null,
      currency: currencyOf(doc),
      complete: s.complete === true,
    };
  }
  return null;
}

// The accounts of the document that have a live session, with every number made safe.
export function accountList(doc) {
  if (!enabled(doc) || !Array.isArray(doc.accounts)) return [];
  const out = [];
  for (let i = 0; i < doc.accounts.length; i++) {
    const a = doc.accounts[i];
    if (!a || typeof a !== 'object' || count(a.sessions) === 0) continue;
    const t = totals(a.total_tokens);
    const e = a.ended && typeof a.ended === 'object' && count(a.ended.sessions) > 0
      ? { sessions: count(a.ended.sessions), tokens: count(a.ended.tokens), cost: doc.priced === true ? maybe(a.ended.cost_estimate, 0) : null } : null;
    out.push({
      label: plain(a.label, 40) || 'Other',
      color: accountColor(a.color),
      sessions: count(a.sessions),
      tokens: count(a.tokens),
      input: t.input, output: t.output, cacheRead: t.cacheRead, cacheWrite: t.cacheWrite,
      cost: doc.priced === true ? maybe(a.cost_estimate, 0) : null,
      costSessions: count(a.cost_sessions),
      currency: currencyOf(doc),
      ended: e,
    });
  }
  return out;
}

function sessionsText(n) {
  return n + (n === 1 ? ' session' : ' sessions');
}

// The footer's segments, one for each account with a live session: "Personal 3.1M" (and an estimate behind it when every session of
// the account has one) in the account's colour, with the tip that has the rest.
export function accountSegments(doc) {
  return accountList(doc).map((a) => {
    const whole = a.cost !== null && a.costSessions === a.sessions;
    let tip = a.label + ': ' + formatTokens(a.tokens) + ' tokens in ' + sessionsText(a.sessions) + ' · in ' + formatTokens(a.input) +
              ' · out ' + formatTokens(a.output) + ' · cache read ' + formatTokens(a.cacheRead) + ' · cache write ' + formatTokens(a.cacheWrite);
    if (a.cost !== null) {
      tip += ' · ' + estimateText(a.cost, a.currency) + (whole ? '' : ' for ' + a.costSessions + ' of ' + a.sessions + ' sessions');
    }
    if (a.ended) {
      tip += ' · plus ' + sessionsText(a.ended.sessions) + ' that ended in the last 24 h: ' + formatTokens(a.ended.tokens) + ' tokens' +
             (a.ended.cost !== null ? ', ' + estimateText(a.ended.cost, a.currency) : '');
    }
    return {
      key: a.label,
      label: a.label,
      color: a.color,
      text: a.label + ' ' + formatTokens(a.tokens) + (whole ? ' ' + estimateText(a.cost, a.currency) : ''),
      tip: tip,
    };
  });
}
