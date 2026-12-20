# Two Claude Code accounts

The panel tells two accounts apart by the colour of Clawd's scarf and by a label in the session list. An account is
one Claude Code config folder: `~/.claude` (Personal) and `~/.claude-work` (Work). The panel never shows an email
address.

## How a session gets its account

- The hook reads `CLAUDE_CONFIG_DIR` (unset means `~/.claude`) and looks it up in
  `~/.config/clawd-panel/accounts.json`. It copies the label and colour into the session file as `account`.
- A folder that is not in the file is shown as `Other`, colour `#c8ced4`.
- `install.sh` writes the file only when there is none, so your edits stay. The default is:

```json
{
  "~/.claude": {"label": "Personal", "color": "#ffe08a"},
  "~/.claude-work": {"label": "Work", "color": "#5aa9e6"}
}
```

- A key may start with `~`. The hook compares the text of the path, after turning `~` into your home folder and
  dropping a trailing `/`. It does not follow links, so a `CLAUDE_CONFIG_DIR` that reaches the folder through another
  path shows as `Other`.
- A change to the file takes effect at the next hook event of each session. A session that is already on screen
  keeps its old label until then.

## When the two folders share one settings file

A second config folder such as `~/.claude-work` can link its `settings.json` to `~/.claude/settings.json` (see
"Starting a second account from nothing" below). Its login (`.credentials.json`) and `.claude.json` stay its own files.

Because the settings file is shared, the clawd hook is registered for both accounts:

- `./install.sh` and `./uninstall.sh` cover both. One run is enough.
- `./install.sh --config-dir ~/.claude-work` is not needed. It would write through the link, find the hook already
  there, and print `already registered, unchanged`.
- A session on either account writes its own file under `~/.local/state/clawd-panel/sessions/`.

To start Claude Code on the Work account by hand:

```
env CLAUDE_CONFIG_DIR=$HOME/.claude-work claude
```

To check that the panel sees it, start a session that way and run:

```
bin/clawd-status sessions | jq '.sessions[] | {project, account}'
```

## Konsole profiles for the Work account

The widget's New session menu lists every Konsole profile whose name starts with `Claude · `. To start the Work
account from it, make a Konsole profile (Settings → Manage Profiles) named, for example, `Claude · Home · Work`, with
this command:

```
fish -C 'env CLAUDE_CONFIG_DIR=$HOME/.claude-work claude'
```

- It appears in the menu as `Home · Work`.
- A Konsole window that was already open may not know a profile added after it started. Open a new window.

## Starting a second account from nothing

This is how to make a second config folder such as the Work one.

A new config folder starts empty. Compared with `~/.claude` it has no plugins, none of your hooks, no memory, no global
`CLAUDE.md`, no skills or agents, and none of the permissions you have granted. Decide how
much to share before you register the hook, because the choice changes step 3.

1. Make the folder and log in. Claude Code asks for the login the first time; if it does not, type `/login`.

   ```
   mkdir -p ~/.claude-other
   env CLAUDE_CONFIG_DIR=$HOME/.claude-other claude
   ```

2. Add the folder to `~/.config/clawd-panel/accounts.json`, with a label and a colour.
3. Pick one of these two.

   - **Share.** Link what you want to share from `~/.claude`. The settings file is the one that matters for the panel,
     because the hooks live in it:

     ```
     ln -s ~/.claude/settings.json ~/.claude-other/settings.json
     ln -s ~/.claude/CLAUDE.md     ~/.claude-other/CLAUDE.md
     ln -s ~/.claude/plugins       ~/.claude-other/plugins
     ```

     With `settings.json` linked, the new folder uses the file that `./install.sh` already put the hook in, so **skip the
     install command of the other option**: one `./install.sh` covers both folders (see above). If `ln` says `File exists`, the folder already
     has its own `settings.json` (for example from an earlier `install.sh --config-dir`). Move it aside first:
     `mv ~/.claude-other/settings.json ~/.claude-other/settings.json.own`.

     Linking `projects` as well shares session history and memory between the accounts. Never link `.credentials.json`
     or `.claude.json`: they hold the login, and the two accounts would collide.
   - **Start clean.** Link nothing. The account has no plugins, no hooks of yours and no memory, and it needs its own hook
     entry:

     ```
     ./install.sh --config-dir ~/.claude-other
     ```

     Use this when the second account must stay apart from the first, for example because of a work policy.
     `./uninstall.sh --config-dir ~/.claude-other` takes the entry out again.

## Undo

- Hook: `./uninstall.sh` (and `./uninstall.sh --config-dir DIR` for a folder with its own settings file).
- Work profiles: delete them in Konsole (Settings → Manage Profiles).
- `accounts.json` and the state folder stay where they are; delete them by hand if you want them gone.
