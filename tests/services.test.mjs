// Tests for package/contents/code/services.mjs: the Services rows (built from whatever services.json lists), the GPU line,
// the poll plan, the clawd-service command lines and what a result means (done, ask first, or an error), and the New session
// menu. The texts are the ones the popup shows; the data shapes are what `bin/clawd-status services` prints. The services
// in these tests are invented: nothing in services.mjs knows one by name.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  MAX_SERVICES,
  listOf,
  statusText,
  serviceRows,
  gpuLine,
  pollPlan,
  serviceCommand,
  interpretResult,
  confirmStillValid,
  timeoutMessage,
  SERVICE_TIMEOUT_MS,
  profilesCommand,
  parseProfiles,
  newSessionCommand,
} from '../package/contents/code/services.mjs';

// one entry of `clawd-status services`
const svc = (id, extra = {}) => ({
  id, name: id.charAt(0).toUpperCase() + id.slice(1) + ' server', running: false, unit: null, busy: null, busy_known: false,
  has_busy: false, status: '', can_start: true, can_stop: true, url: null, ...extra,
});
const render = (extra = {}) => svc('render', { name: 'Render server', running: true, unit: 'render-1.service', has_busy: true, busy: 0, busy_known: true, url: 'http://127.0.0.1:8000', ...extra });
const model = (extra = {}) => svc('model', { name: 'Model server', ...extra });
const docs = (extra = {}) => svc('docs', { name: 'Docs preview', running: true, status: '2 pages changed', can_start: false, can_stop: false, url: 'http://127.0.0.1:8001', ...extra });
const doc = (...list) => ({ services: list.length ? list : [render(), model(), docs()], gpu: { power_w: 412, mem_gb: 18.2, temp_c: 64 } });
const NAMES = { render: 'Render server', model: 'Model server', docs: 'Docs preview' };

// ---- the status texts ----

test('status: Running with nothing else to say, and Stopped', () => {
  assert.equal(statusText(svc('a', { running: true })), 'Running');
  assert.equal(statusText(svc('a')), 'Stopped');
  assert.equal(statusText(null), 'Stopped');
  assert.equal(statusText({}), 'Stopped');
});

test('status: the count of a service with a busy command: jobs, one job, idle', () => {
  const up = (extra) => statusText(render(extra));
  assert.equal(up({ busy: 3 }), 'Running · 3 jobs');
  assert.equal(up({ busy: 1 }), 'Running · 1 job');
  assert.equal(up({ busy: 0 }), 'Running · idle');
});

test('status: an unreadable count is never shown as idle', () => {
  assert.equal(statusText(render({ busy: null, busy_known: false })), 'Running · queue unknown');
  assert.equal(statusText(render({ busy: 0, busy_known: false })), 'Running · queue unknown');
  // a service without a busy command has nothing to be unknown
  assert.equal(statusText(render({ has_busy: false, busy: null, busy_known: false })), 'Running');
});

test('status: the status line follows, alone or after the count', () => {
  assert.equal(statusText(svc('a', { running: true, status: '2 pages changed' })), 'Running · 2 pages changed');
  assert.equal(statusText(render({ busy: 3, status: '2 pages changed' })), 'Running · 3 jobs · 2 pages changed');
  assert.equal(statusText(render({ busy_known: false, busy: null, status: 'warming up' })), 'Running · queue unknown · warming up');
  assert.equal(statusText(svc('a', { running: true, status: '   ' })), 'Running');
  assert.equal(statusText(svc('a', { running: true, status: 42 })), 'Running');
});

test('status: a stopped service says Stopped whatever else the document holds', () => {
  assert.equal(statusText(render({ running: false, busy: 3, status: 'x' })), 'Stopped');
});

test('status: text from a status command is returned as it is (the QML shows it as plain text)', () => {
  assert.equal(statusText(svc('a', { running: true, status: '<b>bold</b> & <script>x</script>' })), 'Running · <b>bold</b> & <script>x</script>');
});

