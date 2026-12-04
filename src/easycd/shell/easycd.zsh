# EasyCD — zsh integration (ZLE).
#
# Source from ~/.zshrc (or `eval "$(easycd shell-init zsh)"`, or `easycd install --shell zsh`).
# Adds ONE ZLE widget on Space. Nothing else changes; builtin `cd` is not overridden.
# `easycd_unload` removes it. Requires zsh 5.x; no `eval`, no keystroke injection.
#
# Trigger: entire line exactly `cd ` + `$CURSOR` at end + inserting keymap.
# Everything else is verbatim self-insert of a space.

# directory containing this script -> project/home
__easycd_home="${${(%):-%x}:A:h:h}"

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

__easycd_trigger() {
    local line="$1" point="$2"
    [[ -n "${EASYCD_DISABLE:-}" ]] && return 1
    [[ "${TERM:-}" == "dumb" ]] && return 1
    [[ -z "${TERM:-}" ]] && return 1
    [[ ! -e /dev/tty ]] && return 1
    [[ ! -w /dev/tty ]] && return 1
    # entire command line exactly `cd ` (3 bytes), cursor at end
    [[ "$line" == 'cd ' && "$point" -eq 3 ]]
}

__easycd_insert_space() {
    LBUFFER="$LBUFFER "
    # RBUFFER untouched; cursor advances; ZLE redisplays
    zle redisplay 2>/dev/null || true
}

__easycd_restore_line() {
    BUFFER='cd '
    CURSOR=3
    zle redisplay 2>/dev/null || true
}

__easycd_do_backspace() {
    zle backward-delete-char 2>/dev/null || true
}

# __easycd_open_picker: run inline picker; map result to ZLE.
#
# Safe accept: no keystroke injection, no `eval`, no hidden execution; emitted
# command is a VISIBLE `builtin cd -- ./name` / `builtin cd -- ./..`.
#   EASYCD_ACCEPT=auto   (zsh default): `zle accept-line` — safe SINGLE Enter
#   EASYCD_ACCEPT=insert : leave visible command; one explicit Enter (bash parity)
__easycd_open_picker() {
    local cmd rc
    if cmd=$(__easycd_run pick --format shell-cd --dir "$PWD" 2>/dev/null); then
        rc=0
    else
        rc=$?
    fi

    case "$rc" in
        0)
            if [[ -n "$cmd" ]]; then
                BUFFER=$cmd
            else
                BUFFER='cd '
            fi
            CURSOR=${#BUFFER}
            zle redisplay 2>/dev/null || true
            __easycd_accept
            ;;
        3)
            __easycd_restore_line
            LBUFFER="$LBUFFER "     # picker-Space -> `cd  ` (n=2); no reopen
            ;;
        4)
            __easycd_restore_line
            __easycd_do_backspace   # picker-Backspace -> `cd`
            ;;
        *)
            __easycd_restore_line   # cancel/error -> `cd `, not reopened
            ;;
    esac
    zle redisplay 2>/dev/null || true
    return 0
}

__easycd_accept() {
    case "${EASYCD_ACCEPT:-auto}" in
        insert) ;;                                 # one explicit Enter
        *) zle accept-line 2>/dev/null || true ;;  # zsh safe single-Enter
    esac
}

__easycd_space() {
    emulate -L zsh
    local line="$BUFFER" point="$CURSOR"

    if __easycd_trigger "$line" "$point"; then
        __easycd_open_picker
        return 0
    fi

    __easycd_insert_space
}

easycd_unload() {
    bindkey -M emacs ' ' self-insert 2>/dev/null || true
    bindkey -M viins ' ' self-insert 2>/dev/null || true
    bindkey -M main  ' ' self-insert 2>/dev/null || true
    return 0
}

__easycd_bind() {
    [[ -n "${EASYCD_DISABLE:-}" ]] && return 0
    zle -N __easycd_space 2>/dev/null || return 0
    bindkey -M emacs ' ' __easycd_space 2>/dev/null || true
    bindkey -M viins ' ' __easycd_space 2>/dev/null || true
    return 0
}

__easycd_bind
