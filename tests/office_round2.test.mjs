// The office's guarantees at every zoom, the preference for a figure that needs the user, and the bounds on place()'s work.
import test from 'node:test';
import assert from 'node:assert/strict';
import { place, placeStats, BUDGET_LEAD, BUDGET_SUB, RETRY_BUDGET } from '../package/contents/code/office.mjs';
import { figuresOf, track, capSessions, MAX_SESSIONS, MAX_AGENTS } from '../package/contents/code/figures.mjs';
import { sess, STRESS, NORMAL, mulberry32, checkCrowd, STYLES, STYLE_ORDER } from './helpers/office_scenes.mjs';

const ZOOMS = [1, 0.75, 0.5];
const LEAD_STATIONS = ['think', 'read', 'write', 'bash', 'web', 'meeting', 'waiting', 'ready', 'done', 'error', 'idle'];
const SUB_ACTIVITY = ['brief', 'think', 'read', 'write', 'bash', 'web'];

function figs(sessions) {
  return figuresOf(sessions, track(undefined, sessions));
}

function asking(n, others, activity = 'bash') {
  const out = [];
  for (let i = 0; i < n; i++) {
    out.push(sess('q' + i, 'waiting', 'waiting', { agents: [[activity, { waiting: true }], ...Array.from({ length: others }, () => ['read'])] }));
  }
  return out;
}

// No figure that needs the user is left out while a subagent that does not is drawn.
function checkPreference(list, out, label) {
  const drawn = new Set(out.figures.map((f) => f.key));
  const missing = list.filter((f) => (f.kind === 'lead' ? f.station === 'waiting' : f.station === 'waiting') && !drawn.has(f.key));
  const subsDrawn = out.figures.filter((f) => f.kind === 'sub' && f.station !== 'waiting').length;
  const askingMissing = missing.filter((f) => f.kind === 'sub');
  assert.ok(askingMissing.length === 0 || subsDrawn === 0, `${label}: ${askingMissing.length} asking subagents are counted while ${subsDrawn} others are drawn`);
}

test('the saturated door: 6 sessions each with one asking and two reading subagents draw every asking one (Open plan repro)', () => {
  const list = figs(asking(6, 2));
  const out = place(list, 'open');
  const drawn = new Set(out.figures.map((f) => f.key));
  assert.equal(list.filter((f) => f.station === 'waiting' && f.kind === 'sub' && !drawn.has(f.key)).length, 0);
  const askers = out.figures.filter((f) => f.kind === 'sub' && f.station === 'waiting');
  assert.equal(askers.length, 6);
  assert.ok(askers.every((f) => f.pose === 'waiting'), 'they keep their waiting pose');
  checkCrowd(out.figures, STYLES.open, 'open repro');
});