// ---- custom words: labels, and a status line that replaces the count ----

test('labels: the words Running and Stopped can be replaced in a row', () => {
  const dash = (extra) => svc('dash', { running: true, label_running: 'Dashboard up', label_stopped: 'Dashboard down', ...extra });
  assert.equal(statusText(dash()), 'Dashboard up');
  assert.equal(statusText(dash({ running: false })), 'Dashboard down');
  assert.equal(statusText(dash({ status: '2 decisions' })), 'Dashboard up · 2 decisions');
  assert.equal(statusText(dash({ has_busy: true, busy: 3, busy_known: true, status: 'x' })), 'Dashboard up · 3 jobs · x');
  assert.equal(statusText(dash({ has_busy: true, busy: null, busy_known: false })), 'Dashboard up · queue unknown');
});

test('labels: missing, empty or odd labels leave the defaults', () => {
  for (const [up, down] of [[undefined, undefined], ['', ''], ['   ', '  '], [null, null], [7, 7], [[], {}]]) {
    assert.equal(statusText(svc('a', { running: true, label_running: up, label_stopped: down })), 'Running');
    assert.equal(statusText(svc('a', { label_running: up, label_stopped: down })), 'Stopped');
  }
  assert.equal(statusText(svc('a', { running: true, label_running: 'Up' })), 'Up');
  assert.equal(statusText(svc('a', { label_stopped: 'Down' })), 'Down');
  assert.equal(statusText(svc('a', { label_running: 'Up' })), 'Stopped');      // only the word that was given is replaced
});

test('labels: a label is plain text, whatever it holds', () => {
  assert.equal(statusText(svc('a', { running: true, label_running: '<b>Up</b>' })), '<b>Up</b>');
});

test('status_replaces_busy: the status line takes the count\'s place, and the count is shown again when there is no line', () => {
  const both = (extra) => render({ busy: 3, status: 'rendering 1, 2 queued', ...extra });
  assert.equal(statusText(both()), 'Running · 3 jobs · rendering 1, 2 queued');                                  // the default
  assert.equal(statusText(both({ status_replaces_busy: true })), 'Running · rendering 1, 2 queued');
  assert.equal(statusText(both({ status_replaces_busy: true, status: '' })), 'Running · 3 jobs');                 // nothing to replace it with
  assert.equal(statusText(both({ status_replaces_busy: true, status: '  ' })), 'Running · 3 jobs');
  assert.equal(statusText(both({ status_replaces_busy: true, busy: null, busy_known: false })), 'Running · rendering 1, 2 queued');
  assert.equal(statusText(both({ status_replaces_busy: true, busy: null, busy_known: false, status: '' })), 'Running · queue unknown');
  assert.equal(statusText(both({ status_replaces_busy: 'yes' })), 'Running · 3 jobs · rendering 1, 2 queued');   // only a real true counts
  assert.equal(statusText(both({ running: false, status_replaces_busy: true })), 'Stopped');
});

test('rows: Open follows can_open, and a document without it falls back to the url', () => {
  const labels = (row) => row.buttons.map((b) => b.label);
  assert.deepEqual(labels(serviceRows(doc(render({ url: null, can_open: true })))[0]), ['Open', 'Stop']);    // an address command
  assert.deepEqual(labels(serviceRows(doc(render({ url: null, can_open: false })))[0]), ['Stop']);
  assert.deepEqual(labels(serviceRows(doc(render({ url: 'http://127.0.0.1:1', can_open: false })))[0]), ['Stop']);
  assert.deepEqual(labels(serviceRows(doc(render({ url: 'http://127.0.0.1:1' })))[0]), ['Open', 'Stop']);   // no can_open at all
  assert.deepEqual(labels(serviceRows(doc(render({ url: null })))[0]), ['Stop']);
  assert.deepEqual(labels(serviceRows(doc(render({ running: false, unit: null, can_open: true })))[0]), ['Start']);   // only while it runs
});

