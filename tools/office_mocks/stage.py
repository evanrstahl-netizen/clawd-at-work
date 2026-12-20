"""stage: a temporary copy of the widget's QML + the mock harness, and a runner for one scene (offscreen Qt Quick)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PACKAGE = ROOT / "package" / "contents"
QML = next((c for c in ("/usr/lib/qt6/bin/qml", "/usr/lib64/qt6/bin/qml", "/usr/lib/qt6/bin/qml6") if os.access(c, os.X_OK)), shutil.which("qml6") or "qml")


class Stage:
    def __init__(self, work):
        self.root = Path(work)
        self.out = self.root / "out"
        for n in ("out", "images", "scenes", "home", "run"):
            (self.root / n).mkdir(parents=True, exist_ok=True)
        (self.root / "run").chmod(0o700)
        contents = self.root / "pkg" / "contents"
        contents.mkdir(parents=True, exist_ok=True)
        for sub in ("ui", "code", "images"):
            if not (contents / sub).exists():
                shutil.copytree(PACKAGE / sub, contents / sub, ignore=shutil.ignore_patterns("paths.js"))
        if (self.root / "qml").exists():
            shutil.rmtree(self.root / "qml")
        shutil.copytree(HERE / "qml", self.root / "qml")

    def env(self):
        return {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.root / "home"),
            "XDG_RUNTIME_DIR": str(self.root / "run"),
            "QT_QPA_PLATFORM": "offscreen",
            "QT_QUICK_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic",
            "QT_FORCE_STDERR_LOGGING": "1",
            "LC_ALL": "C.UTF-8",
        }

    def configure(self, **values):
        values = {"out": str(self.out), **values}
        lines = [".pragma library", ""] + [f"var {k} = {json.dumps(v)};" for k, v in values.items()]
        (self.root / "qml" / "config.js").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def run_qml(self, qml_file="Mock.qml", timeout=300):
        r = subprocess.run([QML, str(self.root / "qml" / qml_file)], env=self.env(), capture_output=True, text=True, timeout=timeout)
        lines = (r.stdout + r.stderr).splitlines()
        noise = re.compile(r"^(Detected locale|Qt depends on a UTF-8|If this causes problems|for more information)")
        bad = [ln for ln in lines if re.search(r"Warning|Error|error|capture:|Unable to assign|Binding loop|ReferenceError|TypeError", ln)
               and not noise.match(ln)]
        if r.returncode != 0 or bad:
            raise SystemExit(f"qml failed (exit {r.returncode}):\n" + "\n".join((bad or lines)[-30:]))
        return lines

    def render(self, scene, name):
        """scene: dict for Mock.qml. The SVG named in scene['svg'] must already be in self.root/images."""
        self.configure(scene=scene, name=name)
        self.run_qml("Mock.qml")
        return self.out / f"{name}.png"

    def render_popup(self, popup, name):
        """popup: dict for PopupMock.qml (scene png name in self.root/scenes, sceneW, sceneH, summary, sessions). Returns (png, (w, h))."""
        self.configure(popup=popup, name=name)
        lines = self.run_qml("PopupMock.qml")
        size = None
        for ln in lines:
            m = re.search(r"GEOM popup (\d+) (\d+)", ln)
            if m:
                size = (int(m.group(1)), int(m.group(2)))
        return self.out / f"{name}.png", size
