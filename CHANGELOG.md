# Changelog

All notable changes to **EasyCD**. This project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **zsh (ZLE) support**: `shell/easycd.zsh`, `easycd shell-init zsh`, `easycd install/uninstall --shell zsh`, `~/.zshrc`; same matcher + `cd ` semantics; `zle accept-line` safe single-Enter (`EASYCD_ACCEPT=auto|insert`); `emulate -L zsh`; `BUFFER/CURSOR/LBUFFER`; `bindkey -M emacs/viins`; packaged + tested.
- **pipx compatibility**: `pipx install easycd && easycd install`; clean `easycd uninstall && pipx uninstall easycd`.
- Emitted `~/.bashrc` block is **guarded** (`[ -f … ] && source …`) so it is a silent no-op after `pipx uninstall`; `hash -r` note.
- sdist now also ships `src/easycd/shell/easycd.sh`; package data already ships `easycd/shell/easycd.sh`.
- GitHub Actions **trusted-publishing** workflow for PyPI (`.github/workflows/publish.yml`).

## [0.1.0]

### Added
- Inline `cd ` Space-Space subdirectory picker for **bash** (readline `bind -x`, conservative `cd ` matcher, verbatim self-insert passthrough; backspace untouched; cancel restores `cd `).
- Picker on `/dev/tty`, no alt-screen, scrollback preserved, cursor + **termios** restore; `..` first; `.` omitted; hidden excluded; case-insensitive deterministic sort; ≤5 clamped rows; scroll; colored background + distinct fg + inverse selected; arrows/Home/End/PgUp/PgDn; Esc/Ctrl-C; `k/j/g/G` optional.
- Safe accept: **visible `builtin cd -- ./name` / `builtin cd -- ./..` + one explicit Enter**; no `eval`, no `TIOCSTI`/keystroke injection, no hidden exec, no `cd` alias; `./` + `--` + `shlex.quote`; `CDPATH`-safe; `-L`/symlink `..` preserved.
- picker-Space→`n=2`; picker-Backspace→close+backspace; backspace never re-triggers; re-trigger on Space at `cd `.
- Python engine (`easycd pick|list|shell-init|install|uninstall|doctor|version`); `python3 -m easycd`; stdlib only.
- Packaging: PEP 621 `pyproject.toml`, `MANIFEST.in`, `src` layout, console script, `py.typed`, shell packaged.
- `EASYCD_*` config; `easycd_unload`; graceful no-TTY / `TERM=dumb` / `EASYCD_DISABLE` / missing-Python → plain space; `set -eu` safe.
- Tests: stdlib `unittest`, 119 unit + real-pty `bash -i` integration + non-breaking regression.