test('rows: the labels reach the row, and its dot follows the state', () => {
  const rows = serviceRows(doc(docs({ label_running: 'Dashboard up', label_stopped: 'Dashboard down' }), docs({ id: 'off', running: false, label_stopped: 'Dashboard down' })));
  assert.deepEqual(rows.map((r) => r.status), ['Dashboard up · 2 pages changed', 'Dashboard down']);
});

// ---- the rows ----

test('rows: one per service, in the order of the document, with their ids and names', () => {
  const rows = serviceRows(doc(model(), render(), docs()));
  assert.deepEqual(rows.map((r) => [r.key, r.name]), [['model', 'Model server'], ['render', 'Render server'], ['docs', 'Docs preview']]);
});

test('rows: buttons by state', () => {
  const labels = (row) => row.buttons.map((b) => b.label + ':' + b.action);
  const [r, m, d] = serviceRows(doc());
  assert.deepEqual(labels(r), ['Open:open', 'Stop:stop']);       // running, with a url and a unit
  assert.deepEqual(labels(m), ['Start:start']);                 // stopped, something to start
  assert.deepEqual(labels(d), ['Open:open']);                   // a dashboard: no start and no unit, only Open
  const stopped = serviceRows(doc(render({ running: false, unit: null })))[0];
  assert.deepEqual(labels(stopped), ['Start:start']);           // Open only while it runs
  const noUrl = serviceRows(doc(render({ url: null })))[0];
  assert.deepEqual(labels(noUrl), ['Stop:stop']);
  const nothing = serviceRows(doc(svc('x', { can_start: false, can_stop: false })))[0];
  assert.deepEqual(labels(nothing), []);
  const noStart = serviceRows(doc(svc('x', { can_start: false })))[0];
  assert.deepEqual(labels(noStart), []);                        // stopped and nothing to start it with
  const unitOnly = serviceRows(doc(svc('x', { running: true, can_start: false })))[0];
  assert.deepEqual(labels(unitOnly), ['Stop:stop']);
});

test('rows: the dot is green while running, grey while stopped', () => {
  const [r, m] = serviceRows(doc());
  assert.equal(r.dot, '#27ae60');
  assert.equal(m.dot, '#a1a9b1');
});

test('rows: every status comes from statusText', () => {
  const rows = serviceRows(doc());
  assert.deepEqual(rows.map((r) => r.status), ['Running · idle', 'Stopped', 'Running · 2 pages changed']);
});

test('rows: no document and nothing known before means no rows (the popup then shows no Services section)', () => {
  assert.deepEqual(serviceRows(null), []);
  assert.deepEqual(serviceRows(undefined), []);
  assert.deepEqual(serviceRows({}), []);
  assert.deepEqual(serviceRows({ services: [] }), []);
  assert.deepEqual(serviceRows({ services: 3 }), []);
  assert.deepEqual(serviceRows(doc(), null).length, 3);
});

test('rows: after a failed poll the services seen before show as unreadable, without buttons', () => {
  const rows = serviceRows(null, doc());
  assert.deepEqual(rows.map((r) => [r.key, r.name, r.status, r.buttons.length]), [
    ['render', 'Render server', "Can't read the service state", 0],
    ['model', 'Model server', "Can't read the service state", 0],
    ['docs', 'Docs preview', "Can't read the service state", 0],
  ]);
  assert.ok(rows.every((r) => r.dot === '#a1a9b1'));
});

