"""Tests for tools/settings_merge.py (hook registration in a Claude Code settings.json) and for
install.sh / uninstall.sh, which drive it.

Every run uses temp folders: the settings files, backups, HOME, state and config folders are all
under a temp dir, so neither the real Claude Code settings nor the real KDE setup is touched.
"""
import difflib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "settings_merge.py"

HOOK = "/opt/clawd/bin/clawd-hook"
EVENTS = [
    "SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
    "PermissionRequest", "PermissionDenied", "Notification", "SubagentStart", "SubagentStop",
    "Stop", "StopFailure", "SessionEnd",
]
OURS = {"hooks": [{"type": "command", "command": HOOK, "timeout": 5}]}

# A settings file with hooks of other tools in it: other keys around "hooks", a matcher group, timeouts, an event
# (PreCompact) that is not ours, and a command that needs shell quoting.
OTHER_HOOKS = {
    "env": {"A": "1"},
    "model": "example-model-large",
    "hooks": {
        "SessionStart": [
            {"hooks": [{"type": "command", "command": '"$(for n in node nodejs; do echo $n; done)" check-updates.js'}]},
            {"hooks": [{"type": "command", "command": 'bash "/home/user/.claude/hooks/session-state.sh"'}]},
        ],
        "PreToolUse": [
            {"matcher": "Write|Edit",
             "hooks": [{"type": "command", "command": "node prompt-guard.js", "timeout": 120}]},
            {"hooks": [{"type": "command", "command": 'bash "/home/user/.claude/hooks/validate-commit.sh"'}]},
        ],
        "Stop": [{"hooks": [{"type": "command", "command": "node on-stop.js", "timeout": 10}]}],
        "PreCompact": [{"hooks": [{"type": "command", "command": "node on-compact.js"}]}],
    },
    "theme": "dark",
    "statusLine": {"type": "command", "command": "bash line.sh"},
}


def dump(data, indent=2, newline=True):
    return json.dumps(data, indent=indent, ensure_ascii=False) + ("\n" if newline else "")


class ToolCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="clawd-merge-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.cfg = self.tmp / "claude"
        self.cfg.mkdir()
        self.settings = self.cfg / "settings.json"
        self.backups = self.tmp / "backups"

    def run_tool(self, action, settings=None, hook=HOOK, backups=True, extra=()):
        cmd = [sys.executable, str(TOOL), action, "--settings", str(settings or self.settings), "--hook", hook]
        if backups:
            cmd += ["--backup-dir", str(self.backups)]
        cmd += list(extra)
        return subprocess.run(cmd, capture_output=True, text=True)

    def write(self, data, **kw):
        self.settings.write_text(data if isinstance(data, str) else dump(data, **kw))

    def read(self):
        return json.loads(self.settings.read_text())

    def backup_files(self):
        return sorted(self.backups.iterdir()) if self.backups.is_dir() else []

    def all_hook_commands(self, data, event):
        return [h.get("command") for g in data.get("hooks", {}).get(event, []) for h in g.get("hooks", [])]


