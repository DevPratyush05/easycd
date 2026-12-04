# EasyCD — bash integration.
#
# Source this file from ~/.bashrc (or `eval "$(easycd shell-init bash)"`).
# Adds ONE readline hook: Space. Nothing else is changed. Builtin `cd` is not
# overridden; backspace/enter/etc. are untouched. `easycd_unload` removes it.
#
# Trigger: entire line exactly `cd ` + cursor at end + inserting keymap.
# Everything else is a verbatim readline self-insert of a space.

# Resolve how to invoke the Python engine.
__easycd_home="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." >/dev/null 2>&1 && pwd)"

__easycd_run() {
    # `$@` passed to easycd. Prefer installed `easycd`, then `python3 -m easycd`.
    if [[ -n "${EASYCD_PYTHON:-}" ]]; then
        if [[ -n "${EASYCD_ROOT:-}" || -d "$__easycd_home/src" ]]; then
            PYTHONPATH="${EASYCD_ROOT:-$__easycd_home/src}${PYTHONPATH:+:$PYTHONPATH}" \
                "$EASYCD_PYTHON" -m easycd "$@"
        else
            "$EASYCD_PYTHON" -m easycd "$@"
        fi
    elif command -v easycd >/dev/null 2>&1; then
        easycd "$@"
    elif [[ -d "$__easycd_home/src" ]]; then
        PYTHONPATH="$__easycd_home/src${PYTHONPATH:+:$PYTHONPATH}" python3 -m easycd "$@"
    else
        python3 -m easycd "$@"
    fi
}

# True if this is exactly `cd ` with cursor at end and not disabled.
__easycd_trigger() {
    local line="$1" point="$2"
    [[ -n "${EASYCD_DISABLE:-}" ]] && return 1
    [[ "${TERM:-}" == "dumb" ]] && return 1
    [[ -z "${TERM:-}" ]] && return 1
    [[ ! -e /dev/tty ]] && return 1
    [[ ! -w /dev/tty ]] && return 1
    # entire command line is exactly `cd ` (three bytes), cursor at end
    [[ "$line" == 'cd ' && "$point" -eq 3 ]]
}

# Save original Space binding to restore on unload (best effort).
__easycd_save_bindings() {
    __EASYCD_PREV_EMACS_SPACE=$(bind -m emacs-standard -X 2>/dev/null | grep -F '" "' | head -1)
    __EASYCD_PREV_VI_SPACE=$(bind -m vi-insert -X 2>/dev/null | grep -F '" "' | head -1)
}

# Re-emit a verbatim space at the cursor (readline self-insert equivalent).
__easycd_insert_space() {
    local line="$READLINE_LINE" point="$READLINE_POINT"
    READLINE_LINE="${line:0:point} ${line:point}"
    READLINE_POINT=$((point + 1))
}

__easycd_space() {
    local line="$READLINE_LINE" point="$READLINE_POINT"

    if __easycd_trigger "$line" "$point"; then
        __easycd_open_picker
        return 0
    fi

    __easycd_insert_space
}

# Original trigger line is exactly `cd ` (point 3); restore it on cancel/etc.
__easycd_restore_line() {
    READLINE_LINE='cd '
    READLINE_POINT=3
}

# Readline backspace on the current line (we never bind Backspace; mirror it).
__easycd_do_backspace() {
    local line="$READLINE_LINE" point="$READLINE_POINT"
    if (( point > 0 )); then
        READLINE_LINE="${line:0:point-1}${line:point}"
        READLINE_POINT=$((point - 1))
    fi
}

# __easycd_open_picker: run inline picker; map result to readline.
#
# Accept model (see plan): SAFE single-Enter is not available on stock bash
# readline + TIOCSTI-disabled kernels and we never inject keystrokes. So on
# selection we INSERT A VISIBLE `builtin cd -- ./name` and require ONE explicit
# Enter. We never `eval`, never run hidden commands, never `cd` for you, and
# never use a `cd` alias. `EASYCD_ACCEPT=insert` is the (default) safe mode.
__easycd_open_picker() {
    local cmd rc
    # `if` guard keeps `set -e` from aborting on picker failure.
    if cmd=$(__easycd_run pick --format shell-cd --dir "$PWD" 2>/dev/null); then
        rc=0
    else
        rc=$?
    fi

    case "$rc" in
        0)
            # picker selected a directory: visible `builtin cd -- ./…`, Enter runs it
            if [[ -n "$cmd" ]]; then
                READLINE_LINE=$cmd
                READLINE_POINT=${#cmd}
            else
                __easycd_restore_line
            fi
            ;;
        3)
            # picker-Space: close picker; insert one space -> `cd  ` (n=2); no reopen
            __easycd_restore_line
            __easycd_insert_space
            ;;
        4)
            # picker-Backspace at first space: close; readline processes backspace
            __easycd_restore_line
            __easycd_do_backspace
            ;;
        *)
            # picker cancelled (Esc/Ctrl-C) or error/no-tty: restore `cd `, not reopened
            __easycd_restore_line
            ;;
    esac
    return 0
}

easycd_unload() {
    bind -m emacs-standard '" ": self-insert' 2>/dev/null
    bind -m vi-insert     '" ": self-insert' 2>/dev/null
    return 0
}

__easycd_bind() {
    [[ "${EASYCD_DISABLE:-}" ]] && return 0
    [[ $- == *i* ]] || return 0
    __easycd_save_bindings
    bind -m emacs-standard -x '" ": __easycd_space' 2>/dev/null
    bind -m vi-insert     -x '" ": __easycd_space' 2>/dev/null
    return 0
}

__easycd_bind