for (const id of STYLE_ORDER) {
  const style = STYLES[id];

  for (const zoom of ZOOMS) {
    test(`${id} at zoom ${zoom}: the guarantee holds on the real click box (stress, every station, the door, three times the capacity, seeded mixes)`, () => {
      const scenes = [['stress', STRESS], ['normal', NORMAL]];
      for (const st of LEAD_STATIONS) scenes.push([`40 leads at ${st}`, Array.from({ length: 40 }, (_, i) => sess('l' + i, 'p' + i, st))]);
      for (const act of SUB_ACTIVITY) {
        scenes.push([`1+39 at ${act}`, [sess('a', 'p', act === 'brief' ? 'meeting' : 'idle', { agents: Array.from({ length: 39 }, () => [act]), activity: 'none' })]]);
      }
      scenes.push(['12 at the door', Array.from({ length: 12 }, (_, i) => sess('w' + i, 'project-' + i, 'waiting'))]);
      scenes.push(['asking 12x3', asking(12, 3)]);
      const rand = mulberry32(777 + id.length * 13 + Math.round(zoom * 100));
      for (let run = 0; run < 30; run++) {
        const n = 1 + Math.floor(rand() * 12);
        const mix = [];
        for (let i = 0; i < n; i++) {
          const agents = [];
          for (let k = Math.floor(rand() * 13); k > 0; k--) agents.push([SUB_ACTIVITY[Math.floor(rand() * 6)], { waiting: rand() < 0.15 }]);
          mix.push(sess('s' + i, 'proj-' + i, LEAD_STATIONS[Math.floor(rand() * 11)], { agents }));
        }
        scenes.push([`mix ${run}`, mix]);
      }
      for (const [label, sessions] of scenes) {
        const list = figs(sessions);
        const out = place(list, style, { zoom });
        assert.equal(out.figures.length + out.overflow, list.length, `${label}: every figure is drawn or counted`);
        checkCrowd(out.figures, style, `${id} z${zoom} ${label}`, zoom);
        checkPreference(list, out, `${id} z${zoom} ${label}`);
      }
    });
  }

  test(`${id}: the figures that need the user come before the others: asking subagents and leads at the door, N asking against M others, at and over the cap`, () => {
    for (const zoom of ZOOMS) {
      for (const n of [2, 4, 6, 9, 12, 20]) {
        for (const m of [0, 6, 16, 30, 60]) {
          for (const activity of ['bash', 'read', 'write', 'think', 'web']) {
            const sessions = asking(n, 0, activity).concat(
              m ? [sess('m', 'project-m', 'idle', { agents: Array.from({ length: m }, (_, i) => [SUB_ACTIVITY[1 + (i % 5)]]) })] : []);
            const list = figs(sessions);
            const out = place(list, style, { zoom });
            checkPreference(list, out, `${id} z${zoom} ${n} asking, ${m} others at ${activity}`);
            checkCrowd(out.figures, style, `${id} z${zoom} ${n} asking, ${m} others`, zoom);
          }
        }
      }
    }
  });

  test(`${id}: bare asking subagents whose door and activity zone are both full give way to the others, which are counted instead`, () => {
    const bare = (station, kind, i, extra = {}) => ({ key: `${kind}:${station}:${i}:${extra.workAt || ''}`, kind, sid: 's' + i, agentId: kind === 'sub' ? 'a' + i : '', station, pose: 'working', scarf: '#ffe08a', label: 'x' + i, project: 'x', letter: 'A', accent: '#ff6fb1', ...extra });
    for (const zoom of ZOOMS) {
      const list = [];
      for (let i = 0; i < 14; i++) list.push(bare('waiting', 'lead', list.length));
      for (let i = 0; i < 14; i++) list.push(bare('read', 'lead', list.length));
      for (let i = 0; i < 10; i++) list.push(bare('waiting', 'sub', list.length, { workAt: 'read' }));
      for (const act of ['bash', 'write', 'think', 'web', 'meeting']) for (let i = 0; i < 12; i++) list.push(bare(act, 'sub', list.length));
      const out = place(list, style, { zoom });
      checkCrowd(out.figures, style, `${id} z${zoom} evict`, zoom);
      checkPreference(list, out, `${id} z${zoom} evict`);
    }
  });

  test(`${id}: place() work is bounded: no figure measures more spots than its budget, all together no more than the sum, whatever the crowd`, () => {
    const scenes = [];
    for (const st of LEAD_STATIONS) scenes.push([Array.from({ length: 40 }, (_, i) => sess('l' + i, 'p' + i, st)), 40, 0]);
    for (const act of SUB_ACTIVITY) scenes.push([[sess('a', 'p', 'idle', { agents: Array.from({ length: 39 }, () => [act]), activity: 'none' })], 1, 39]);
    scenes.push([asking(12, 3), 12, 48]);
    let hitLead = 0;
    for (const [sessions, leads, subs] of scenes) {
      const out = place(figs(sessions), style);
      const s = placeStats();
      assert.ok(s.maxLead <= BUDGET_LEAD, `${id}: a lead measured ${s.maxLead} spots`);
      assert.ok(s.maxSub <= BUDGET_SUB, `${id}: a subagent measured ${s.maxSub} spots`);
      assert.ok(s.spots <= leads * BUDGET_LEAD + subs * BUDGET_SUB + RETRY_BUDGET, `${id}: ${s.spots} spots measured in all`);
      if (s.maxLead === BUDGET_LEAD) hitLead++;
      assert.ok(out.figures.length + out.overflow === leads + subs);
    }
    // the budget is what stops a crowd's refused leads: one that is refused has used it up (without it, a scan is 700 spots)
    if (id !== 'open' && id !== 'wide') assert.ok(hitLead > 0, `${id}: no lead ever used up its budget in 40-at-one-station scenes`);
  });
}

test('the sessions considered are capped: the first MAX_SESSIONS and at most MAX_AGENTS agents each, so the per-poll work is bounded', () => {
  const many = Array.from({ length: 5000 }, (_, i) => sess('s' + i, 'p' + i, 'think', { agents: Array.from({ length: 3 }, () => ['read']) }));
  const capped = capSessions(many);
  assert.equal(capped.length, MAX_SESSIONS);
  assert.equal(capped[0].session_id, 's0');
  assert.equal(capSessions(many.slice(0, 5)).length, 5);
  assert.deepEqual(capSessions(null), []);
  const huge = sess('h', 'p', 'think', { agents: [] });
  huge.agents = Array.from({ length: 10000 }, (_, i) => ({ id: 'a' + i, type: 'general', activity: 'read', detail: '', waiting: false, since: i }));
  const list = figuresOf(capSessions([huge]), track(undefined, [huge]));
  assert.ok(list.length <= 1 + MAX_AGENTS, `${list.length} figures from one session`);
  const t0 = process.hrtime.bigint();
  const book = track(undefined, capSessions(many));
  const all = figuresOf(capSessions(many), book);
  const out = place(all, 'floors');
  const ms = Number(process.hrtime.bigint() - t0) / 1e6;
  assert.ok(all.length <= MAX_SESSIONS * (1 + MAX_AGENTS));
  assert.ok(out.figures.length + out.overflow === all.length);
  assert.ok(ms < 60, `the whole poll path took ${ms.toFixed(1)} ms`);
});
