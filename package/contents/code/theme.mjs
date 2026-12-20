// The values the popup's QML files share: colours, type sizes, corner radii, control sizes and gaps. They are here, once,
// and the QML reads them (`import "../code/theme.mjs" as Theme`, then `Theme.colors.card`), so a change reaches every
// file. Plain ECMAScript only: this file is imported from QML (Qt 6 V4 engine) and from `node --test`.
//
// A QML singleton would do the same job, but it needs a qmldir next to the QML files and it was not tried inside
// plasmashell; an imported module is how the rest of the widget's logic (format.mjs, office.mjs) is already loaded.

export const colors = {
  // surfaces
  card: '#202326',           // the popup
  cardBorder: '#3a3f44',     // 1 px lines: the card, the buttons, the divider, the menu
  scene: '#1b1e21',          // behind the office drawing
  control: '#292c30',        // a button
  controlHover: '#32363b',
  controlPressed: '#3a3f44',
  rowHover: '#262a2e',       // a session row under the pointer
  rowSelected: '#2d3136',    // the open row
  errorFill: '#3b2326',      // the error strip
  warningFill: '#33291c',    // the confirmation bar

  // text: three levels
  text: '#fcfcfc',           // names, titles, button labels
  textSecondary: '#c8ced4',  // detail lines, status lines, the header summary
  textMuted: '#a1a9b1',      // ages, the section heading, the GPU label, empty states

  // the accent: the filled button, the focus ring
  accent: '#3daee9',
  accentPressed: '#2f8fc2',
  onAccent: '#0b1116',

  // the state of a session (and of a service: running is drawn like `done`, stopped like `idle`)
  waiting: '#f67400',
  error: '#ff6b6b',
  working: '#3daee9',
  done: '#27ae60',
  ready: '#a1a9b1',
  idle: '#a1a9b1',

  // the office
  clawd: '#D97757',
  tag: '#121417',            // a Clawd's name tag
  tagSelected: '#1d6fa5',
  stationLabel: '#d3d8dd',
  stationLabelShadow: '#121417',
  otherAccount: '#c8ced4',   // the scarf and label of an account that is not in accounts.json
};

// Pixel sizes. The scale: 11 (labels in the office), 12 (captions), 13 (secondary text, button labels), 14 (names and body
// text), 18 (the title).
export const fonts = {
  title: 18,
  name: 14,
  body: 14,
  secondary: 13,
  caption: 12,
  label: 11,
};

export const radii = {
  card: 10,       // the popup
  panel: 8,       // rows, the menu, the corners of the office
  control: 6,     // buttons, bars, menu entries
  tag: 4,         // a Clawd's name tag
};

export const sizes = {
  control: 32,    // every button
  row: 44,        // a session row, a service row, a menu entry
  dot: 10,        // the state dot
  focusRing: 2,   // width of the keyboard focus ring, and how far outside its control it is drawn
  card: 852,      // the popup's width
  scene: 820,     // the office's width (the card minus 16 px of padding on each side)
  timeline: 8,    // the height of a session's timeline strip, drawn on whole pixels
  timelineMin: 3, // the narrowest a segment of that strip is drawn, so a short wait is still seen
  recentRow: 32,  // a row of the Recently finished list (a control's height: they are one line of text)
  recentRows: 4,  // how many of them show before the list scrolls
  // the columns of a session row and of a Recently finished row, which share the first three (the dot, then these)
  colProject: 150,
  colAccount: 70,
  colState: 72,   // a session row's state and age
  colTotal: 90,   // a Recently finished row's "25 m in all"
  colEnded: 130,  // and its "ended 2 h 5 m ago"
};

// The session accents: the second cue, after the scarf (the account), that ties a lead and its subagents together. Each
// session gets a letter (A, B, C ...) when the widget first sees it; the letter picks the accent (the seventh session
// wears the first accent again, with its own letter). They are chosen to stay clear of the two default scarf colours
// (gold, blue), of Clawd's orange and of the state colours, and bright enough for the dark chip text and for the name
// tag's dark ground (tests/theme.test.mjs measures both).
export const accents = ['#ff6fb1', '#4de3a8', '#b48cff', '#c8ef4a', '#35d0e0', '#f4f4f4'];

// The office's numbers that are not a picture's geometry (that is code/styles.mjs).
export const office = {
  crowdThreshold: 14,   // above this many figures in the scene a subagent's tag is its chip alone (the name is in its tooltip)
  walkMs: 1400,         // a Clawd's walk from one place to another
  leaveMs: 1700,        // how long a finished subagent is given to reach the door (walkMs and a little more) before it is taken out of the scene
  agentLines: 8,        // how many agent lines an opened session row shows before it says "and N more"
  agentLine: 22,        // the height of one agent line
};

// How long the pointer rests on something before its tooltip shows (milliseconds)
export const delays = {
  tooltip: 400,
  segment: 200,   // a segment of a timeline strip: there are many next to each other, so it follows the pointer quickly
};

export const gaps = {
  small: 2,       // between the lines of one entry, between rows
  medium: 8,      // between buttons
  large: 12,      // between the parts of a row, between the blocks of the popup, a row's side padding
  card: 16,       // the card's padding
};
