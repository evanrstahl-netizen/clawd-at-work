// Written by tools/extract_office_svg.py from docs/reference/Office.dc.html; do not edit.
// The window's sky, as grid rectangles (1 unit = UNIT px), in drawing order. A value that is a string
// not starting with '#' names a field of sky() in office.mjs: fill and opacity (orb, bld, dayOp, ...),
// and for the sun or moon x and y (orbX, orbY). Office.qml paints `parts` over office.svg and
// `mullions` over them.
.pragma library

var UNIT = 4;
var opening = {x: 173, y: 9, w: 20, h: 22};

var parts = [
  {x: 173, y: 9, w: 20, h: 22, fill: "sky"},
  {x: 173, y: 21, w: 20, h: 10, fill: "sky2"},
  {x: 175, y: 12, w: 6, h: 2, fill: "#fcfcfc", opacity: "dayOp"},
  {x: 177, y: 11, w: 3, h: 1, fill: "#fcfcfc", opacity: "dayOp"},
  {x: "orbX", y: "orbY", w: 4, h: 4, fill: "orb"},
  {x: 188, y: 12, w: 2, h: 2, fill: "sky", opacity: "nightOp"},
  {x: 176, y: 13, w: 1, h: 1, fill: "#fcfcfc", opacity: "nightOp"},
  {x: 181, y: 17, w: 1, h: 1, fill: "#fcfcfc", opacity: "nightOp"},
  {x: 178, y: 21, w: 1, h: 1, fill: "#fcfcfc", opacity: "nightOp"},
  {x: 191, y: 20, w: 1, h: 1, fill: "#fcfcfc", opacity: "nightOp"},
  {x: 173, y: 26, w: 4, h: 5, fill: "bld"},
  {x: 178, y: 23, w: 3, h: 8, fill: "bld"},
  {x: 182, y: 27, w: 5, h: 4, fill: "bld"},
  {x: 188, y: 25, w: 4, h: 6, fill: "bld"},
  {x: 179, y: 25, w: 1, h: 1, fill: "#ffe08a", opacity: "litOp"},
  {x: 189, y: 27, w: 1, h: 1, fill: "#ffe08a", opacity: "litOp"},
  {x: 174, y: 28, w: 1, h: 1, fill: "#ffe08a", opacity: "litOp"},
];

var mullions = [
  {x: 182, y: 9, w: 1, h: 22, fill: "#8a939d"},
  {x: 173, y: 19, w: 20, h: 1, fill: "#8a939d"},
];