test('rows: entries that are not services, invalid or repeated ids, and more than eight are left out', () => {
  const list = [render(), 3, null, 'x', { id: 7 }, { id: 'Bad Id' }, { id: 'a/b' }, { id: '' }, { id: 'a'.repeat(33) }, render({ name: 'again' }),
    ...Array.from({ length: 9 }, (_, n) => svc('svc-' + n))];
  const rows = serviceRows({ services: list });
  assert.equal(rows.length, MAX_SERVICES);
  assert.deepEqual(rows.map((r) => r.key), ['render', ...Array.from({ length: 7 }, (_, n) => 'svc-' + n)]);
  assert.equal(rows[0].name, 'Render server');
  assert.equal(listOf({ services: list }).length, 8);
});

test('rows: a name that is missing shows the id', () => {
  assert.equal(serviceRows({ services: [{ id: 'a-b', running: false, can_start: true }] })[0].name, 'a-b');
  assert.equal(serviceRows({ services: [{ id: 'a-b', name: '', running: false }] })[0].name, 'a-b');
});

// ---- the GPU line ----

test('gpuLine: watts, GB with one decimal, whole degrees', () => {
  assert.equal(gpuLine({ power_w: 412, mem_gb: 18.2, temp_c: 64 }), '412 W · 18.2 GB · 64 °C');
});

test('gpuLine: rounds a fractional temperature and watts, and pads GB to one decimal', () => {
  assert.equal(gpuLine({ power_w: 109.4, mem_gb: 14, temp_c: 55.39 }), '109 W · 14.0 GB · 55 °C');
  assert.equal(gpuLine({ power_w: 109.6, mem_gb: 14.06, temp_c: 55.5 }), '110 W · 14.1 GB · 56 °C');
  assert.equal(gpuLine({ power_w: 0, mem_gb: 0, temp_c: 0 }), '0 W · 0.0 GB · 0 °C');
});

test('gpuLine: nothing for a missing or malformed reading', () => {
  assert.equal(gpuLine(null), '');
  assert.equal(gpuLine(undefined), '');
  assert.equal(gpuLine({}), '');
  assert.equal(gpuLine({ power_w: 412, mem_gb: 18.2 }), '');
  assert.equal(gpuLine({ power_w: '412', mem_gb: 18.2, temp_c: 64 }), '');
  assert.equal(gpuLine({ power_w: NaN, mem_gb: 18.2, temp_c: 64 }), '');
  assert.equal(gpuLine({ power_w: 412, mem_gb: -1, temp_c: 64 }), '');
  assert.equal(gpuLine({ power_w: 412, mem_gb: 18.2, temp_c: Infinity }), '');
});

// ---- polling ----

test('pollPlan: open = 5 s with the GPU; closed = 30 s without; quiet = 60 s without, open or closed', () => {
  assert.deepEqual(pollPlan(true, false), { intervalMs: 5000, gpu: true });
  assert.deepEqual(pollPlan(false, false), { intervalMs: 30000, gpu: false });
  assert.deepEqual(pollPlan(true, true), { intervalMs: 60000, gpu: false });
  assert.deepEqual(pollPlan(false, true), { intervalMs: 60000, gpu: false });
});

// ---- polling ----

test('pollPlan: open = 5 s with the GPU; closed = 30 s without; quiet = 60 s without, open or closed', () => {
  assert.deepEqual(pollPlan(true, false), { intervalMs: 5000, gpu: true });
  assert.deepEqual(pollPlan(false, false), { intervalMs: 30000, gpu: false });
  assert.deepEqual(pollPlan(true, true), { intervalMs: 60000, gpu: false });
  assert.deepEqual(pollPlan(false, true), { intervalMs: 60000, gpu: false });
});

// ---- the commands ----

const BIN = '/opt/clawd/bin';

test('serviceCommand: the script by absolute path, every word quoted, --force only when asked', () => {
  assert.equal(serviceCommand(BIN, 'stop', 'render', false), `'${BIN}/clawd-service' 'stop' 'render'`);
  assert.equal(serviceCommand(BIN, 'stop', 'render', true), `'${BIN}/clawd-service' 'stop' 'render' '--force'`);
  assert.equal(serviceCommand(BIN, 'open', 'docs', false), `'${BIN}/clawd-service' 'open' 'docs'`);
});

