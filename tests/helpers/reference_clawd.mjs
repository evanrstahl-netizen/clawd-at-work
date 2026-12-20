// Test helper: runs the reference sprite's own logic so the golden tests compare
// sprite.mjs with what docs/reference/Clawd.dc.html really draws, not with
// cell lists copied by hand.
//
// The reference is a design-tool component (class Component extends DCLogic)
// inside <script type="text/x-dc" data-dc-script>. We read that block at test
// time, evaluate it with a stub DCLogic base class, a fake window.matchMedia
// and no-op timers, run componentDidMount() the way the tool would, then set
// state.t and call renderVals().
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const REFERENCE = fileURLToPath(new URL('../../docs/reference/Clawd.dc.html', import.meta.url));

let cachedComponent = null;

function loadComponent() {
  if (cachedComponent) return cachedComponent;
  const html = readFileSync(REFERENCE, 'utf8');
  const m = html.match(/<script type="text\/x-dc"[^>]*>([\s\S]*?)<\/script>/);
  if (!m) throw new Error('no <script type="text/x-dc"> block in ' + REFERENCE);
  const source = m[1];
  // The DC runtime's base class: props and state are plain objects here.
  const factory = new Function(
    'DCLogic', 'window', 'setInterval', 'clearInterval',
    source + '\n;return Component;'
  );
  class DCLogic {
    constructor() { this.props = {}; this.state = {}; }
    setState(s) { Object.assign(this.state, s); }
    forceUpdate() {}
  }
  cachedComponent = { factory, DCLogic };
  return cachedComponent;
}

// One reference instance: pose, scarf colour and reduced-motion on or off.
export function referenceInstance(pose, still, scarf) {
  const { factory, DCLogic } = loadComponent();
  const fakeWindow = {
    matchMedia: () => ({ matches: !!still, addEventListener() {}, removeEventListener() {} }),
  };
  const Component = factory(DCLogic, fakeWindow, () => 1, () => {});
  const c = new Component();
  c.props = { pose, px: 10, scarf };
  c.componentDidMount();
  return c;
}

// 'M3 5h1v1h-1zM4 5h1v1h-1z' -> [[3, 5], [4, 5]]; the empty path 'M0 0' -> [].
export function cellsOfPath(d) {
  const cells = [];
  const re = /M(-?\d+) (-?\d+)h1v1h-1z/g;
  let m;
  while ((m = re.exec(d)) !== null) cells.push([Number(m[1]), Number(m[2])]);
  if (cells.length === 0 && d !== 'M0 0') throw new Error('unparsable path: ' + d);
  return cells;
}

// What the reference draws for (pose, t, still), as cell lists in the same order
// it emits them. body, eye and scarfRow are already shifted by the reference's
// ox/oy (the path data carries the shift); accent is absolute.
export function referenceFrame(pose, t, still, scarf = '#ffe08a') {
  const c = referenceInstance(pose, still, scarf);
  c.state = { t };
  const v = c.renderVals();
  return {
    body: cellsOfPath(v.dBody),
    eye: cellsOfPath(v.dEye),
    accent: cellsOfPath(v.dAccent),
    scarfRow: cellsOfPath(v.dScarf),
    accentColor: v.accent,
  };
}
