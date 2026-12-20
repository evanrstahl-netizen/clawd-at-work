// Tests for package/contents/code/usage.mjs: the numbers `clawd-status usage` gives, as the popup writes them (124k, 1.8M, 62%, an
// estimate), the colour of the context meter, the tooltips, and a document that is not what it should be.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  enabled, entryOf, accountList, formatTokens, percentOf, percentText, levelOf, contextText, meterColor, meterFill, tooltip,
  splitText, estimateText, accountSegments,
} from '../package/contents/code/usage.mjs';
import { colors, thresholds } from '../package/contents/code/theme.mjs';

const SESSION = {
  session_id: 'docs-1', account: { label: 'Personal', color: '#ffe08a' }, model: 'example-model-large', context_tokens: 124000,
  context_limit: 200000, tokens: 1800000, total_tokens: { input: 1200000, output: 84000, cache_read: 9100000, cache_write: 310000 },
  agent_tokens: 400000, complete: true,
};

function doc(over) {
  return Object.assign({ enabled: true, now: 1800000000, priced: false, sessions: [SESSION], accounts: [] }, over || {});
}

// ---- formatTokens ----

test('formatTokens: whole numbers up to 999, then k and M with one decimal below 10, as the popup writes them', () => {
  const rows = [
    [0, '0'], [7, '7'], [999, '999'], [1000, '1k'], [1234, '1.2k'], [9949, '9.9k'], [9950, '10k'], [12345, '12k'], [84000, '84k'],
    [124000, '124k'], [310000, '310k'], [870000, '870k'], [999499, '999k'], [999500, '1M'], [1000000, '1M'], [1200000, '1.2M'],
    [1800000, '1.8M'], [3100000, '3.1M'], [9100000, '9.1M'], [9960000, '10M'], [12300000, '12M'], [351856788, '352M'],
    [999500000, '1G'], [2037515447, '2G'], [12500000000, '13G'],
  ];
  for (const [n, text] of rows) assert.equal(formatTokens(n), text, String(n));
});

test('formatTokens: what is not a count is no text', () => {
  for (const v of [undefined, null, NaN, Infinity, -Infinity, -1, 'x', {}, [], true]) assert.equal(formatTokens(v), '', String(v));
  assert.equal(formatTokens('1500'), '1.5k');
  assert.equal(formatTokens(12.6), '13');
});

// ---- the context meter ----

test('percentOf: the context over the window, null when either is not known', () => {
  assert.equal(percentOf({ contextTokens: 124000, contextLimit: 200000 }), 62);
  assert.equal(percentOf({ contextTokens: 0, contextLimit: 200000 }), 0);
  assert.equal(percentOf({ contextTokens: 250000, contextLimit: 200000 }), 125);     // a window that is too small is not hidden
  for (const e of [{ contextTokens: null, contextLimit: 200000 }, { contextTokens: 5, contextLimit: null }, { contextTokens: 5, contextLimit: 0 }, null, {}]) {
    assert.equal(percentOf(e), null, JSON.stringify(e));
  }
});

test('percentText: whole percent, under 1 % as <1%', () => {
  assert.equal(percentText(62), '62%');
  assert.equal(percentText(61.6), '62%');
  assert.equal(percentText(0), '0%');
  assert.equal(percentText(0.4), '<1%');
  assert.equal(percentText(100), '100%');
  assert.equal(percentText(125.2), '125%');
  assert.equal(percentText(null), '');
});

test('levelOf: muted up to 80 %, the waiting colour above 80, the error colour above 95 (the thresholds of the theme)', () => {
  assert.deepEqual(thresholds, { contextWarn: 80, contextError: 95 });
  assert.equal(levelOf(0), 'ok');
  assert.equal(levelOf(80), 'ok');
  assert.equal(levelOf(80.4), 'ok');       // it is written 80%
  assert.equal(levelOf(81), 'warn');
  assert.equal(levelOf(95), 'warn');
  assert.equal(levelOf(95.4), 'warn');     // 95%
  assert.equal(levelOf(96), 'error');
  assert.equal(levelOf(200), 'error');
  assert.equal(levelOf(null), 'ok');
});

test('meterColor takes its colours from the theme', () => {
  const at = (pct) => meterColor({ contextTokens: pct, contextLimit: 100 });
  assert.equal(at(10), colors.textMuted);
  assert.equal(at(80), colors.textMuted);
  assert.equal(at(81), colors.waiting);
  assert.equal(at(95), colors.waiting);
  assert.equal(at(96), colors.error);
  assert.equal(meterColor({ contextTokens: 5, contextLimit: null }), colors.textMuted);
});

test('meterFill: the share of the bar that is full, never above 1; null without a window', () => {
  assert.equal(meterFill({ contextTokens: 50, contextLimit: 200 }), 0.25);
  assert.equal(meterFill({ contextTokens: 500, contextLimit: 200 }), 1);
  assert.equal(meterFill({ contextTokens: 0, contextLimit: 200 }), 0);
  assert.equal(meterFill({ contextTokens: 5, contextLimit: null }), null);
  assert.equal(meterFill(null), null);
});

