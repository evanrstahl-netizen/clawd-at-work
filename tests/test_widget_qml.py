"""Runs the widget's QtTest files (tests/qml/tst_*.qml) headless, on the real QML of package/contents.

A temp folder gets a copy of package/contents/{ui,code,images}, a paths.js that points `binDir` at a copy of
tests/fakebin_widget (fake clawd-status, clawd-service and clawd-new-session), and an empty `fake/` folder where the
fakes keep their canned answers and their call log. The tests run under qmltestrunner with the offscreen platform, so
nothing is drawn on the desktop, and no real service, Konsole or clawd script is ever started. Skipped when
qmltestrunner or the plasma5support QML module is not installed.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QMLTESTRUNNER = "/usr/lib/qt6/bin/qmltestrunner"   # the Qt 6 one; /usr/bin/qmltestrunner may be another version
PLASMA5SUPPORT = Path("/usr/lib/qt6/qml/org/kde/plasma/plasma5support")

# What counts as a problem in qmltestrunner's output even when the run exits 0 (Qt prints binding errors, binding loops and
# swallowed exceptions as plain lines and carries on). A line is flagged when it mentions the staged package, the
# widget's own "clawdpanel:" warnings (Backend's callback guard), any console output from QML ("qml: "), a QtTest
# QWARN/QCRITICAL/QFATAL, or one of Qt's error phrases. The only exceptions are the locale notice (the run sets
# LC_ALL, so it should not appear at all), QtTest's own result lines, and Qt's "QProcess: Destroyed while process ... is
# still running" for one of the fake scripts or for the shell that runs a history poll (it is what the service and history
# watchdogs' disconnect of a command that never answered prints, and what the end of a run prints for a poll still in flight).
PROBLEM = re.compile(
    r"Error:|TypeError|ReferenceError|SyntaxError|Warning|Binding loop|Unable to assign|Cannot assign|is not a function"
    r"|clawdpanel:|(?:^|\s)qml: |\bQ(?:WARN|CRITICAL|FATAL)\b|FAIL!"
)
ALLOWED = (
    re.compile(r"^Detected locale "),
    re.compile(r"^Qt depends on a UTF-8 locale"),
    re.compile(r"^If this causes problems, reconfigure your locale"),
    re.compile(r"^for more information\.$"),
    re.compile(r"^(PASS|SKIP|XFAIL|XPASS|BPASS|BFAIL) +: "),
    re.compile(r"^(Config|Totals): "),
    re.compile(r"^\*{9} (Start|Finished) testing of "),
    re.compile(r'QProcess: Destroyed while process \("[^"]*/fakebin/clawd-[a-z-]+"\) is still running\.$'),
    # the same for a history poll, which the engine starts through the shell (the `#<n>` that ends its command line makes it one)
    re.compile(r'QProcess: Destroyed while process \("/bin/sh"\) is still running\.$'),
)


TOTALS = re.compile(r"^Totals: (\d+) passed, (\d+) failed, (\d+) skipped", re.MULTILINE)


def totals(output):
    """(passed, failed, skipped) from QtTest's Totals line, summed over the lines there are, or None when there is none.
    A test that skips itself (a missing module, a failed `skip()`) leaves the run green, so the run checks the count."""
    found = TOTALS.findall(output)
    if not found:
        return None
    return tuple(sum(int(row[i]) for row in found) for i in range(3))


def problem_lines(output, pkg_path):
    """The lines of qmltestrunner's output that the widget's tests must not produce."""
    pkg_path = str(pkg_path)
    found = []
    for line in output.splitlines():
        if any(a.search(line) for a in ALLOWED):
            continue
        if pkg_path in line or PROBLEM.search(line):
            found.append(line)
    return found


SERVICES = {
    "services": [
        {"id": "render", "name": "Render server", "running": True, "unit": "render-1.service", "busy": 3, "busy_known": True,
         "has_busy": True, "status": "", "can_start": True, "can_stop": True, "url": "http://127.0.0.1:8000"},
        {"id": "model", "name": "Model server", "running": False, "unit": None, "busy": None, "busy_known": False,
         "has_busy": False, "status": "", "can_start": True, "can_stop": True, "url": None},
        {"id": "docs", "name": "Docs preview", "running": True, "unit": None, "busy": None, "busy_known": False,
         "has_busy": False, "status": "2 pages changed", "can_start": False, "can_stop": False, "url": "http://127.0.0.1:8001"},
    ],
    "gpu": {"power_w": 412, "mem_gb": 18.2, "temp_c": 64.4},
}


@unittest.skipUnless(Path(QMLTESTRUNNER).exists() and PLASMA5SUPPORT.exists(), "qmltestrunner or plasma5support is missing")
class WidgetQmlTests(unittest.TestCase):
    def test_qml_suites(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            pkg = tmp / "pkg" / "contents"
            pkg.mkdir(parents=True)
            for sub in ("ui", "code", "images"):
                shutil.copytree(ROOT / "package" / "contents" / sub, pkg / sub, ignore=shutil.ignore_patterns("paths.js"))
            fakebin = tmp / "fakebin"
            shutil.copytree(ROOT / "tests" / "fakebin_widget", fakebin)
            (pkg / "code" / "paths.js").write_text(
                f'.pragma library\n\nvar binDir = {json.dumps(str(fakebin))};\n', encoding="utf-8")
            fake = tmp / "fake"
            fake.mkdir()
            (fake / "services.json").write_text(json.dumps(SERVICES), encoding="utf-8")
            tst = tmp / "tst"
            shutil.copytree(ROOT / "tests" / "qml", tst)
            env = {
                "HOME": str(tmp / "home"),
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "XDG_RUNTIME_DIR": str(tmp / "run"),
                "QT_QPA_PLATFORM": "offscreen",
                "QT_FORCE_STDERR_LOGGING": "1",
                "LC_ALL": "C.UTF-8",
                "FAKE_WIDGET_DIR": str(fake),
                "CLAWD_STATE_DIR": str(tmp / "state"),
                "CLAWD_CONFIG_DIR": str(tmp / "config"),
            }
            (tmp / "home").mkdir()
            (tmp / "run").mkdir(mode=0o700)
            r = subprocess.run(
                [QMLTESTRUNNER, "-input", str(tst)],
                env=env, capture_output=True, text=True, timeout=240,
            )
            output = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, output[-6000:])
            counts = totals(output)
            self.assertIsNotNone(counts, "no Totals line in the output:\n" + output[-3000:])
            self.assertEqual(counts[2], 0, f"{counts[2]} QML test(s) were skipped:\n" + output[-6000:])
            self.assertEqual(counts[1], 0, output[-6000:])
            self.assertGreater(counts[0], 0)
            self.assertEqual(problem_lines(output, pkg), [], "the widget's QML printed a problem:\n" + output[-6000:])


PKG = "/tmp/tmpabc123/pkg/contents"


class ProblemGuardTests(unittest.TestCase):
    """The guard above must flag what Qt really prints for a broken widget (these lines were captured from a scratch
    qmltestrunner run that exited 0), and must not flag a clean run."""

    def flagged(self, line):
        return problem_lines(line, PKG) == [line]

    def test_flags_a_binding_assignment_error(self):
        self.assertTrue(self.flagged(f"file://{PKG}/ui/W.qml:7: Error: Cannot assign QString to int"))
        self.assertTrue(self.flagged(f"file://{PKG}/ui/W.qml:4:5: Unable to assign QString to int"))

    def test_flags_a_binding_loop(self):
        self.assertTrue(self.flagged(f'file://{PKG}/ui/W.qml:6:24: QML Rectangle: Binding loop detected for property "width"'))
        self.assertTrue(self.flagged('QML Rectangle: Binding loop detected for property "width"'))   # even with no path

    def test_flags_a_swallowed_callback_exception(self):
        self.assertTrue(self.flagged("QWARN  : qmltestrunner::W::test_cb() qml: clawdpanel: a command callback failed: Error: boom"))
        self.assertTrue(self.flagged("qml: clawdpanel: a command callback failed: TypeError: x is not a function"))

    def test_flags_console_output_from_qml_and_qt_warnings_without_a_path(self):
        self.assertTrue(self.flagged("qml: something printed"))
        self.assertTrue(self.flagged("QDEBUG : qmltestrunner::W::test_x() qml: hello"))
        self.assertTrue(self.flagged("QWARN  : qmltestrunner::W::test_x() some warning"))
        self.assertTrue(self.flagged("ReferenceError: foo is not defined"))
        self.assertTrue(self.flagged("FAIL!  : qmltestrunner::W::test_x() 'x' returned FALSE. ()"))

    def test_flags_any_line_that_names_the_package(self):
        self.assertTrue(self.flagged(f"something odd about {PKG}/code/services.mjs"))

    def test_the_fake_scripts_being_killed_by_the_watchdog_is_expected_but_other_processes_are_not(self):
        fake = 'QProcess: Destroyed while process ("/tmp/tmpabc123/fakebin/clawd-service") is still running.'
        self.assertEqual(problem_lines("QWARN  : qmltestrunner::Services::test_x() " + fake, PKG), [])
        self.assertEqual(problem_lines(fake, PKG), [])
        other = 'QWARN  : qmltestrunner::Services::test_x() QProcess: Destroyed while process ("/usr/bin/konsole") is still running.'
        self.assertEqual(problem_lines(other, PKG), [other])
        shell = 'QWARN  : qmltestrunner::History::test_x() QProcess: Destroyed while process ("/bin/sh") is still running.'
        self.assertEqual(problem_lines(shell, PKG), [])           # a history poll that was given up on
        elsewhere = 'QWARN  : qmltestrunner::History::test_x() QProcess: Destroyed while process ("/usr/bin/sh") is still running.'
        self.assertEqual(problem_lines(elsewhere, PKG), [elsewhere])

    def test_the_totals_line_is_read_and_a_skip_is_counted(self):
        run = "Totals: 40 passed, 0 failed, 0 skipped, 0 blacklisted, 21000ms"
        self.assertEqual(totals("PASS   : x\n" + run + "\n"), (40, 0, 0))
        self.assertEqual(totals("Totals: 39 passed, 0 failed, 1 skipped, 0 blacklisted, 9ms"), (39, 0, 1))
        self.assertEqual(totals("Totals: 3 passed, 2 failed, 0 skipped, 0 blacklisted, 9ms"), (3, 2, 0))
        # more than one file or run: summed
        self.assertEqual(totals(run + "\nTotals: 2 passed, 0 failed, 1 skipped, 0 blacklisted, 5ms"), (42, 0, 1))
        # a skipped test's own line is not the total, and a missing line is no answer
        self.assertIsNone(totals("SKIP   : qmltestrunner::W::test_x() reason\n"))
        self.assertIsNone(totals(""))

    def test_a_clean_run_is_not_flagged(self):
        clean = "\n".join([
            "********* Start testing of qmltestrunner *********",
            "Config: Using QtTest library 6.12.1, Qt 6.12.1 (x86_64-little_endian-lp64 shared (dynamic) release build; by GCC 14.2.0), linux unknown",
            "PASS   : qmltestrunner::Services::initTestCase()",
            "PASS   : qmltestrunner::Services::test_a_failed_open_goes_to_the_error_strip()",
            "PASS   : qmltestrunner::Services::cleanupTestCase()",
            "Totals: 24 passed, 0 failed, 0 skipped, 0 blacklisted, 10313ms",
            "********* Finished testing of qmltestrunner *********",
            'Detected locale "C" with character encoding "ANSI_X3.4-1968", which is not UTF-8.',
            'Qt depends on a UTF-8 locale, and has switched to "C.UTF-8" instead.',
            "If this causes problems, reconfigure your locale. See the locale(1) manual",
            "for more information.",
            'QProcess: Destroyed while process ("/tmp/tmpabc123/fakebin/clawd-status") is still running.',
            "",
        ])
        self.assertEqual(problem_lines(clean, PKG), [])


if __name__ == "__main__":
    unittest.main()
