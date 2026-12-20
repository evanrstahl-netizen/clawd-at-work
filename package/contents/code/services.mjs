// Pure logic of the popup's Services section, GPU line and New session menu, kept out of the
// QML so it can be tested with `node --test`. Plain ECMAScript; imported from QML's V4 engine.
//
// The data comes from `bin/clawd-status services [--gpu]`:
//   {services: [{id, name, running, unit, busy, busy_known, has_busy, status, can_start, can_stop, can_open, url,
//                 label_running, label_stopped, start_reason, status_replaces_busy}, ...],
//    gpu: {power_w, mem_gb, temp_c} | null}
// The services are the ones the user lists in services.json, in that order (at most MAX_SERVICES); nothing here knows one by
// name. `busy` is the number of jobs running or queued when the service's busy command printed one; `has_busy` says whether
// it has such a command, and `busy_known` false then means it gave no answer, so the row says "queue unknown" and never "idle".
// `status` is one line of untrusted text from the service's status command (the QML shows it as plain text). The labels, the
// start reason and the flag come from the entry's `labels`, `ask_before_start_reason` and `status_replaces_busy_text`; `can_open`
// says there is an address (`url`) or a command that gives one.
import { shellQuote, firstLine } from './format.mjs';
import { colors } from './theme.mjs';

const GREEN = colors.done;   // running (the `done` colour)
const GREY = colors.idle;    // stopped, unknown

export const MAX_SERVICES = 8;
const ID_RE = /^[a-z0-9][a-z0-9-]{0,31}$/;
const ACTIONS = ['open', 'start', 'stop'];

const UNREADABLE = "Can't read the service state";

function count(value) {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? Math.floor(value) : 0;
}

function plural(n, one, many) {
  return n + ' ' + (n === 1 ? one : many);
}

function validId(id) {
  return typeof id === 'string' && ID_RE.test(id);
}

// The entries of a `clawd-status services` document that this widget can show: an object with a valid id, once each, the
// first MAX_SERVICES of them, in order. (The script says the same; a document from anywhere else is not trusted.)
export function listOf(doc) {
  const out = [];
  const seen = {};
  const list = doc && typeof doc === 'object' && Array.isArray(doc.services) ? doc.services : [];
  for (let i = 0; i < list.length && out.length < MAX_SERVICES; i++) {
    const s = list[i];
    if (!s || typeof s !== 'object' || !validId(s.id) || seen[s.id]) continue;
    seen[s.id] = true;
    out.push(s);
  }
  return out;
}

function nameOf(s) {
  return typeof s.name === 'string' && s.name.length > 0 ? s.name : s.id;
}

function plainLine(value) {
  return typeof value === 'string' && value.trim() !== '' ? value : '';
}

// "Running", "Running · 3 jobs", "Running · idle", "Running · queue unknown", "Running · <the status line>", both together
// ("Running · 3 jobs · 2 pages changed") or "Stopped". The words Running and Stopped can be replaced by the entry's own
// (`label_running`, `label_stopped`: "Dashboard up", "Dashboard down"). With `status_replaces_busy` the status line takes the
// count's place ("Running · <status line>"); a service that gave no line shows its count after all.
export function statusText(s) {
  const word = (value, fallback) => plainLine(value) || fallback;
  if (!s || s.running !== true) return word(s && s.label_stopped, 'Stopped');
  const parts = [word(s.label_running, 'Running')];
  const line = plainLine(s.status);
  if (s.has_busy === true && !(s.status_replaces_busy === true && line !== '')) {
    if (s.busy_known !== true) parts.push('queue unknown');
    else if (count(s.busy) === 0) parts.push('idle');
    else parts.push(plural(count(s.busy), 'job', 'jobs'));
  }
  if (line !== '') parts.push(s.status);
  return parts.join(' · ');
}

function button(label, action) {
  return { label, action };
}