test('serviceCommand: a folder with a space or a quote stays one word; unknown words are refused', () => {
  assert.equal(serviceCommand("/tmp/it's here/bin", 'start', 'model', false), `'/tmp/it'\\''s here/bin/clawd-service' 'start' 'model'`);
  assert.throws(() => serviceCommand(BIN, 'restart', 'render', false));
  for (const bad of ['render; rm -rf ~', '', 'Render', 'a b', 'a/b', '../x', '-x', 'a.b', '$(x)', 'x'.repeat(33), '-a', 'é', 'a\nb', undefined, null, 7]) {
    assert.throws(() => serviceCommand(BIN, 'stop', bad, false), undefined, JSON.stringify(bad));
  }
});

test('serviceCommand: an id that is not in the last list is refused too', () => {
  assert.equal(serviceCommand(BIN, 'stop', 'render', false, ['render', 'model']), `'${BIN}/clawd-service' 'stop' 'render'`);
  assert.throws(() => serviceCommand(BIN, 'stop', 'docs', false, ['render', 'model']));
  assert.throws(() => serviceCommand(BIN, 'stop', 'render', false, []));
});

// ---- what a result means ----

test('interpretResult: exit 0 is done', () => {
  assert.deepEqual(interpretResult('open', 'docs', false, { exitCode: 0, stdout: '', stderr: '' }, NAMES), { type: 'ok' });
});

test('interpretResult: stop with n jobs queued asks first, with the name, its text and buttons', () => {
  const r = interpretResult('stop', 'render', false, { exitCode: 4, stdout: 'busy 3\n', stderr: '' }, NAMES);
  assert.deepEqual(r, {
    type: 'confirm', text: 'Render server has 3 jobs queued. Stop it anyway?', confirmLabel: 'Stop', facts: { busy: 3 },
  });
});

test('interpretResult: one queued job reads "1 job", not "1 jobs"', () => {
  const r = interpretResult('stop', 'render', false, { exitCode: 4, stdout: 'busy 1\n', stderr: '' }, NAMES);
  assert.equal(r.text, 'Render server has 1 job queued. Stop it anyway?');
});

test('interpretResult: an unreadable queue asks first', () => {
  const r = interpretResult('stop', 'render', false, { exitCode: 4, stdout: 'busy unknown\n', stderr: '' }, NAMES);
  assert.deepEqual(r, {
    type: 'confirm', text: "Render server's queue can't be read. Stop it anyway?", confirmLabel: 'Stop', facts: { busy: 'unknown' },
  });
});

test('interpretResult: starting a service while one it must not run beside is running asks first', () => {
  const r = interpretResult('start', 'model', false, { exitCode: 4, stdout: 'running render\n', stderr: '' }, NAMES);
  assert.deepEqual(r, {
    type: 'confirm', text: 'Render server is running. Start Model server anyway?', confirmLabel: 'Start', facts: { running: 'render' },
  });
});

test('interpretResult: the start question can give the reason, taken from the service being started', () => {
  const reasons = { model: 'both want the same GPU' };
  const r = interpretResult('start', 'model', false, { exitCode: 4, stdout: 'running render\n', stderr: '' }, NAMES, reasons);
  assert.deepEqual(r, {
    type: 'confirm', text: 'Render server is running and both want the same GPU. Start Model server anyway?', confirmLabel: 'Start',
    facts: { running: 'render' },
  });
  for (const none of [undefined, {}, { model: '' }, { model: '   ' }, { render: 'wrong service' }, { model: 7 }]) {
    const q = interpretResult('start', 'model', false, { exitCode: 4, stdout: 'running render\n', stderr: '' }, NAMES, none);
    assert.equal(q.text, 'Render server is running. Start Model server anyway?', JSON.stringify(none));
  }
  // the reason is about starting; the stop questions do not change
  const stop = interpretResult('stop', 'render', false, { exitCode: 4, stdout: 'busy 3\n', stderr: '' }, NAMES, { render: 'x', model: 'y' });
  assert.equal(stop.text, 'Render server has 3 jobs queued. Stop it anyway?');
});

