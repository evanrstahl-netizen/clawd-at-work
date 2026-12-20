# tools/office_art: the rooms of the office styles

`rooms.py` draws the three rooms of the office styles Wide, Two floors and Open plan; `python3 tools/office_art/build.py` writes
them to `package/contents/images/office-wide.svg`, `office-floors.svg` and `office-open.svg`. The Classic style is the original
room (`office.svg`, from `docs/reference/Office.dc.html` through `tools/extract_office_svg.py`). The rules the drawings follow
are in `docs/INTERNALS.md` ("The office drawing"); how the widget uses them is "The office: styles, figures and placement"
there.

| File | What it is |
|---|---|
| `svgkit.py` | `Svg` (rects and polygons in paint order on the 4 px grid), and `Original`, which parses the shipped `office.svg` |
| `pieces.py` | the catalog of the shipped room's furniture: paint-order index ranges into `office.svg` (door, whiteboard, bookshelf, desks, terminal, window, rug, table, coffee machine, couch ...) |
| `furniture.py` | the room shell (back wall, floor bands, perspective lines, side walls, lamps) and generators in the shipped room's drawing conventions: bookcase, desk and bench, board, console, terminal, rug, window ribbon |
| `rooms.py` | `Room` (the picture, its windows' openings and its lamps' boxes) and `build_wide()`, `build_floors()`, `build_open()` |
| `validate.py` | the drawing rules as checks: whole cells on the grid, nothing outside the picture, only the room's planes as polygons, no gradient, filter or transform |
| `build.py` | writes the pictures (`--out DIR`), `--check` (exit 1 if a file differs or a room fails the checks), `--metadata` (sizes, windows, lamps as JSON) |

Changing a room: edit `rooms.py` or `furniture.py`, run `build.py`, and update the same room's entry in
`package/contents/code/styles.mjs` (its size, windows, lamps, and the zones where Clawds stand). `tests/test_office_art.py` fails
when the pictures are out of date or the two disagree, and `tests/styles.test.mjs` and `tests/qml/tst_layout.qml` hold the
zones and labels to the room. Then look at the result: `python3 tools/make_screenshots.py styles`.

History: the generators started as a design spike (three mock layouts the owner chose from, with the figures drawn by a throw-away
harness). Every Clawd in the pictures of the docs is now the widget's own `ClawdSprite` placed by `place()`, so the harness is gone.