class AddTests(ToolCase):
    def test_adds_beside_existing(self):
        self.write(OTHER_HOOKS)
        r = self.run_tool("add")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = self.read()
        # every existing group is kept (equal after the JSON round trip), in order, and ours comes last
        for event, groups in OTHER_HOOKS["hooks"].items():
            expected = groups + ([OURS] if event in EVENTS else [])
            self.assertEqual(got["hooks"][event], expected, event)
        # every event of ours has exactly one group of ours
        for event in EVENTS:
            self.assertEqual(got["hooks"][event].count(OURS), 1, event)
        # nothing outside "hooks" moved, and the key order is unchanged with new events appended
        self.assertEqual({k: v for k, v in got.items() if k != "hooks"},
                         {k: v for k, v in OTHER_HOOKS.items() if k != "hooks"})
        self.assertEqual(list(got), list(OTHER_HOOKS))
        self.assertEqual(list(got["hooks"]),
                         list(OTHER_HOOKS["hooks"]) + [e for e in EVENTS if e not in OTHER_HOOKS["hooks"]])

    def test_group_shape_is_exact(self):
        self.write({})
        self.assertEqual(self.run_tool("add").returncode, 0)
        group = self.read()["hooks"]["Notification"][0]
        self.assertEqual(group, {"hooks": [{"type": "command", "command": HOOK, "timeout": 5}]})
        self.assertEqual(list(group["hooks"][0]), ["type", "command", "timeout"])

    def test_diff_is_only_added_lines(self):
        """The text diff is additions only (plus the comma that joins an appended list item): same
        indentation, same trailing newline, same key order."""
        self.write(OTHER_HOOKS)
        before = self.settings.read_text().splitlines()
        self.run_tool("add")
        after = self.settings.read_text()
        self.assertTrue(after.endswith("}\n"))
        added, removed = [], []
        for line in difflib.unified_diff(before, after.splitlines(), lineterm="", n=0):
            if line.startswith("+") and not line.startswith("+++"):
                added.append(line[1:])
            elif line.startswith("-") and not line.startswith("---"):
                removed.append(line[1:])
        self.assertTrue(added)
        for line in removed:
            self.assertIn(line + ",", added, f"original line changed or lost: {line!r}")

    def test_keeps_tab_indent_and_missing_final_newline(self):
        self.write(dump(OTHER_HOOKS, indent="\t", newline=False))
        self.run_tool("add")
        text = self.settings.read_text()
        self.assertFalse(text.endswith("\n"))
        self.assertIn('\n\t"hooks": {\n\t\t"SessionStart"', text)
        self.assertEqual(self.read()["hooks"]["Stop"][-1], OURS)

    def test_keeps_non_ascii_unescaped(self):
        self.write({"note": "café — 中文", "hooks": {}})
        self.run_tool("add")
        self.assertIn("café — 中文", self.settings.read_text())

    def test_idempotent(self):
        self.write(OTHER_HOOKS)
        self.assertEqual(self.run_tool("add").returncode, 0)
        first = self.settings.read_bytes()
        self.assertEqual(len(self.backup_files()), 1)
        mtime = self.settings.stat().st_mtime_ns
        r = self.run_tool("add")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.settings.read_bytes(), first)
        self.assertEqual(self.settings.stat().st_mtime_ns, mtime, "an unchanged file is not rewritten")
        self.assertEqual(len(self.backup_files()), 1, "no second backup")

    def test_fills_only_the_missing_events(self):
        partial = {"hooks": {"Stop": [OURS], "SessionEnd": [{"hooks": [{"type": "command", "command": "x"}]}]}}
        self.write(partial)
        self.assertEqual(self.run_tool("add").returncode, 0)
        got = self.read()
        self.assertEqual(got["hooks"]["Stop"], [OURS])
        self.assertEqual(got["hooks"]["SessionEnd"][-1], OURS)
        self.assertEqual(len(got["hooks"]["SessionEnd"]), 2)
        for event in EVENTS:
            self.assertEqual(self.all_hook_commands(got, event).count(HOOK), 1, event)

    def test_other_clawd_command_is_not_ours(self):
        """Ours is the exact command string: a different path to a clawd-hook is a different entry."""
        other = "/somewhere/else/bin/clawd-hook"
        self.write({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": other}]}]}})
        self.run_tool("add")
        self.assertEqual(self.all_hook_commands(self.read(), "Stop"), [other, HOOK])

    def test_missing_file_created(self):
        self.assertFalse(self.settings.exists())
        r = self.run_tool("add")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(), {"hooks": {e: [OURS] for e in EVENTS}})
        self.assertEqual(list(self.read()["hooks"]), EVENTS)
        self.assertEqual(self.backup_files(), [], "nothing to back up for a new file")

    def test_missing_parent_folder_created(self):
        target = self.tmp / "new" / "deeper" / "settings.json"
        r = self.run_tool("add", settings=target)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(set(json.loads(target.read_text())["hooks"]), set(EVENTS))

    def test_backup_written(self):
        self.write(OTHER_HOOKS)
        original = self.settings.read_bytes()
        r = self.run_tool("add")
        self.assertEqual(r.returncode, 0, r.stderr)
        files = self.backup_files()
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].read_bytes(), original, "the backup is the file as it was before")
        self.assertIn("settings.json", files[0].name)
        self.assertRegex(files[0].name, r"\d{8}T\d{6}Z")
        self.assertIn(str(files[0]), r.stdout, "the backup path is reported")

    def test_backup_names_differ_per_change_in_one_second(self):
        self.write(OTHER_HOOKS)
        self.run_tool("add")
        self.run_tool("remove")
        self.run_tool("add")
        names = [p.name for p in self.backup_files()]
        self.assertEqual(len(names), 3)
        self.assertEqual(len(set(names)), 3)

    def test_two_config_folders_get_distinguishable_backups(self):
        other = self.tmp / "claude-work"
        other.mkdir()
        (other / "settings.json").write_text(dump({"a": 1}))
        self.write({"b": 2})
        self.run_tool("add")
        self.run_tool("add", settings=other / "settings.json")
        names = [p.name for p in self.backup_files()]
        self.assertEqual(len(names), 2)
        self.assertTrue(any("claude-work" in n for n in names), names)

    def test_file_mode_kept(self):
        self.write(OTHER_HOOKS)
        os.chmod(self.settings, 0o600)
        self.run_tool("add")
        self.assertEqual(stat.S_IMODE(self.settings.stat().st_mode), 0o600)

    def test_no_temp_files_left(self):
        self.write(OTHER_HOOKS)
        self.run_tool("add")
        self.assertEqual([p.name for p in self.cfg.iterdir()], ["settings.json"])

    def test_symlinked_settings_is_written_through(self):
        """~/.claude-work/settings.json can be a link to ~/.claude/settings.json: the link must stay."""
        real = self.tmp / "real"
        real.mkdir()
        (real / "settings.json").write_text(dump(OTHER_HOOKS))
        link = self.cfg / "settings.json"
        link.symlink_to(real / "settings.json")
        r = self.run_tool("add", settings=link)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(link.is_symlink(), "the link is not replaced by a regular file")
        self.assertEqual(os.readlink(link), str(real / "settings.json"))
        self.assertEqual(json.loads((real / "settings.json").read_text())["hooks"]["Stop"][-1], OURS)
        self.assertIn(str(real / "settings.json"), r.stdout, "the real file is named when the path is a link")
        # the second account's install through the same file changes nothing and adds no backup
        before = (real / "settings.json").read_bytes()
        self.assertEqual(self.run_tool("add", settings=link).returncode, 0)
        self.assertEqual((real / "settings.json").read_bytes(), before)
        self.assertEqual(len(self.backup_files()), 1)

    def test_default_backup_dir_is_backups_beside_tools(self):
        """Without --backup-dir the backup goes to <repo>/backups, found from the tool's own location."""
        repo = self.tmp / "repo"
        (repo / "tools").mkdir(parents=True)
        tool = repo / "tools" / "settings_merge.py"
        shutil.copy2(TOOL, tool)
        self.write(OTHER_HOOKS)
        r = subprocess.run([sys.executable, str(tool), "add", "--settings", str(self.settings), "--hook", HOOK],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([p.name for p in self.cfg.iterdir()], ["settings.json"])
        self.assertEqual(len(list((repo / "backups").iterdir())), 1)


class RemoveTests(ToolCase):
    def test_remove_only_ours(self):
        self.write(OTHER_HOOKS)
        self.run_tool("add")
        r = self.run_tool("remove")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(), OTHER_HOOKS)
        self.assertEqual(list(self.read()["hooks"]), list(OTHER_HOOKS["hooks"]))

    def test_remove_keeps_other_hooks_in_a_shared_group(self):
        shared = {"hooks": [{"type": "command", "command": "mine"},
                            {"type": "command", "command": HOOK, "timeout": 5},
                            {"type": "command", "command": "yours"}]}
        self.write({"hooks": {"Stop": [shared], "SessionEnd": [OURS]}})
        self.run_tool("remove")
        self.assertEqual(self.read(), {"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": "mine"}, {"type": "command", "command": "yours"}]}]}})

    def test_remove_leaves_a_different_clawd_path_alone(self):
        other = {"hooks": [{"type": "command", "command": "/elsewhere/clawd-hook", "timeout": 5}]}
        self.write({"hooks": {"Stop": [other, OURS]}})
        self.run_tool("remove")
        self.assertEqual(self.read(), {"hooks": {"Stop": [other]}})

    def test_remove_leaves_untouched_empty_things_alone(self):
        data = {"hooks": {"Notification": [], "Stop": [{"hooks": []}]}, "x": 1}
        self.write(data)
        r = self.run_tool("remove")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(), data)
        self.assertEqual(self.backup_files(), [])

    def test_remove_drops_the_emptied_hooks_key(self):
        self.write({"model": "x"})
        self.run_tool("add")
        self.run_tool("remove")
        self.assertEqual(self.read(), {"model": "x"})

    def test_remove_when_not_installed_changes_nothing(self):
        self.write(OTHER_HOOKS)
        before = self.settings.read_bytes()
        r = self.run_tool("remove")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.settings.read_bytes(), before)
        self.assertEqual(self.backup_files(), [])

    def test_remove_missing_file_is_fine(self):
        r = self.run_tool("remove")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.settings.exists())

    def test_remove_backs_up_first(self):
        self.write(OTHER_HOOKS)
        self.run_tool("add")
        with_ours = self.settings.read_bytes()
        self.run_tool("remove")
        self.assertIn(with_ours, [p.read_bytes() for p in self.backup_files()])