test('interpretResult: a reason is plain text', () => {
  const r = interpretResult('start', 'model', false, { exitCode: 4, stdout: 'running render\n', stderr: '' }, NAMES, { model: '<b>x</b> & y' });
  assert.equal(r.text, 'Render server is running and <b>x</b> & y. Start Model server anyway?');
});

test('interpretResult: a name that is not known is the id', () => {
  const r = interpretResult('stop', 'render', false, { exitCode: 4, stdout: 'busy 2\n', stderr: '' });
  assert.equal(r.text, 'render has 2 jobs queued. Stop it anyway?');
  const s = interpretResult('start', 'model', false, { exitCode: 4, stdout: 'running other-one\n', stderr: '' }, { model: 'Model server' });
  assert.equal(s.text, 'other-one is running. Start Model server anyway?');
});

test('interpretResult: only the first stdout line counts, and carriage returns and spaces are ignored', () => {
  const r = interpretResult('stop', 'render', false, { exitCode: 4, stdout: '\n  busy 2 \r\nnoise', stderr: '' }, NAMES);
  assert.equal(r.type, 'confirm');
  assert.equal(r.text, 'Render server has 2 jobs queued. Stop it anyway?');
});

test('interpretResult: an exit-4 line that does not fit the action is an error, not a question', () => {
  for (const [action, target, out] of [
    ['stop', 'render', 'running model'],
    ['start', 'model', 'busy 3'],
    ['open', 'render', 'busy 3'],
    ['open', 'render', 'running model'],
    ['stop', 'render', 'busy'],
    ['stop', 'render', 'busy -1'],
    ['stop', 'render', 'busy 3 jobs'],
    ['stop', 'render', ''],
    ['start', 'model', 'running'],
    ['start', 'model', 'running Render'],
    ['start', 'model', 'running a b'],
    ['start', 'model', 'running model'],          // a service never asks about itself
    ['start', 'model', 'running ' + 'x'.repeat(33)],
    ['start', 'model', 'running -x'],
  ]) {
    const r = interpretResult(action, target, false, { exitCode: 4, stdout: out + '\n', stderr: '' }, NAMES);
    assert.equal(r.type, 'error', `${action} ${target} "${out}"`);
  }
});

test('interpretResult: a rerun with --force that still asks is an error (no loop)', () => {
  assert.equal(interpretResult('stop', 'render', true, { exitCode: 4, stdout: 'busy 3\n', stderr: '' }, NAMES).type, 'error');
  assert.equal(interpretResult('start', 'model', true, { exitCode: 4, stdout: 'running render\n', stderr: '' }, NAMES).type, 'error');
});

test('interpretResult: any other failure shows the first stderr line, named after the service', () => {
  const r = interpretResult('start', 'render', false, { exitCode: 3, stdout: '', stderr: '\nalready running\nmore\n' }, NAMES);
  assert.deepEqual(r, { type: 'error', message: 'Render server: already running' });
  const l = interpretResult('open', 'docs', false, { exitCode: 3, stdout: '', stderr: 'no address configured, edit ~/.config/clawd-panel/services.json\n' }, NAMES);
  assert.equal(l.message, 'Docs preview: no address configured, edit ~/.config/clawd-panel/services.json');
});

test('interpretResult: a failure with no message still says which command and the exit code', () => {
  const r = interpretResult('stop', 'model', false, { exitCode: 7, stdout: '', stderr: '' }, NAMES);
  assert.deepEqual(r, { type: 'error', message: 'Model server: stop failed (exit 7)' });
});

