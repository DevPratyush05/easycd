# EasyCD

**EasyCD makes moving through directories simpler in bash.**

Press `Space` twice after `cd ` to open an **inline picker** of the
subdirectories in your current directory. `↑`/`↓` to move, `Enter` to pick,
`Esc` or `Ctrl-C` to cancel. **Nothing existing is broken** — `cd`,
`cd <name>`, manual paths, tab-completion, extra spaces, and backspace all keep
working exactly as before. One job: directory navigation. No history, snippets,
Git, previews, or visit tracking.

```text
user@mypc:~/Home$ cd␣␣
   ..
   pictures
 > projects
   videos
   games
```

- **bash + zsh.** Python 3.8+, **standard library only, zero dependencies.** No network.
- **Inline, not a full-screen app.** Rendered on `/dev/tty` below the prompt; **no alternate screen**; your scrollback and output are untouched; cursor is restored.
- **Additive & reversible.** One readline `Space` hook. **Builtin `cd` is never overridden.** `easycd_unload` removes the hook. A user `cd` alias is left alone; emitted commands use `builtin cd`.
- **Safe.** No `eval`, no keystroke injection (no `TIOCSTI`), no hidden execution; names are shell-quoted; only already-listed real directories.

---

## Requirements

- **bash 4.4+** (5.x recommended; tested on **5.2**), interactive.
- **Python 3.8+** (`python3` on `PATH`, or `EASYCD_PYTHON`; tested on 3.12). No `pip` packages needed.
- A real terminal (`/dev/tty`); `TERM` not `dumb`. Linux.

## Install

```bash
pip install .            # provides the `easycd` command (optional)
easycd install           # appends a marked block to ~/.bashrc   [or:]
easycd install --rcfile ~/.bashrc
```

then `source ~/.bashrc` or start a new shell. **Without pip**, just source the glue
(it finds Python + `src/` automatically):

```bash
source /path/to/EasyCD/shell/easycd.sh      # bash, from a checkout
source /path/to/EasyCD/shell/easycd.zsh      # zsh
# or:  eval "$(easycd shell-init bash)"  /  eval "$(easycd shell-init zsh)"
```

`easycd install` is idempotent (a `# >>> EasyCD >>> … # <<< EasyCD <<<` block);
`easycd uninstall` removes only that block. `easycd doctor` checks readiness.
**Uninstall manually** by removing the marked block (or `easycd_unload` for the
current shell); `easycd uninstall` + remove `pip` package.

### pipx (recommended; one-command install + clean uninstall)