test('contextText: 62% ctx, or the size when the window is not known, or nothing', () => {
  assert.equal(contextText({ contextTokens: 124000, contextLimit: 200000 }), '62% ctx');
  assert.equal(contextText({ contextTokens: 124000, contextLimit: null }), '124k ctx');
  assert.equal(contextText({ contextTokens: null, contextLimit: 200000 }), '');
  assert.equal(contextText(null), '');
});

// ---- tooltips and the line of the opened row ----

test('tooltip: the context, the tokens, the model, and an estimate only with one', () => {
  const e = entryOf(doc(), 'docs-1');
  assert.equal(tooltip(e), 'Context 124k of 200k (62%) · 1.8M tokens this session (400k in subagents) · model example-model-large');
  const priced = entryOf(doc({ priced: true, currency: '$', sessions: [Object.assign({}, SESSION, { cost_estimate: 1.2 })] }), 'docs-1');
  assert.equal(tooltip(priced), 'Context 124k of 200k (62%) · 1.8M tokens this session (400k in subagents) · model example-model-large · ≈ $1.20');
});

test('tooltip: no window, no context yet, no subagents, a session that is still being counted', () => {
  const no = (over) => entryOf(doc({ sessions: [Object.assign({}, SESSION, over)] }), 'docs-1');
  assert.equal(tooltip(no({ context_limit: undefined })), 'Context 124k · 1.8M tokens this session (400k in subagents) · model example-model-large');
  assert.equal(tooltip(no({ context_tokens: undefined })), 'Context not known yet · 1.8M tokens this session (400k in subagents) · model example-model-large');
  assert.equal(tooltip(no({ agent_tokens: 0 })), 'Context 124k of 200k (62%) · 1.8M tokens this session · model example-model-large');
  assert.equal(tooltip(no({ complete: false })), 'Context 124k of 200k (62%) · 1.8M tokens so far (400k in subagents) · model example-model-large');
  assert.equal(tooltip(no({ model: undefined })), 'Context 124k of 200k (62%) · 1.8M tokens this session (400k in subagents)');
});

test('splitText: the four kinds of tokens on one line', () => {
  assert.equal(splitText(entryOf(doc(), 'docs-1')), 'in 1.2M · out 84k · cache read 9.1M · cache write 310k');
  assert.equal(splitText(null), '');
});

test('estimateText: an estimate is written as one (≈), with two decimals and the currency of the table', () => {
  assert.equal(estimateText(1.2, '$'), '≈ $1.20');
  assert.equal(estimateText(0, '$'), '≈ $0.00');
  assert.equal(estimateText(0.004, '$'), '< $0.01');
  assert.equal(estimateText(1234.5, '€'), '≈ €1234.50');
  assert.equal(estimateText(3.456, ''), '≈ $3.46');
  for (const v of [null, undefined, NaN, -1, 'x', Infinity]) assert.equal(estimateText(v, '$'), '', String(v));
});

// ---- accounts ----

test('accountSegments: one per account with live sessions, in the document order, in the account colour', () => {
  const d = doc({
    accounts: [
      { label: 'Personal', color: '#ffe08a', sessions: 2, tokens: 3100000, total_tokens: { input: 2000000, output: 100000, cache_read: 9000000, cache_write: 1000000 } },
      { label: 'Work', color: '#5aa9e6', sessions: 1, tokens: 870000, total_tokens: { input: 800000, output: 60000, cache_read: 5000, cache_write: 10000 } },
      { label: 'Other', color: '#c8ced4', sessions: 0, tokens: 0, total_tokens: { input: 0, output: 0, cache_read: 0, cache_write: 0 }, ended: { sessions: 2, tokens: 5000 } },
    ],
  });
  const seg = accountSegments(d);
  assert.deepEqual(seg.map((s) => [s.label, s.color, s.text]), [['Personal', '#ffe08a', 'Personal 3.1M'], ['Work', '#5aa9e6', 'Work 870k']]);
  assert.equal(seg[0].tip, 'Personal: 3.1M tokens in 2 sessions · in 2M · out 100k · cache read 9M · cache write 1M');
  assert.equal(seg[1].tip, 'Work: 870k tokens in 1 session · in 800k · out 60k · cache read 5k · cache write 10k');
});

test('accountSegments: the estimate follows the tokens only when every session of the account has one', () => {
  const acct = (over) => ({ label: 'Personal', color: '#ffe08a', sessions: 2, tokens: 3100000, total_tokens: { input: 1, output: 1, cache_read: 1, cache_write: 1 }, ...over });
  const d = (a) => doc({ priced: true, currency: '$', accounts: [a] });
  assert.equal(accountSegments(d(acct({ cost_estimate: 4.2, cost_sessions: 2 })))[0].text, 'Personal 3.1M ≈ $4.20');
  const part = accountSegments(d(acct({ cost_estimate: 4.2, cost_sessions: 1 })))[0];
  assert.equal(part.text, 'Personal 3.1M');
  assert.match(part.tip, /≈ \$4\.20 for 1 of 2 sessions/);
  assert.equal(accountSegments(d(acct({})))[0].text, 'Personal 3.1M');
});

