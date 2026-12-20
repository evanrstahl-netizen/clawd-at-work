"""The office rooms of the styles Wide, Two floors and Open plan (tools/office_art): the pictures in package/contents/images are what
build.py draws, they follow the drawing rules (whole cells on the 4 px grid, no gradients, only the room's planes as polygons), the
shipped room is reproduced by the generator's shell and pieces, and what styles.mjs says about each room (size, windows, lamps) is
what the drawing has."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "tools" / "office_art"
IMAGES = ROOT / "package" / "contents" / "images"
STYLES_MJS = ROOT / "package" / "contents" / "code" / "styles.mjs"
sys.path.insert(0, str(ART))

import build        # noqa: E402
import rooms        # noqa: E402
import validate     # noqa: E402


def styles_json():
    """package/contents/code/styles.mjs as JSON, through node (skipped when node is missing)."""
    node = shutil.which("node")
    if node is None:
        raise unittest.SkipTest("node is not installed")
    script = "import('%s').then(m => console.log(JSON.stringify(m.STYLES)))" % STYLES_MJS.as_posix()
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


class RoomFilesTests(unittest.TestCase):
    def test_the_pictures_in_the_package_are_what_build_py_draws(self):
        self.assertEqual(build.main.__name__, "main")
        for name, (text, room, problems) in build.build().items():
            self.assertEqual(problems, [], name)
            self.assertEqual((IMAGES / name).read_text(encoding="utf-8"), text, "%s is out of date: run tools/office_art/build.py" % name)

    def test_building_is_deterministic(self):
        first = {n: t for n, (t, _, _) in build.build().items()}
        second = {n: t for n, (t, _, _) in build.build().items()}
        self.assertEqual(first, second)

    def test_build_writes_the_same_bytes_to_another_folder_and_check_agrees(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, str(ART / "build.py"), "--out", tmp], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            for name in ("office-open.svg", "office-wide.svg", "office-floors.svg"):
                self.assertEqual((Path(tmp) / name).read_bytes(), (IMAGES / name).read_bytes(), name)
            r = subprocess.run([sys.executable, str(ART / "build.py"), "--check"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            (Path(tmp) / "office-open.svg").write_text("<svg/>")
            r = subprocess.run([sys.executable, str(ART / "build.py"), "--check", "--out", tmp], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)

    def test_every_style_has_its_picture_with_the_size_of_the_style(self):
        styles = styles_json()
        for key, style in styles.items():
            path = IMAGES / style["room"]
            self.assertTrue(path.exists(), style["room"])
            head = path.read_text(encoding="utf-8").split("\n", 1)[0]
            self.assertIn('width="%d" height="%d"' % (style["width"], style["height"]), head, key)
            self.assertIn('viewBox="0 0 %d %d"' % (style["width"] // 4, style["height"] // 4), head, key)


class RoomDrawingRulesTests(unittest.TestCase):
    def test_every_room_follows_the_drawing_rules(self):
        for key, room in rooms.build_all().items():
            text = room.svg.to_string()
            self.assertEqual(validate.validate_svg(text, room.svg.w, room.svg.h), [], key)
            self.assertNotIn("Gradient", text)
            # only the room's own planes are polygons
            self.assertLess(text.count("<polygon"), 140, key)

    def test_the_validator_catches_what_it_is_for(self):
        def problems(body, w=8, h=8, attrs='shape-rendering="crispEdges"'):
            svg = '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" %s>%s</svg>' % (w * 4, h * 4, w, h, attrs, body)
            return validate.validate_svg(svg, w, h)

        good = '<rect x="0" y="0" width="8" height="8" fill="#202326" />'
        self.assertEqual(problems(good), [])
        self.assertTrue(problems('<defs><linearGradient id="g"/></defs>' + good))
        self.assertTrue(problems('<rect x="0.5" y="0" width="8" height="8" fill="#202326" />'))          # off the grid
        self.assertTrue(problems('<rect x="0" y="0" width="9" height="8" fill="#202326" />'))            # outside the picture
        self.assertTrue(problems('<rect x="0" y="0" width="8" height="8" fill="red" />'))                # a named colour
        self.assertTrue(problems('<rect x="0" y="0" width="8" height="8" fill="#202326" opacity="2" />'))
        self.assertTrue(problems('<rect x="0" y="0" width="8" height="8" fill="#202326" transform="rotate(5)" />'))
        self.assertTrue(problems('<rect x="0" y="0" width="8" height="8" fill="#202326" rx="2" />'))
        self.assertTrue(problems('<polygon points="0,0 8,0 8,8" fill="#123456" />' + good))              # a polygon that is no plane
        self.assertEqual(problems('<polygon points="0,0 8,0 8,8" fill="#22262d" />' + good), [])         # a side wall is one
        self.assertTrue(problems('<polygon points="0,0.55 8,0 8,8" fill="#22262d" />' + good))          # off the tenth of a cell
        self.assertTrue(problems(good, attrs=""))                                                         # crispEdges is missing
        self.assertTrue(problems('<circle cx="1" cy="1" r="1" fill="#202326" />' + good))
        self.assertTrue(validate.validate_svg("<svg", 8, 8))
        self.assertTrue(validate.validate_svg('<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 8 8" shape-rendering="crispEdges">' + good + '</svg>', 8, 9))   # not the size of the room


class RoomMetadataTests(unittest.TestCase):
    def test_what_styles_mjs_says_about_a_room_is_what_the_drawing_has(self):
        styles = styles_json()
        meta = build.metadata()
        self.assertEqual(sorted(meta), ["floors", "open", "wide"])
        for key, drawn in meta.items():
            style = styles[key]
            self.assertEqual((style["width"], style["height"]), (drawn["width"], drawn["height"]), key)
            self.assertEqual(style["room"], build.file_name(key))
            self.assertEqual(sorted(style["windows"], key=lambda w: (w["y"], w["x"])), sorted(drawn["windows"], key=lambda w: (w["y"], w["x"])), key)
            self.assertEqual(sorted(style["lamps"], key=lambda l: (l["y0"], l["x0"])), sorted(drawn["lamps"], key=lambda l: (l["y0"], l["x0"])), key)

    def test_the_classic_style_is_the_shipped_picture_and_window(self):
        classic = styles_json()["classic"]
        self.assertEqual(classic["room"], "office.svg")
        self.assertEqual((classic["width"], classic["height"]), (820, 400))
        head = (IMAGES / "office.svg").read_text(encoding="utf-8").split("\n", 1)[0]
        self.assertIn('width="820" height="400"', head)
        self.assertEqual(classic["windows"], [{"kind": "tall", "x": 692, "y": 36, "w": 80, "h": 88}])
        self.assertEqual([(l["x0"], l["x1"]) for l in classic["lamps"]], [(208, 220), (352, 364), (552, 564), (672, 684)])

    def test_the_wide_room_starts_with_the_shipped_room(self):
        """The left 820 px of Wide are the shipped room: the same furniture at the same places."""
        wide = rooms.build_wide().svg.els
        shipped = rooms.Room("x", 205, 100)
        shipped.shell(0, 205, 102.5, lamps=(53, 89, 139, 169))
        rooms.shipped_room(shipped.svg)
        self.assertEqual([e.svg() for e in wide[:len(shipped.svg.els)]], [e.svg() for e in shipped.svg.els])


@unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert is not installed")
class ShippedRoomTests(unittest.TestCase):
    def test_the_generator_redraws_the_shipped_room_pixel_for_pixel(self):
        try:
            from PIL import Image, ImageChops
        except ImportError:
            self.skipTest("Pillow is not installed")
        room = rooms.Room("classic", 205, 100)
        room.shell(0, 205, 102.5, lamps=(53, 89, 139, 169))
        rooms.shipped_room(room.svg)
        with tempfile.TemporaryDirectory() as tmp:
            mine = Path(tmp, "mine.svg")
            room.svg.save(mine)
            subprocess.run(["rsvg-convert", str(mine), "-o", str(Path(tmp, "mine.png"))], check=True)
            subprocess.run(["rsvg-convert", str(IMAGES / "office.svg"), "-o", str(Path(tmp, "shipped.png"))], check=True)
            diff = ImageChops.difference(Image.open(Path(tmp, "mine.png")).convert("RGB"), Image.open(Path(tmp, "shipped.png")).convert("RGB")).getbbox()
        self.assertIsNone(diff, "the generator no longer reproduces package/contents/images/office.svg: differs in %s" % (diff,))


if __name__ == "__main__":
    unittest.main()