[pipx](https://pipx.pypa.io) installs EasyCD in an **isolated venv** and exposes
`easycd` on your `PATH`. No runtime dependencies. **One line to install + activate:**

```bash
pipx install easycd && easycd install && pipx ensurepath   # bash; for zsh: `easycd install --shell zsh`
# then reopen your shell, or: source ~/.bashrc   ;   easycd doctor
```

- `pipx install easycd` installs the package (from PyPI; also `pipx install .` /
  `pipx install git+https://github.com/DevPratyush05/easycd.git` / `pipx install <wheel>`).
- **pipx cannot run a bashrc hook**, so `easycd install` adds the (guarded)
  `~/.bashrc` block; `easycd shell-init bash` prints `source …` if you prefer
  `eval "$(easycd shell-init bash)"`; **zsh**: `eval "$(easycd shell-init zsh)"`.
- `pipx ensurepath` adds `~/.local/bin`; `command -v easycd` should find the shim.
- Upgrade `pipx upgrade easycd`; reinstall `pipx reinstall easycd`.

**Clean uninstall — order matters (one line):**

```bash
easycd uninstall && pipx uninstall easycd   # then `hash -r` (or reopen shell)
```

`easycd uninstall` removes the `~/.bashrc` block; `pipx uninstall easycd` removes
the venv + shim. The emitted block is **guarded** (`[ -f … ] && source …`), so
even if it's left behind it silently no-ops; run `hash -r` to clear bash's cached
command path.

## Usage

**Exactly preserved original behaviour**, then one addition:

| Keystroke (in `cd` argument position) | Result |
|---|---|
| `cd` `Enter` | `cd` to `$HOME` (unchanged) |
| `cd name` `Enter` | change into `name` (unchanged; CDPATH/aliases/quoting intact) |
| `cd ` + `name` `Enter` | change into `name` (unchanged) |
| `cd ` + type a name | manual path still works |
| `cd ` + Tab | normal readline tab-completion (unchanged) |
| `cd ..`, `cd .`, `cd ~`, `cd -`, `cd /`, `cd ~/x`, `cd a/b` | unchanged |
| `cd -P `, `cd -L `, `cd ` + leading whitespace, `cd `+Tab | **not** triggered; normal bash |
| any `Space` elsewhere | normal readline self-insert (unchanged) |
| **Backspace** | removes one space; **never** opens the picker; never breaks |

### The picker (added)

1. `cd` + `Space` → `cd␣`, **no picker yet** (`n=1`).
2. `Space` **again** → picker pops inline below the line; **nothing inserted**; lists `..` + subdirectories.
3. **`↑`/`↓`** move; **Home/End**, **PgUp/PgDn**; at most **`EASYCD_VISIBLE`=5** rows; scrolls smoothly; **clamped** (no wrap); list scrolls so the highlight is always visible.
4. **`Enter`** selects.

**Selection inserts a *visible* command** and needs **one explicit `Enter`**:

```text
cd␣␣ → … → (Enter) → builtin cd -- ./projects → (Enter)
# child : builtin cd -- ./directory-name
# parent: builtin cd -- ./..            (first entry `..`; `.` is never shown)
```

- `builtin` bypasses a `cd` alias; `--` ends options; `./` prevents **CDPATH** surprises; names are **shell-quoted**; logical `cd ..`/`-L` semantics preserved; `..` at `/` stays `/`.
- **No `eval`, no keystroke injection (`TIOCSTI`), no hidden execution.** Safe single-`Enter` can't be done on stock readline + TIOCSTI-disabled kernels without those; the safe fallback is *visible command + explicit Enter* (`EASYCD_ACCEPT=insert`).
- **`Space` inside picker** → close + insert one space → `cd␣␣` (`n=2`), no re-trigger; `n` grows on more `Space`.
- **Backspace inside picker** (at first space) → close + normal readline backspace (`cd␣`→`cd`); **backspace elsewhere removes spaces without ever opening picker**; back to `cd␣` + `Space` re-opens.
- **`Esc` / `Ctrl-C`** → dismiss; line restored to `cd␣`; **not** reopened; you can type a name; control returns.
- **Empty list** → only `..`; `Enter` → `builtin cd -- ./..`.
- **`cd ` + `Space` + `Space` + `Esc`**, then `cd name`, works.

### Space state machine (`n` = consecutive spaces after `cd`, cursor end, line == `cd `+spaces)

```
cd            Space -> cd␣                      (n=1; no picker)
cd␣           Space -> picker opens             (nothing inserted)
cd␣ + picker  Esc/Ctrl-C -> restore cd␣, not reopened
cd␣ + picker  Space -> close + insert -> cd␣␣   (n=2)
cd␣ + picker  Backspace -> close + backspace -> cd (n=0)
cd␣ + picker  Enter -> builtin cd -- ./… inserted, one Enter
n>=1          Space -> n+1                      (no picker re-trigger)
n>=1          Backspace -> n-1; never triggers picker
cd (n=0)      Space -> cd␣ again
```
Trigger only if **entire line is exactly `cd `** and **cursor at end** and **not** after `;`/`&&`/`||`/`(`/etc., not inside quotes, `cd` unquoted, first word; only inserting keymap (`emacs-standard`, `vi-insert`); `EASYCD_DISABLE`, `TERM=dumb`, no `/dev/tty` → plain space. `cd`+Tab, `cd -P `, leading whitespace, `cdx`, `xcd`, `cd name ` → **no trigger.**

## Picker rendering

Inline **below** the `cd ` line on `/dev/tty`; `ESC[s`/`ESC[u` cursor save/restore; clears own lines; readline re-draws; **no alt-screen**; **no scrollback changes**. `..` first; `.` omitted; **hidden dot-directories excluded** (`EASYCD_SHOW_HIDDEN=1`); directories only; symlinks-to-dirs; broken/unreadable skipped; unreadable `$PWD`→only `..`; **case-insensitive deterministic sort** (not `strcoll`); `EASYCD_VISIBLE=5` **clamped to terminal rows**; `>` highlight; `▲/▼` scroll indicators; **distinct background + foreground**; selected **inverse + bold**; `NO_COLOR`; `TERM=dumb`→plain; ASCII fallback; weird/non-UTF-8 names safe; one-line sanitization. Raw `/dev/tty`, `tty.setraw`, **termios always restored**; **arrows CSI+SS3**, Home/End, PgUp/PgDn, `Esc`, `Ctrl-C`, `Space`, `Enter`, `Backspace`; `k/j/g/G` if `EASYCD_VI_KEYS`; cursor `hide`→restore. Reads keys from `/dev/tty`; prints selection only on stdout.

## `easycd` CLI

```text
easycd version
easycd list [DIR] [-a|--all] [--no-parent] [-0|--print0]
easycd pick [--dir PWD] [--visible N] [-a|--all] [--format name|relative|absolute|shell-cd]
            [--color|--no-color] [--vi-keys] [-0|--print0] [--tty DEV]
easycd shell-init [bash]
easycd install   [--shell bash] [--rcfile ~/.bashrc]
easycd uninstall [--shell bash] [--rcfile ~/.bashrc]
easycd doctor
```
`pick` reads `/dev/tty`, prints selection to **stdout** (safe in `$(…)`). Exit codes: `0` selected · `1` cancelled · `2` no-tty/error · `3` picker-Space · `4` picker-Backspace. `python3 -m easycd …` also works.

## Configuration (`EASYCD_*`, all optional)

| Var | Default | Effect |
|---|---|---|
| `EASYCD_DISABLE` | unset | `1` → hook does nothing; plain space. |
| `EASYCD_PYTHON` | `python3` | Python interpreter for the engine. |
| `EASYCD_ROOT` | auto | project root / `PYTHONPATH` for a checkout. |
| `EASYCD_TTY` | `/dev/tty` | tty device for the picker. |
| `EASYCD_VISIBLE` | `5` | max visible rows; **clamped** to available terminal rows; ≥1. |
| `EASYCD_SHOW_HIDDEN` | `0` | `1` → include hidden dot-directories (`..` always shown). |
| `EASYCD_COLOR` | auto | `always` / `never`; `auto`; `NO_COLOR` honored. |
| `EASYCD_VI_KEYS` | `0` | `1` → also `k/j` up/down, `g/G` home/end. |
| `EASYCD_ACCEPT` | `insert` | accept model; insert-visible `builtin cd -- ./…` + explicit Enter. |
| `TERM` | — | `dumb`/unset → no picker, plain space. |

Binding is in `emacs-standard` + `vi-insert`; `set -o vi` supported. `easycd_unload` restores `self-insert`.

## Non-breaking guarantees

No `cd` override; `builtin cd`; no `eval`; no injection; no hidden exec; nothing written to cwd; no history changes; no scrollback clearing; **Backspace untouched**; tab-completion untouched; **cancel restores**; any error/no-tty/missing-python → **plain space** + unchanged dir; `easycd_unload`. `cd`, `cd name`, `cd `+name, manual paths, quotes, `cd ..`, `cd .`, `cd ~`, `cd -`, `cd /`, `CDPATH`, `cdable_vars`, `-L/-P`, symlinked `cd ..`, `OLDPWD`, `HOME`, `cd`→home all preserved. `cd -- ./…`, names starting `-`, spaces, `*`, `$`, quotes, `;`, `&`, newline, non-UTF-8 safe.

## Safety

Only `cd` to an already-listed real directory; shell-quoted; `./`; `--`; `builtin`; `--`-names; `NUL`-free; `surrogateescape`. No command execution from filenames. No `TIOCSTI`. No keystroke injection. No `eval`. No network. No file writes in your tree. Termios restored on all paths. No alt-screen. One key hook, removable.

## `easycd_unload`

```bash
easycd_unload     # restore original Space binding in current shell
```

## Testing

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -t .     # stdlib; pytest also works
```
Unit (dirs/sorting/hidden/symlinks/perms/weird names; quoting round-trip; CDPATH+symlink golden vs builtin; matcher table; key parser; 5-row scroll on 100 entries; render snapshot; termios restore; accept; `pick` CLI) + **real-pty `bash -i` integration** + **non-breaking regression**. 

### Manual checklist

```bash
source shell/easycd.sh            # in interactive bash
mkdir -p /tmp/ec/{pictures,projects,videos,games}; cd /tmp/ec
# originals:
cd                                # home
cd projects                       # in
cd ..                             # out
cd pro                            # + Tab completion, + paste
cd pictures && cd .. && cd -      # etc.
# new feature:
cd <Space>                        # cd␣, no picker
<Space>                           # picker; .. + sorted dirs; ≤5; ↑↓; 100-dir scroll
<↓><↓><Enter>                     # -> builtin cd -- ./… -> <Enter> -> cd
cd <Space><Space><Space>          # n=1,2,3...
cd <Space><Space><Bksp><Bksp>     # backspace removes; no picker; ...
cd <Space><Space><Space><Esc>     # cancel -> cd␣, not reopened
cd <Space><Space><Esc>cd projects<Enter>
easycd doctor; easycd_unload      # readiness; remove hook
```
Check: nothing above breaks; no scrollback loss; colors readable; `EasyCD` never runs `eval`/injects/overrides `cd`.

## Project layout

```
EasyCD/
├── pyproject.toml  MANIFEST.in  README.md  LICENSE  .gitignore
├── shell/easycd.sh                 # bash glue
├── src/easycd/
│   ├── __init__.py __main__.py cli.py
│   ├── picker.py dirs.py quote.py tty.py keys.py render.py
│   └── py.typed
└── tests/                          # unit + pty integration
```

**Phase status:** 1 packaging+`list` ✔ · 2 dirs+quote ✔ · 3 tty+keys+render+picker ✔ · 4 `pick` ✔ · 5 bash glue ✔ · 6 insert-visible accept ✔ · 7 install/uninstall/doctor + PTY regression ✔ · 8 README/config/hardening ✔.
