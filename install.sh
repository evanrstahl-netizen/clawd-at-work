#!/usr/bin/env bash
# install.sh [--config-dir DIR]
#
# Registers bin/clawd-hook in DIR/settings.json (default ~/.claude), creates the state and config
# folders, copies config/accounts.default.json to accounts.json and config/services.example.json to
# services.json when there are none, and installs or upgrades the Plasma widget package. Safe to run
# again: a second run changes nothing. No sudo.
#
# Folders: ${CLAWD_STATE_DIR:-$HOME/.local/state/clawd-panel} and ${CLAWD_CONFIG_DIR:-$HOME/.config/clawd-panel}.
# The settings file is copied to backups/ in this repo (gitignored) before each change.
set -euo pipefail

die() { printf 'install.sh: %s\n' "$*" >&2; exit "${2:-1}"; }
usage() { printf 'usage: install.sh [--config-dir DIR]   (default DIR: ~/.claude)\n'; }

config_dir=$HOME/.claude
while (($#)); do
  case $1 in
    --config-dir)   (($# >= 2)) || { usage >&2; exit 2; }; config_dir=$2; shift 2 ;;
    --config-dir=*) config_dir=${1#--config-dir=}; shift ;;
    -h|--help)      usage; exit 0 ;;
    *)              usage >&2; exit 2 ;;
  esac
done
case $config_dir in
  "~")   config_dir=$HOME ;;
  "~/"*) config_dir=$HOME/${config_dir#"~/"} ;;
esac
config_dir=${config_dir%/}

repo=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
hook=$repo/bin/clawd-hook
state_dir=${CLAWD_STATE_DIR:-$HOME/.local/state/clawd-panel}
clawd_config=${CLAWD_CONFIG_DIR:-$HOME/.config/clawd-panel}

[[ -x $hook ]] || die "$hook is missing or not executable"
command -v python3 >/dev/null || die "python3 is needed"
[[ -d $config_dir ]] || die "the Claude Code config folder $config_dir does not exist. Create it and log in first:
  mkdir -p $config_dir && CLAUDE_CONFIG_DIR=$config_dir claude" 2

# 1. state and config folders (the state folder holds prompts' folder names: owner only, like the hook's files)
if [[ ! -d $state_dir/sessions ]]; then
  (umask 077; mkdir -p "$state_dir/sessions")
  echo "state folder: $state_dir"
fi
mkdir -p "$clawd_config"

# 2. accounts.json: only when there is none, so the user's edits survive
if [[ -e $clawd_config/accounts.json ]]; then
  echo "accounts: $clawd_config/accounts.json kept"
else
  tmp=$(mktemp "$clawd_config/.accounts.json.XXXXXX")
  cp "$repo/config/accounts.default.json" "$tmp"
  chmod 644 "$tmp"
  mv "$tmp" "$clawd_config/accounts.json"
  echo "accounts: wrote $clawd_config/accounts.json"
fi

# 3. services.json: the services the widget lists, where they are and how to start them. Only when there is none, so the
#    user's edits survive (a dangling link counts as there being one)
if [[ -e $clawd_config/services.json || -L $clawd_config/services.json ]]; then
  echo "services: $clawd_config/services.json kept"
else
  tmp=$(mktemp "$clawd_config/.services.json.XXXXXX")
  cp "$repo/config/services.example.json" "$tmp"
  chmod 644 "$tmp"
  mv "$tmp" "$clawd_config/services.json"
  echo "services: wrote $clawd_config/services.json (edit it: the launchers in it are examples)"
fi

# 4. the hook, beside whatever is already in settings.json
python3 "$repo/tools/settings_merge.py" add \
  --settings "$config_dir/settings.json" --hook "$hook" --backup-dir "$repo/backups"

# 5. the widget (skipped when package/metadata.json is missing)
pkg=$repo/package
if [[ -f $pkg/metadata.json ]]; then
  code=$pkg/contents/code
  mkdir -p "$code"
  want=$(printf '// Written by install.sh; do not edit or commit.\n.pragma library\n\nvar binDir = %s;\n' \
    "$(python3 -c 'import json, sys; print(json.dumps(sys.argv[1]))' "$repo/bin")")
  if [[ ! -f $code/paths.js || $(<"$code/paths.js") != "$want" ]]; then
    tmp=$(mktemp "$code/.paths.js.XXXXXX")
    printf '%s\n' "$want" > "$tmp"
    chmod 644 "$tmp"
    mv "$tmp" "$code/paths.js"
    echo "widget: wrote $code/paths.js"
  fi
  command -v kpackagetool6 >/dev/null || die "kpackagetool6 not found (needed to install the widget)"
  kpackagetool6 -t Plasma/Applet --upgrade "$pkg" || kpackagetool6 -t Plasma/Applet --install "$pkg"
else
  echo "widget: skipped (package/metadata.json does not exist yet)"
fi