// The rows, one per service, in the document's order: {key (the id), name, status, dot, buttons}. Open is offered while the
// service runs and has an address (`can_open`, or for an older document a `url`), Stop while it runs and has a unit pattern, Start while it is stopped and has something to
// start. `doc` is the parsed `clawd-status services` output, or null when there is none; `known` is the services of the last
// good document: when the document is missing but `known` is not, every known service shows as unreadable with no buttons (a
// button on a guess could stop the wrong thing); with neither there are no rows, and the popup shows no Services section.
export function serviceRows(doc, known = null) {
  if (doc && typeof doc === 'object' && Array.isArray(doc.services)) {
    return listOf(doc).map((s) => {
      const up = s.running === true;
      const buttons = [];
      const addressed = s.can_open === true || (s.can_open === undefined && typeof s.url === 'string' && s.url !== '');
      if (up && addressed) buttons.push(button('Open', 'open'));
      if (up && s.can_stop === true) buttons.push(button('Stop', 'stop'));
      else if (!up && s.can_start === true) buttons.push(button('Start', 'start'));
      return { key: s.id, name: nameOf(s), status: statusText(s), dot: up ? GREEN : GREY, buttons };
    });
  }
  return listOf(known).map((s) => ({ key: s.id, name: nameOf(s), status: UNREADABLE, dot: GREY, buttons: [] }));
}

function wholeNumber(x) {
  return typeof x === 'number' && Number.isFinite(x) && x >= 0;
}

// "412 W · 18.2 GB · 64 °C": watts and degrees whole (the temperature can be fractional), GB to one decimal.
// '' for a missing or malformed reading, so the header shows nothing rather than a wrong number.
export function gpuLine(gpu) {
  if (!gpu || typeof gpu !== 'object') return '';
  if (!wholeNumber(gpu.power_w) || !wholeNumber(gpu.mem_gb) || !wholeNumber(gpu.temp_c)) return '';
  return Math.round(gpu.power_w) + ' W · ' + gpu.mem_gb.toFixed(1) + ' GB · ' + Math.round(gpu.temp_c) + ' °C';
}

// How often to ask `clawd-status services`, and whether to ask for the GPU: every 5 s with the GPU
// while the popup is open, every 30 s without it while closed, every 60 s without it in quiet mode, open or not.
export function pollPlan(popupOpen, quiet) {
  if (quiet) return { intervalMs: 60000, gpu: false };
  if (popupOpen) return { intervalMs: 5000, gpu: true };
  return { intervalMs: 30000, gpu: false };
}

// `clawd-service <action> <id> [--force]` as one /bin/sh command. Every word is quoted; an action this widget does not know is
// refused here, before anything is run, and so is an id that is not [a-z0-9-]+ or (when `known`, the ids of the last good
// poll, is given) not in the list.
export function serviceCommand(binDir, action, target, force, known) {
  if (!ACTIONS.includes(action)) throw new Error('unknown action: ' + action);
  if (!validId(target) || (Array.isArray(known) && !known.includes(target))) throw new Error('unknown service: ' + target);
  let cmd = shellQuote(binDir + '/clawd-service') + ' ' + shellQuote(action) + ' ' + shellQuote(target);
  if (force) cmd += ' ' + shellQuote('--force');
  return cmd;
}

function clip(text, max = 160) {
  return text.length > max ? text.slice(0, max - 1) + '…' : text;
}

// What a finished `clawd-service` run means for the widget:
//   {type: 'ok'}                                   exit 0
//   {type: 'confirm', text, confirmLabel, facts}   exit 4 with a line this action can get: ask, then rerun with --force.
//                                                  `facts` is what the question says, for confirmStillValid:
//                                                  {busy: n | 'unknown'} or {running: <the other service's id>}
//   {type: 'error', message}                       anything else: one line for the popup's error strip
// `names` maps an id to the name shown for it, `reasons` an id to the reason the service gives for asking before it is started
// ("both want the same GPU"); `forced` is true for the rerun with --force, which must not ask again.
export function interpretResult(action, target, forced, result, names = {}, reasons = {}) {
  const code = Number(result.exitCode);
  if (code === 0) return { type: 'ok' };
  const nameFor = (id) => (names && typeof names[id] === 'string' && names[id] !== '' ? names[id] : String(id));
  const name = nameFor(target);
  if (code === 4) {
    const line = firstLine(result.stdout);
    if (!forced) {
      if (action === 'stop') {
        const m = /^busy ([0-9]+)$/.exec(line);
        if (m) {
          const n = parseInt(m[1], 10);
          return {
            type: 'confirm',
            text: name + ' has ' + plural(n, 'job', 'jobs') + ' queued. Stop it anyway?',
            confirmLabel: 'Stop',
            facts: { busy: n },
          };
        }
        if (line === 'busy unknown') {
          return {
            type: 'confirm',
            text: name + "'s queue can't be read. Stop it anyway?",
            confirmLabel: 'Stop',
            facts: { busy: 'unknown' },
          };
        }
      }
      if (action === 'start') {
        const m = /^running ([a-z0-9][a-z0-9-]{0,31})$/.exec(line);
        if (m && m[1] !== target) {
          const given = reasons && reasons[target];
          const reason = typeof given === 'string' && given.trim() !== '' ? given : '';
          return {
            type: 'confirm',
            text: nameFor(m[1]) + ' is running' + (reason ? ' and ' + reason : '') + '. Start ' + name + ' anyway?',
            confirmLabel: 'Start',
            facts: { running: m[1] },
          };
        }
      }
    }
    return { type: 'error', message: name + ': ' + (forced ? 'still asks for confirmation' : 'unexpected answer') + (line ? ' (' + clip(line, 60) + ')' : '') };
  }
  const first = firstLine(result.stderr);
  return { type: 'error', message: name + ': ' + (first ? clip(first) : action + ' failed (exit ' + code + ')') };
}