test('accountSegments: what ended today is in the tip, not in the line', () => {
  const a = { label: 'Work', color: '#5aa9e6', sessions: 1, tokens: 870000, total_tokens: { input: 1, output: 1, cache_read: 1, cache_write: 1 },
              ended: { sessions: 3, tokens: 1200000, cost_estimate: 0.5 } };
  const [s] = accountSegments(doc({ priced: true, currency: '$', accounts: [a] }));
  assert.equal(s.text, 'Work 870k');
  assert.match(s.tip, /plus 3 sessions that ended in the last 24 h: 1\.2M tokens, ≈ \$0\.50/);
  const [s2] = accountSegments(doc({ accounts: [Object.assign({}, a, { ended: { sessions: 1, tokens: 5000 } })] }));
  assert.match(s2.tip, /plus 1 session that ended in the last 24 h: 5k tokens$/);
});

test('accountSegments: an account colour that is not a colour is grey, a long or odd label is cut and plain', () => {
  const [s] = accountSegments(doc({ accounts: [{ label: 'x'.repeat(100) + '\u001b[31m\nred', color: 'red', sessions: 1, tokens: 5, total_tokens: {} }] }));
  assert.equal(s.color, colors.otherAccount);
  assert.ok(s.label.length <= 40);
  assert.doesNotMatch(s.label, /[\u0000-\u001f\u007f]/);
});

// ---- the document ----

test('enabled: only a document that says it is off is off', () => {
  assert.equal(enabled(doc()), true);
  assert.equal(enabled({ enabled: false, sessions: [], accounts: [] }), false);
  assert.equal(enabled(null), false);
  assert.equal(enabled(undefined), false);
  assert.equal(enabled('x'), false);
});

test('entryOf: the session by id, with every number made safe', () => {
  assert.equal(entryOf(doc(), 'nope'), null);
  assert.equal(entryOf(null, 'docs-1'), null);
  assert.equal(entryOf(doc({ enabled: false }), 'docs-1'), null);
  assert.equal(entryOf(doc({ sessions: 5 }), 'docs-1'), null);
  assert.equal(entryOf(doc({ sessions: [null, 5, 'x', []] }), 'docs-1'), null);
  const e = entryOf(doc(), 'docs-1');
  assert.deepEqual(
    { ...e, account: undefined },
    { sid: 'docs-1', account: undefined, model: 'example-model-large', contextTokens: 124000, contextLimit: 200000, tokens: 1800000,
      input: 1200000, output: 84000, cacheRead: 9100000, cacheWrite: 310000, agentTokens: 400000, cost: null, currency: '$', complete: true },
  );
  const bad = entryOf(doc({ sessions: [{ session_id: 'docs-1', context_tokens: 'x', context_limit: -5, tokens: NaN, total_tokens: 'no', agent_tokens: {},
                                         model: 5, cost_estimate: 'free', complete: 'yes' }] }), 'docs-1');
  assert.deepEqual(
    { ...bad, account: undefined },
    { sid: 'docs-1', account: undefined, model: '', contextTokens: null, contextLimit: null, tokens: 0, input: 0, output: 0, cacheRead: 0,
      cacheWrite: 0, agentTokens: 0, cost: null, currency: '$', complete: false },
  );
});

test('entryOf: the model is plain text of at most 64 characters', () => {
  const e = entryOf(doc({ sessions: [Object.assign({}, SESSION, { model: 'm'.repeat(200) + '\u001b[0m<b>\n' })] }), 'docs-1');
  assert.ok(e.model.length <= 64);
  assert.doesNotMatch(e.model, /[\u0000-\u001f\u007f]/);
});

test('entryOf: the currency and the estimate are the table of the user, and only in a priced document', () => {
  const s = Object.assign({}, SESSION, { cost_estimate: 2.5 });
  assert.equal(entryOf(doc({ priced: true, currency: '€', sessions: [s] }), 'docs-1').currency, '€');
  assert.equal(entryOf(doc({ priced: true, currency: '€', sessions: [s] }), 'docs-1').cost, 2.5);
  assert.equal(entryOf(doc({ priced: false, sessions: [s] }), 'docs-1').cost, null);
  assert.equal(entryOf(doc({ priced: true, currency: 'a very long thing', sessions: [s] }), 'docs-1').currency.length <= 3, true);
});

test('accountList: only a list of objects, and an account with no live session is not in it', () => {
  assert.deepEqual(accountList(null), []);
  assert.deepEqual(accountList(doc({ accounts: 5 })), []);
  assert.deepEqual(accountList(doc({ enabled: false, accounts: [{ label: 'a', sessions: 1 }] })), []);
  assert.equal(accountList(doc({ accounts: [{ label: 'a', sessions: 0, tokens: 0 }, null, 5, { label: 'b', sessions: 1, tokens: 3 }] })).length, 1);
});
