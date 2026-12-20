#!/usr/bin/env python3
"""Register (or unregister) the clawd-hook in a Claude Code settings.json.

    settings_merge.py add|remove --settings FILE --hook ABS_PATH [--backup-dir DIR]

`add` appends one group {"hooks": [{"type": "command", "command": ABS_PATH, "timeout": 5}]} to each of
the hook events below, after whatever is already there. `remove` takes our entries out again and
touches nothing else. "Ours" means a hook entry whose "command" is exactly ABS_PATH, so running `add`
twice changes nothing.

The file is parsed as JSON and written back with the indentation it already had (2 spaces by default),
its key order and its trailing newline, so the file's diff is only the added groups. Before any change
the existing file is copied to DIR (default: the repo's backups/ folder, found from this script's
location) under a timestamped name; an unchanged file is neither backed up nor rewritten. The write
is a temp file in the same folder plus a rename. A settings.json that is a symlink is written through
(the link stays a link). A file that is not valid JSON, not an object, has duplicate keys, or has a
"hooks" key of the wrong shape is refused with exit status 2 and left alone.

Exit status: 0 done (or nothing to do), 2 refused or bad usage, 1 any other failure.
Standard library only.
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

EVENTS = [
    "SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
    "PermissionRequest", "PermissionDenied", "Notification", "SubagentStart", "SubagentStop",
    "Stop", "StopFailure", "SessionEnd",
]
TIMEOUT = 5


class Refused(Exception):
    """The file or the arguments cannot be handled safely; nothing was changed."""


def _no_duplicates(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise Refused(f"duplicate key {key!r} (a rewrite would silently drop one)")
        seen[key] = value
    return seen


def _no_constant(name):
    raise Refused(f"{name} is not valid JSON")


def parse(text):
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except json.JSONDecodeError as e:
        raise Refused(f"not valid JSON: {e}") from None
    if not isinstance(data, dict):
        raise Refused("the top level is not a JSON object")
    return data


def detect_indent(text):
    """The whitespace before the first indented key; two spaces when the file has none."""
    m = re.search(r"^([ \t]+)\"", text, re.M)
    return m.group(1) if m else "  "


def is_ours(entry, hook):
    return isinstance(entry, dict) and entry.get("command") == hook


def event_has_ours(groups, hook):
    return any(
        isinstance(g, dict) and isinstance(g.get("hooks"), list) and any(is_ours(h, hook) for h in g["hooks"])
        for g in groups
    )


def hooks_object(data):
    hooks = data.get("hooks", {})
    if not isinstance(hooks, dict):
        raise Refused('"hooks" is not a JSON object')
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            raise Refused(f'"hooks"."{event}" is not a list')
    return hooks


def merge_add(data, hook):
    """Returns the number of events a group was added to (data is changed in place)."""
    hooks = hooks_object(data)
    added = 0
    for event in EVENTS:
        groups = hooks.setdefault(event, [])
        if not event_has_ours(groups, hook):
            groups.append({"hooks": [{"type": "command", "command": hook, "timeout": TIMEOUT}]})
            added += 1
    data["hooks"] = hooks  # appended as the last key when the file had none; same place otherwise
    return added


def merge_remove(data, hook):
    """Returns the number of entries removed. Only events that held one of ours are touched, and
    what became empty because of it goes too (the group, the event list, the "hooks" key)."""
    if "hooks" not in data:
        return 0
    hooks = hooks_object(data)
    removed = 0
    for event in list(hooks):
        kept, in_event = [], 0
        for group in hooks[event]:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list) and event_has_ours([group], hook):
                rest = [h for h in group["hooks"] if not is_ours(h, hook)]
                in_event += len(group["hooks"]) - len(rest)
                if rest:
                    kept.append({**group, "hooks": rest})
            else:
                kept.append(group)
        if in_event:
            removed += in_event
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
    if removed and not hooks:
        del data["hooks"]
    return removed


def render(data, indent, newline):
    text = json.dumps(data, indent=indent, ensure_ascii=False) + ("\n" if newline else "")
    if parse(text) != data:  # the file we are about to write must mean what we think it means
        raise RuntimeError("internal error: the rewritten JSON does not match")
    return text


def make_backup(real, backup_dir):
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    label = re.sub(r"[^A-Za-z0-9._-]+", "_", str(real.parent).strip("/")).strip("_") or "root"
    name = f"{stamp}_{label}_{real.name}"
    for n in range(1000):
        path = backup_dir / (name if n == 0 else f"{name}.{n}")
        try:
            with open(path, "xb") as out, open(real, "rb") as src:
                shutil.copyfileobj(src, out)
        except FileExistsError:
            continue
        shutil.copymode(real, path)
        return path
    raise RuntimeError("could not find a free backup name")


def write_atomically(real, text, mode):
    real.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=real.parent, prefix=f".{real.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, real)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def run(action, settings, hook, backup_dir):
    if not os.path.isabs(hook):
        raise Refused(f"--hook must be an absolute path, got {hook!r}")
    path = Path(settings)
    real = Path(os.path.realpath(path))
    where = str(path) if real == path else f"{path} (a link to {real})"

    if real.exists():
        raw = real.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise Refused("not valid UTF-8") from None
        data = parse(text)
        indent, newline = detect_indent(text), text.endswith("\n")
        mode = real.stat().st_mode & 0o7777
    else:
        if action == "remove":
            print(f"{where}: no such file, nothing to remove")
            return
        data, indent, newline, mode = {}, "  ", True, 0o644

    changed = merge_add(data, hook) if action == "add" else merge_remove(data, hook)
    if not changed:
        print(f"{where}: " + ("already registered, unchanged" if action == "add" else "not registered, unchanged"))
        return

    new_text = render(data, indent, newline)
    if real.exists():
        backup = make_backup(real, backup_dir)
        print(f"backup: {backup}")
    write_atomically(real, new_text, mode)
    verb = f"added to {changed} event(s)" if action == "add" else f"removed {changed} entr{'y' if changed == 1 else 'ies'}"
    print(f"{where}: {verb}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Add or remove the clawd-hook in a Claude Code settings.json.")
    ap.add_argument("action", choices=["add", "remove"])
    ap.add_argument("--settings", required=True, metavar="FILE")
    ap.add_argument("--hook", required=True, metavar="ABS_PATH")
    ap.add_argument("--backup-dir", metavar="DIR", default=None,
                    help="default: backups/ in the repo this script lives in")
    args = ap.parse_args(argv)
    backup_dir = Path(args.backup_dir) if args.backup_dir else Path(__file__).resolve().parent.parent / "backups"
    try:
        run(args.action, args.settings, args.hook, backup_dir)
    except Refused as e:
        print(f"settings_merge: refused: {args.settings}: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"settings_merge: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