// Whether a question that is open on screen is still true of the services' state; the popup drops it when it is not, so
// no one confirms a Stop or a Start that no longer means what the text says (the user clicks again and gets the current
// question, or none). The facts are the ones interpretResult put in the question:
//   {busy: n}          "<Name> has n jobs queued": the service runs, its count is readable and still n
//   {busy: 'unknown'}  "<Name>'s queue can't be read": the service runs and its count is still unreadable
//   {running: id}      "<Other> is running. Start <Name> anyway?": <Other> runs and <Name> does not
// A question without facts, or for an action this widget never asks about, is not valid.
export function confirmStillValid(confirm, doc) {
  if (!confirm || !confirm.facts || !doc || typeof doc !== 'object') return false;
  const byId = {};
  listOf(doc).forEach((s) => { byId[s.id] = s; });
  const mine = byId[confirm.target];
  if (!mine) return false;
  if (confirm.action === 'stop') {
    if (mine.running !== true) return false;
    if (confirm.facts.busy === 'unknown') return mine.busy_known !== true;
    if (typeof confirm.facts.busy !== 'number') return false;
    return mine.busy_known === true && count(mine.busy) === confirm.facts.busy;
  }
  if (confirm.action === 'start') {
    const other = byId[confirm.facts.running];
    return !!other && other.running === true && mine.running !== true;
  }
  return false;
}

// How long the popup waits for a clawd-service command before it gives up on it (the watchdog). It must outlast the
// script's own bounds, or the watchdog would kill a command that is still doing its job: `stop` reads the service state
// (`timeout -k 1 20`, so up to 21 s) and then runs `timeout -k 5 100 systemctl --user stop` (up to 105 s), 126 s in all.
// 150 s leaves a margin; the test reads the script and fails if its bounds ever grow past this.
export const SERVICE_TIMEOUT_MS = 150000;

// The error-strip line when a clawd-service command has not answered within `ms` (the watchdog gave up on it); `name` is the
// service's name as the row shows it.
export function timeoutMessage(name, ms) {
  const seconds = Math.round(Number(ms) / 100) / 10;
  return String(name) + ': no answer after ' + seconds + ' s';
}

// ---- New session ----

const PROFILE_PREFIX = 'Claude · ';

// The helper that lists the installed `Claude · …` Konsole profiles, one name per line.
export function profilesCommand(binDir) {
  return shellQuote(binDir + '/clawd-new-session') + ' ' + shellQuote('list');
}

// The helper's output as the menu's entries: the full name (what Konsole is given) and a label without the prefix.
export function parseProfiles(stdout) {
  const seen = {};
  const out = [];
  const lines = String(stdout === undefined || stdout === null ? '' : stdout).split('\n');
  for (let i = 0; i < lines.length; i++) {
    const name = lines[i].trim();
    if (!name || seen[name]) continue;
    seen[name] = true;
    out.push({ name, label: name.startsWith(PROFILE_PREFIX) ? name.slice(PROFILE_PREFIX.length) : name });
  }
  return out;
}

// A new Konsole tab with that profile (the helper checks the name against the installed files).
export function newSessionCommand(binDir, name) {
  return shellQuote(binDir + '/clawd-new-session') + ' ' + shellQuote('open') + ' ' + shellQuote(name);
}
