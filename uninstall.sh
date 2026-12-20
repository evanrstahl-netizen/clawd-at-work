#!/usr/bin/env bash
# uninstall.sh [--config-dir DIR]
#
# Reverses install.sh: removes the clawd-hook entries from DIR/settings.json (default ~/.claude),
# leaving every other hook as it was (the file is copied to backups/ first), removes the widget
# package, and deletes the generated package/contents/code/paths.js. accounts.json and the state
# folder are left in place. No sudo.
set -euo pipefail

die() { printf 'uninstall.sh: %s\n' "$*" >&2; exit "${2:-1}"; }
usage() { printf 'usage: uninstall.sh [--config-dir DIR]   (default DIR: ~/.claude)\n'; }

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
command -v python3 >/dev/null || die "python3 is needed"

# 1. the hook
python3 "$repo/tools/settings_merge.py" remove \
  --settings "$config_dir/settings.json" --hook "$hook" --backup-dir "$repo/backups"

# 2. the widget, only when it is installed
plasmoid=${XDG_DATA_HOME:-$HOME/.local/share}/plasma/plasmoids/local.clawdpanel
if [[ -d $plasmoid ]]; then
  command -v kpackagetool6 >/dev/null || die "kpackagetool6 not found (needed to remove the widget)"
  kpackagetool6 -t Plasma/Applet --remove local.clawdpanel
else
  echo "widget: not installed"
fi
rm -f "$repo/package/contents/code/paths.js"

echo "left in place: ${CLAWD_CONFIG_DIR:-$HOME/.config/clawd-panel}/accounts.json and the state folder ${CLAWD_STATE_DIR:-$HOME/.local/state/clawd-panel}"