test('interpretResult: a stderr line is cut to one reasonable length', () => {
  const r = interpretResult('open', 'render', false, { exitCode: 3, stdout: '', stderr: 'x'.repeat(500) }, NAMES);
  assert.ok(r.message.length <= 200, String(r.message.length));
});

// What the popup is asking, as interpretResult returns it
const askStop = (n) => ({ action: 'stop', target: 'render', facts: { busy: n } });
const askStart = { action: 'start', target: 'model', facts: { running: 'render' } };

test('confirmStillValid: a Stop question lasts while the service runs', () => {
  const stop = askStop(3);
  assert.equal(confirmStillValid(stop, doc(render({ busy: 3 }), model())), true);
  assert.equal(confirmStillValid(stop, doc(render({ running: false, unit: null, busy: 3 }), model())), false);
  assert.equal(confirmStillValid(stop, doc(model())), false);   // no longer in the list
});

test('confirmStillValid: a Start question lasts while the other service runs and this one does not', () => {
  assert.equal(confirmStillValid(askStart, doc()), true);
  assert.equal(confirmStillValid(askStart, doc(render({ running: false, unit: null }), model())), false);
  assert.equal(confirmStillValid(askStart, doc(render(), model({ running: true }))), false);
  assert.equal(confirmStillValid(askStart, doc(model())), false);                  // the other one vanished
  assert.equal(confirmStillValid(askStart, doc(render())), false);                 // this one vanished
});

test('confirmStillValid: "n jobs queued" holds only while the count is still n and readable', () => {
  const q = (n, extra = {}) => doc(render({ busy: n, ...extra }), model());
  assert.equal(confirmStillValid(askStop(3), q(3)), true);
  assert.equal(confirmStillValid(askStop(3), q(2)), false);      // fewer
  assert.equal(confirmStillValid(askStop(3), q(0)), false);      // empty: Stop would no longer ask
  assert.equal(confirmStillValid(askStop(3), q(4)), false);      // more
  assert.equal(confirmStillValid(askStop(3), q(3, { busy_known: false })), false);   // no longer readable
  assert.equal(confirmStillValid(askStop(1), q(1)), true);
});

test('confirmStillValid: "the queue can\'t be read" holds only while it still cannot be read', () => {
  const unreadable = doc(render({ busy: null, busy_known: false }), model());
  const readable = doc(render({ busy: 0 }), model());
  assert.equal(confirmStillValid(askStop('unknown'), unreadable), true);
  assert.equal(confirmStillValid(askStop('unknown'), readable), false);
  assert.equal(confirmStillValid(askStop('unknown'), doc(render({ running: false, unit: null, busy_known: false }), model())), false);
});

test('confirmStillValid: no question, an unknown one, one without its facts, or an unreadable document is not valid', () => {
  assert.equal(confirmStillValid(null, doc()), false);
  assert.equal(confirmStillValid(askStop(3), null), false);
  assert.equal(confirmStillValid(askStop(3), {}), false);
  assert.equal(confirmStillValid(askStop(3), { services: 3 }), false);
  assert.equal(confirmStillValid({ action: 'open', target: 'render', facts: {} }, doc()), false);
  assert.equal(confirmStillValid({ action: 'stop', target: 'render' }, doc()), false);
  assert.equal(confirmStillValid({ action: 'stop', target: 'render', facts: {} }, doc()), false);
  assert.equal(confirmStillValid({ action: 'start', target: 'model' }, doc()), false);
  assert.equal(confirmStillValid({ action: 'start', target: 'model', facts: { running: 'nobody' } }, doc()), false);
});

// ---- the watchdog's message ----

test('timeoutMessage: one line naming the service and how long it waited', () => {
  assert.equal(timeoutMessage('Render server', 150000), 'Render server: no answer after 150 s');
  assert.equal(timeoutMessage('Model server', 90000), 'Model server: no answer after 90 s');
  assert.equal(timeoutMessage('Docs preview', 1500), 'Docs preview: no answer after 1.5 s');
  // the text follows the bound the watchdog really uses
  assert.equal(timeoutMessage('Render server', SERVICE_TIMEOUT_MS), 'Render server: no answer after ' + SERVICE_TIMEOUT_MS / 1000 + ' s');
});