class RefusalTests(ToolCase):
    def refused(self, text, action="add"):
        self.settings.write_bytes(text if isinstance(text, bytes) else text.encode())
        before = self.settings.read_bytes()
        r = self.run_tool(action)
        self.assertEqual(r.returncode, 2, (r.stdout, r.stderr))
        self.assertTrue(r.stderr.strip(), "says why on stderr")
        self.assertEqual(self.settings.read_bytes(), before, "file untouched")
        self.assertEqual(self.backup_files(), [], "no backup for a refused change")
        self.assertEqual([p.name for p in self.cfg.iterdir()], ["settings.json"], "no temp file left")

    def test_invalid_json_refused(self):
        self.refused('{"hooks": {"Stop": [')
        self.refused('{"a": 1,}')
        self.refused("")
        self.refused("// a comment\n{}")

    def test_invalid_json_refused_on_remove(self):
        self.refused("{nope", action="remove")

    def test_not_an_object_refused(self):
        self.refused("[]")
        self.refused('"text"')
        self.refused("null")

    def test_hooks_of_the_wrong_type_refused(self):
        self.refused('{"hooks": []}')
        self.refused('{"hooks": {"Stop": {"hooks": []}}}')
        self.refused('{"hooks": {"Stop": "x"}}')

    def test_duplicate_keys_refused(self):
        """json.loads would silently keep the last one and the rewrite would drop the other."""
        self.refused('{"a": 1, "a": 2}')

    def test_nan_refused(self):
        self.refused('{"a": NaN}')

    def test_invalid_utf8_refused(self):
        self.refused(b'{"a": "\xff"}')

    def test_relative_hook_path_refused(self):
        self.write({})
        before = self.settings.read_bytes()
        r = self.run_tool("add", hook="bin/clawd-hook")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.settings.read_bytes(), before)

    def test_bad_usage_exits_2(self):
        r = subprocess.run([sys.executable, str(TOOL), "frobnicate"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        r = subprocess.run([sys.executable, str(TOOL), "add"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


# ---------------------------------------------------------------------------------------------
# install.sh / uninstall.sh, run from a temp copy of the repo with a temp HOME
# ---------------------------------------------------------------------------------------------

FAKE_KPACKAGETOOL = """#!/bin/bash
# stand-in: records its arguments; "--upgrade" fails first unless the package is already "installed"
echo "$*" >> "$FAKE_LOG"
installed="$HOME/.local/share/plasma/plasmoids/local.clawdpanel"
case "$*" in
  *--upgrade*) [[ -d $installed ]] || exit 1 ;;
  *--install*) mkdir -p "$installed" ;;
  *--remove*)  rm -rf "$installed" ;;
esac
exit 0
"""


class InstallCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="clawd-install-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        # a copy of the repo's installer files: install.sh finds the repo from its own location
        self.repo = self.tmp / "repo"
        (self.repo / "bin").mkdir(parents=True)
        (self.repo / "tools").mkdir()
        (self.repo / "config").mkdir()
        for rel in ("install.sh", "uninstall.sh", "tools/settings_merge.py", "config/accounts.default.json",
                    "config/services.example.json"):
            shutil.copy2(ROOT / rel, self.repo / rel)
        hook = self.repo / "bin" / "clawd-hook"
        hook.write_text("#!/bin/bash\nexit 0\n")
        hook.chmod(0o755)
        self.hook = os.path.realpath(hook)
        self.claude = self.home / ".claude"
        self.claude.mkdir()
        self.settings = self.claude / "settings.json"
        self.state = self.tmp / "state"
        self.config = self.tmp / "config"
        self.fakebin = self.tmp / "fakebin"
        self.fakebin.mkdir()
        self.fake_log = self.tmp / "kpackagetool.log"
        self.fake_log.write_text("")
        kp = self.fakebin / "kpackagetool6"
        kp.write_text(FAKE_KPACKAGETOOL)
        kp.chmod(0o755)

    def env(self):
        return {
            "PATH": f"{self.fakebin}:{os.environ['PATH']}", "HOME": str(self.home),
            "CLAWD_STATE_DIR": str(self.state), "CLAWD_CONFIG_DIR": str(self.config),
            "FAKE_LOG": str(self.fake_log), "LC_ALL": "C.UTF-8",
        }

    def run_script(self, name, *args):
        return subprocess.run(["bash", str(self.repo / name), *args], capture_output=True, text=True,
                              env=self.env(), cwd=self.tmp)

    def add_package(self):
        (self.repo / "package" / "contents" / "code").mkdir(parents=True)
        (self.repo / "package" / "metadata.json").write_text('{"KPlugin": {"Id": "local.clawdpanel"}}\n')

    def kp_calls(self):
        return self.fake_log.read_text().splitlines()

    def hooks(self, path=None):
        return json.loads((path or self.settings).read_text())["hooks"]


class InstallTests(InstallCase):
    def test_install_registers_the_repos_real_hook_path(self):
        self.settings.write_text(dump(OTHER_HOOKS))
        r = self.run_script("install.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        hooks = self.hooks()
        for event in EVENTS:
            cmds = [h["command"] for g in hooks[event] for h in g["hooks"]]
            self.assertEqual(cmds.count(self.hook), 1, event)
            self.assertEqual(hooks[event][-1], {"hooks": [{"type": "command", "command": self.hook, "timeout": 5}]})
        self.assertEqual(hooks["PreCompact"], OTHER_HOOKS["hooks"]["PreCompact"])
        self.assertEqual(len(list((self.repo / "backups").iterdir())), 1)

    def test_install_creates_state_and_config_and_accounts(self):
        self.settings.write_text(dump({}))
        r = self.run_script("install.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.state / "sessions").is_dir())
        self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o700)
        accounts = json.loads((self.config / "accounts.json").read_text())
        self.assertEqual(accounts, json.loads((ROOT / "config" / "accounts.default.json").read_text()))

    def test_install_keeps_an_edited_accounts_file(self):
        self.settings.write_text(dump({}))
        self.config.mkdir()
        (self.config / "accounts.json").write_text('{"~/.claude": {"label": "Mine", "color": "#000000"}}\n')
        self.assertEqual(self.run_script("install.sh").returncode, 0)
        self.assertEqual(json.loads((self.config / "accounts.json").read_text()),
                         {"~/.claude": {"label": "Mine", "color": "#000000"}})

    def test_install_writes_services_json_from_the_example_when_there_is_none(self):
        self.settings.write_text(dump({}))
        r = self.run_script("install.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        target = self.config / "services.json"
        self.assertEqual(target.read_bytes(), (ROOT / "config" / "services.example.json").read_bytes())
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)
        self.assertIn(str(target), r.stdout)
        self.assertEqual(sorted(p.name for p in self.config.iterdir()), ["accounts.json", "services.json"])

    def test_install_never_overwrites_services_json(self):
        # whatever is there stays byte for byte: an edited file, an empty one, one that is not JSON, a link
        self.settings.write_text(dump({}))
        self.config.mkdir()
        target = self.config / "services.json"
        for content in (b'{"services": [{"id": "mine", "start": ["/opt/mine/run.sh"]}]}\n', b"", b"not json at all", b"\xff\xfe"):
            with self.subTest(content=content):
                target.write_bytes(content)
                r = self.run_script("install.sh")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(target.read_bytes(), content)
                self.assertIn("kept", r.stdout)
        target.unlink()
        mine = self.tmp / "mine.json"
        mine.write_text('{"services": []}\n')
        target.symlink_to(mine)
        self.assertEqual(self.run_script("install.sh").returncode, 0)
        self.assertTrue(target.is_symlink())
        self.assertEqual(mine.read_text(), '{"services": []}\n')

    def test_install_twice_changes_nothing(self):
        self.settings.write_text(dump(OTHER_HOOKS))
        self.assertEqual(self.run_script("install.sh").returncode, 0)
        snapshot = {p: p.read_bytes() for p in [self.settings, self.config / "accounts.json", self.config / "services.json"]}
        backups = sorted((self.repo / "backups").iterdir())
        r = self.run_script("install.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for p, data in snapshot.items():
            self.assertEqual(p.read_bytes(), data)
        self.assertEqual(sorted((self.repo / "backups").iterdir()), backups)

    def test_install_with_config_dir_targets_that_folder_only(self):
        work = self.home / ".claude-work"
        work.mkdir()
        self.settings.write_text(dump({"a": 1}))
        r = self.run_script("install.sh", "--config-dir", str(work))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(set(self.hooks(work / "settings.json")), set(EVENTS))
        self.assertEqual(json.loads(self.settings.read_text()), {"a": 1}, "the default folder is not touched")

    def test_install_expands_a_leading_tilde(self):
        work = self.home / ".claude-work"
        work.mkdir()
        r = self.run_script("install.sh", "--config-dir", "~/.claude-work")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((work / "settings.json").exists())

    def test_install_refuses_a_missing_config_folder(self):
        r = self.run_script("install.sh", "--config-dir", str(self.home / ".claude-nope"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("does not exist", r.stderr)
        self.assertFalse((self.home / ".claude-nope").exists())

    def test_install_refuses_bad_arguments(self):
        for args in (["--nope"], ["--config-dir"], ["extra"]):
            self.assertEqual(self.run_script("install.sh", *args).returncode, 2, args)

    def test_install_stops_on_invalid_settings_and_leaves_the_file(self):
        self.settings.write_text('{"hooks": ')
        r = self.run_script("install.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.settings.read_text(), '{"hooks": ')

    def test_install_needs_an_executable_hook(self):
        (self.repo / "bin" / "clawd-hook").chmod(0o644)
        r = self.run_script("install.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.settings.exists())

    def test_install_runs_through_a_symlink_to_the_repo(self):
        link = self.tmp / "link-to-install.sh"
        link.symlink_to(self.repo / "install.sh")
        r = subprocess.run(["bash", str(link)], capture_output=True, text=True, env=self.env(), cwd=self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.hooks()["Stop"][-1]["hooks"][0]["command"], self.hook)

    def test_widget_step_is_skipped_without_metadata(self):
        r = self.run_script("install.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.kp_calls(), [])
        self.assertFalse((self.repo / "package").exists())
        self.assertIn("package/metadata.json", r.stdout)

    def test_widget_step_writes_paths_js_and_installs(self):
        self.add_package()
        r = self.run_script("install.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        paths = (self.repo / "package" / "contents" / "code" / "paths.js").read_text()
        self.assertIn(json.dumps(str(self.repo / "bin")), paths)
        self.assertIn(".pragma library", paths)
        # first install: --upgrade fails (nothing installed), then --install
        calls = self.kp_calls()
        self.assertEqual(len(calls), 2, calls)
        self.assertTrue(calls[0].startswith("-t Plasma/Applet --upgrade ") and calls[0].endswith("package"))
        self.assertTrue(calls[1].startswith("-t Plasma/Applet --install ") and calls[1].endswith("package"))
        # second run: --upgrade succeeds, no --install
        r = self.run_script("install.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.kp_calls()), 3)
        self.assertIn("--upgrade", self.kp_calls()[2])

    def test_paths_js_is_not_rewritten_when_unchanged(self):
        self.add_package()
        self.run_script("install.sh")
        paths = self.repo / "package" / "contents" / "code" / "paths.js"
        m = paths.stat().st_mtime_ns
        self.run_script("install.sh")
        self.assertEqual(paths.stat().st_mtime_ns, m)

    def test_paths_js_escapes_the_path(self):
        odd = self.tmp / 'odd "dir" with spaces'
        shutil.move(str(self.repo), str(odd))
        self.repo = odd
        self.add_package()
        r = self.run_script("install.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        paths = (odd / "package" / "contents" / "code" / "paths.js").read_text()
        self.assertIn(json.dumps(str(odd / "bin")), paths)


class UninstallTests(InstallCase):
    def test_uninstall_reverses_install_and_leaves_accounts(self):
        self.settings.write_text(dump(OTHER_HOOKS))
        self.assertEqual(self.run_script("install.sh").returncode, 0)
        r = self.run_script("uninstall.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(self.settings.read_text()), OTHER_HOOKS)
        self.assertTrue((self.config / "accounts.json").exists())

    def test_uninstall_without_install_is_fine(self):
        self.settings.write_text(dump(OTHER_HOOKS))
        before = self.settings.read_bytes()
        r = self.run_script("uninstall.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.settings.read_bytes(), before)

    def test_uninstall_with_config_dir(self):
        work = self.home / ".claude-work"
        work.mkdir()
        self.assertEqual(self.run_script("install.sh", "--config-dir", str(work)).returncode, 0)
        self.assertEqual(self.run_script("uninstall.sh", "--config-dir", str(work)).returncode, 0)
        self.assertEqual(json.loads((work / "settings.json").read_text()), {})

    def test_uninstall_removes_the_widget_and_paths_js(self):
        self.add_package()
        self.run_script("install.sh")
        r = self.run_script("uninstall.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("-t Plasma/Applet --remove local.clawdpanel", self.kp_calls())
        self.assertFalse((self.repo / "package" / "contents" / "code" / "paths.js").exists())

    def test_uninstall_does_not_call_kpackagetool_when_the_widget_is_not_installed(self):
        r = self.run_script("uninstall.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.kp_calls(), [])

    def test_uninstall_refuses_bad_arguments(self):
        self.assertEqual(self.run_script("uninstall.sh", "--nope").returncode, 2)


if __name__ == "__main__":
    unittest.main()
