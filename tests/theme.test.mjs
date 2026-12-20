// Tests for package/contents/code/theme.mjs: the values every QML file of the popup shares (colours, type sizes, radii,
// control sizes), so one change reaches every file, and the contrast of text against what it is drawn on.
import test from 'node:test';
import assert from 'node:assert/strict';
import { colors, fonts, radii, sizes, gaps, delays, thresholds } from '../package/contents/code/theme.mjs';
import { stateColor } from '../package/contents/code/format.mjs';
import { serviceRows } from '../package/contents/code/services.mjs';

// WCAG relative luminance and contrast ratio of two #rrggbb colours
function luminance(hex) {
  const lin = (v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  const n = parseInt(hex.slice(1), 16);
  return 0.2126 * lin(((n >> 16) & 255) / 255) + 0.7152 * lin(((n >> 8) & 255) / 255) + 0.0722 * lin((n & 255) / 255);
}
function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

test('every colour is a six-digit hex value', () => {
  for (const [name, value] of Object.entries(colors)) assert.match(value, /^#[0-9a-fA-F]{6}$/, name);
});

test('the state colours and the Clawd colour are the identity of the popup', () => {
  assert.equal(colors.waiting, '#f67400');
  assert.equal(colors.error, '#ff6b6b');
  assert.equal(colors.working, '#3daee9');
  assert.equal(colors.done, '#27ae60');
  assert.equal(colors.ready, '#a1a9b1');
  assert.equal(colors.idle, '#a1a9b1');
  assert.equal(colors.clawd, '#D97757');
});

test('format.mjs and services.mjs take their colours from the theme', () => {
  for (const state of ['waiting', 'error', 'working', 'done', 'ready', 'idle']) assert.equal(stateColor(state), colors[state], state);
  assert.equal(stateColor('no such state'), colors.idle);
  const rows = serviceRows({
    services: [{ id: 'a', running: true }, { id: 'b', running: false }],
  });
  assert.equal(rows[0].dot, colors.done);   // running is drawn like a finished session
  assert.equal(rows[1].dot, colors.idle);   // stopped like an idle one
});

test('type sizes: one scale, the smallest 11 px, titles bigger than names, names not smaller than body text', () => {
  assert.deepEqual(Object.values(fonts).filter((v) => !Number.isInteger(v)), []);
  assert.equal(fonts.label, 11);
  assert.ok(fonts.caption > fonts.label && fonts.secondary > fonts.caption && fonts.body > fonts.secondary);
  assert.ok(fonts.name === fonts.body && fonts.title > fonts.name);
});

test('one height for every button, and a row height the buttons fit in with room to spare', () => {
  assert.equal(sizes.control, 32);
  assert.equal(sizes.row, 44);
  assert.ok(sizes.row - sizes.control >= 8);
  assert.ok(radii.control < radii.panel && radii.panel < radii.card);
  assert.ok(gaps.small < gaps.medium && gaps.medium <= gaps.large);
});

test('text is readable (at least 4.5 : 1) on every surface it is drawn on', () => {
  const surfaces = ['card', 'rowHover', 'rowSelected', 'control', 'controlHover', 'controlPressed'];
  const texts = ['text', 'textSecondary', 'textMuted'];
  for (const s of surfaces) for (const t of texts) {
    if (s !== 'card' && t === 'textMuted' && !['rowHover', 'rowSelected'].includes(s)) continue; // muted text is not put on buttons
    assert.ok(contrast(colors[t], colors[s]) >= 4.5, `${t} on ${s}: ${contrast(colors[t], colors[s]).toFixed(2)}`);
  }
  for (const state of ['waiting', 'error', 'working', 'done', 'idle']) {
    for (const s of ['card', 'rowHover', 'rowSelected']) {
      assert.ok(contrast(colors[state], colors[s]) >= 4.5, `${state} on ${s}: ${contrast(colors[state], colors[s]).toFixed(2)}`);
    }
  }
});

test('text on the filled controls, the bars, the tags and the office', () => {
  assert.ok(contrast(colors.onAccent, colors.accent) >= 7);
  assert.ok(contrast(colors.onAccent, colors.accentPressed) >= 4.5);
  assert.ok(contrast(colors.error, colors.errorFill) >= 4.5);
  assert.ok(contrast(colors.text, colors.warningFill) >= 7);
  assert.ok(contrast(colors.text, colors.tag) >= 7);
  assert.ok(contrast(colors.text, colors.tagSelected) >= 4.5);
  assert.ok(contrast(colors.stationLabel, colors.scene) >= 7);
});

test('the timeline strip: a thin bar, a narrowest segment, and every state colour shows against the track', () => {
  assert.ok(sizes.timeline >= 6 && sizes.timeline <= 8);
  assert.ok(Number.isInteger(sizes.timeline) && Number.isInteger(sizes.timelineMin) && sizes.timelineMin >= 2);
  assert.ok(sizes.recentRow >= sizes.control && sizes.recentRow < sizes.row);
  // the track is the scene's dark, and the strip is drawn on the open row (rowSelected): the colours must stand out from both
  for (const state of ['waiting', 'error', 'working', 'done', 'ready']) {
    assert.ok(contrast(colors[state], colors.scene) >= 3, `${state} on the track: ${contrast(colors[state], colors.scene).toFixed(2)}`);
    assert.ok(contrast(colors[state], colors.rowSelected) >= 3, `${state} on the open row`);
  }
  assert.ok(contrast(colors.scene, colors.rowSelected) >= 1.1);
  // the folded part of an old timeline is muted: not one of the state colours
  for (const state of ['waiting', 'error', 'working', 'done', 'ready']) assert.notEqual(colors.cardBorder, colors[state]);
  assert.ok(contrast(colors.cardBorder, colors.scene) >= 1.3);
});

test('the columns of the session list and of the Recently finished list come from the theme, and fit in the scene', () => {
  assert.deepEqual([sizes.colProject, sizes.colAccount, sizes.colState], [150, 70, 72]);
  assert.ok(Number.isInteger(sizes.recentRows) && sizes.recentRows >= 3);
  // the Recently finished row: a dot, the project, the account, the state (what is left), the total and the end, five gaps, two paddings
  const fixed = 2 * gaps.large + sizes.dot + sizes.colProject + sizes.colAccount + sizes.colTotal + sizes.colEnded + 5 * gaps.large;
  assert.ok(sizes.scene - fixed >= 200, `the state text has ${sizes.scene - fixed} px`);
  // a session row: a dot, three columns and the detail (what is left, at least 300)
  assert.ok(sizes.scene - (2 * gaps.large + sizes.dot + sizes.colProject + sizes.colAccount + sizes.colState + 4 * gaps.large) >= 300);
});

test('the tooltip delays are in the theme, the one on the strip quicker than the others', () => {
  assert.equal(delays.tooltip, 400);
  assert.ok(delays.segment > 0 && delays.segment < delays.tooltip);
  for (const v of Object.values(delays)) assert.ok(Number.isInteger(v));
});

test('the context meter: thresholds in order, a thin bar, a column that leaves the detail its room, colours that show on every row and on the track', () => {
  assert.deepEqual(thresholds, { contextWarn: 80, contextError: 95 });
  assert.ok(thresholds.contextWarn > 0 && thresholds.contextWarn < thresholds.contextError && thresholds.contextError < 100);
  assert.ok(Number.isInteger(sizes.meter) && sizes.meter >= 2 && sizes.meter <= 4);
  assert.ok(Number.isInteger(sizes.colContext) && sizes.colContext >= 48);
  // a session row with the meter: a dot, four columns and the detail (what is left, at least 300)
  const left = sizes.scene - (2 * gaps.large + sizes.dot + sizes.colProject + sizes.colAccount + sizes.colContext + sizes.colState + 5 * gaps.large);
  assert.ok(left >= 300, `the detail has ${left} px`);
  for (const color of ['textMuted', 'waiting', 'error']) {
    for (const surface of ['card', 'rowHover', 'rowSelected']) {
      assert.ok(contrast(colors[color], colors[surface]) >= 4.5, `${color} on ${surface}`);
    }
    assert.ok(contrast(colors[color], colors.cardBorder) >= 3, `${color} on the bar's track: ${contrast(colors[color], colors.cardBorder).toFixed(2)}`);
  }
});
