# =============================================================================
# GNU Tools (macOS)
# =============================================================================
# ~/.zshenv already puts MacPorts' GNU names first for every shell. This file adds, for
# an interactive shell, the Homebrew copies behind them and the manual pages.
# Requires: os.zsh must be sourced first.

if is_macos && [[ -n "$HOMEBREW_PREFIX" ]]; then
  # GNU coreutils (ls, cat, cp, mv, etc.)
  if [[ -d "$HOMEBREW_PREFIX/opt/coreutils/libexec/gnubin" ]]; then
    export PATH="$HOMEBREW_PREFIX/opt/coreutils/libexec/gnubin:$PATH"
    export MANPATH="$HOMEBREW_PREFIX/opt/coreutils/libexec/gnuman:${MANPATH}"
  fi

  # GNU grep
  [[ -d "$HOMEBREW_PREFIX/opt/grep/libexec/gnubin" ]] && \
    export PATH="$HOMEBREW_PREFIX/opt/grep/libexec/gnubin:$PATH"

  # GNU tar
  [[ -d "$HOMEBREW_PREFIX/opt/gnu-tar/libexec/gnubin" ]] && \
    export PATH="$HOMEBREW_PREFIX/opt/gnu-tar/libexec/gnubin:$PATH"

  # GNU texinfo
  [[ -d "$HOMEBREW_PREFIX/opt/texinfo/bin" ]] && \
    export PATH="$HOMEBREW_PREFIX/opt/texinfo/bin:$PATH"

  # GNU names of the MacPorts ports (coreutils, grep, gnutar, ...), ahead of the Homebrew copies
  if [[ -d /opt/local/libexec/gnubin ]]; then
    export PATH="/opt/local/libexec/gnubin:$PATH"
    export MANPATH="/opt/local/libexec/gnubin/man:${MANPATH}"
  fi
fi