test('SERVICE_TIMEOUT_MS: longer than the slowest path of bin/clawd-service, so the watchdog never cuts a command short', () => {
  // `stop` reads the service state (timeout -k <kill> <seconds> clawd-status services) and then runs
  // `timeout -k <kill> <seconds> systemctl --user stop`; each timeout can last seconds + kill grace
  const script = readFileSync(new URL('../bin/clawd-service', import.meta.url), 'utf8');
  const bound = (needle) => {
    const line = script.split('\n').find((l) => l.includes(needle) && /timeout -k \d+ \d+/.test(l));
    assert.ok(line, 'no timeout line for ' + needle);
    const m = /timeout -k (\d+) (\d+)/.exec(line);
    return (Number(m[1]) + Number(m[2])) * 1000;
  };
  const slowestStop = bound('"$status_bin" services') + bound('systemctl --user stop');
  assert.ok(slowestStop >= 120000, 'the script changed: ' + slowestStop);
  assert.ok(SERVICE_TIMEOUT_MS > slowestStop, SERVICE_TIMEOUT_MS + ' must exceed ' + slowestStop);
});

test('the status script fits in the 20 s that clawd-service gives it: the units, the commands side by side, the GPU', () => {
  const status = readFileSync(new URL('../bin/clawd-status', import.meta.url), 'utf8');
  const kill = (seconds) => (Number(seconds) + 1) * 1000;
  const units = kill(/probe (\d+) systemctl --user list-units/.exec(status)[1]);
  const commands = kill(/CLAWD_COMMAND_TIMEOUT:-(\d+)/.exec(status)[1]);       // all the commands run at the same time
  const gpu = kill(/probe (\d+) nvidia-smi/.exec(status)[1]);
  const script = readFileSync(new URL('../bin/clawd-service', import.meta.url), 'utf8');
  const given = Number(/timeout -k \d+ (\d+) "\$status_bin" services/.exec(script)[1]) * 1000;
  assert.ok(units + commands + gpu < given, `${units} + ${commands} + ${gpu} must be under ${given}`);
});

// ---- New session ----

test('profilesCommand: the helper by absolute path, quoted', () => {
  assert.equal(profilesCommand(BIN), `'${BIN}/clawd-new-session' 'list'`);
});

test('parseProfiles: names and menu labels, in order, without blanks or duplicates', () => {
  const out = 'Claude · Home\nClaude · docs-site\n\n  Claude · docs-site · Work  \nClaude · Home\r\n';
  assert.deepEqual(parseProfiles(out), [
    { name: 'Claude · Home', label: 'Home' },
    { name: 'Claude · docs-site', label: 'docs-site' },
    { name: 'Claude · docs-site · Work', label: 'docs-site · Work' },
  ]);
});

test('parseProfiles: a name without the Claude prefix keeps itself as its label; empty output is an empty list', () => {
  assert.deepEqual(parseProfiles('Other\n'), [{ name: 'Other', label: 'Other' }]);
  assert.deepEqual(parseProfiles(''), []);
  assert.deepEqual(parseProfiles(undefined), []);
});

test('newSessionCommand: the helper, the word open and the name as one quoted word', () => {
  assert.equal(newSessionCommand(BIN, 'Claude · Home'), `'${BIN}/clawd-new-session' 'open' 'Claude · Home'`);
  assert.equal(newSessionCommand(BIN, "it's"), `'${BIN}/clawd-new-session' 'open' 'it'\\''s'`);
  assert.equal(newSessionCommand(BIN, '$(touch x)'), `'${BIN}/clawd-new-session' 'open' '$(touch x)'`);
});
