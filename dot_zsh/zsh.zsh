# disable ctrl+s, ctrl+q
setopt no_flow_control

export LANG=en_US.UTF-8
export LC_ALL=en_US.UTF-8
export LC_TIME=en_US.UTF-8

setopt rm_star_silent

fpath+=${ZDOTDIR:-$HOME}/.zsh_functions

# Suggest from history first, then from completion engine.
export ZSH_AUTOSUGGEST_STRATEGY=(history completion)

# Emacs keys in every shell. Without this line zsh picks vi keys whenever
# EDITOR or VISUAL names vim at start-up, and a shell started from inside
# another one (chezmoi cd, a plain zsh) inherits both.
bindkey -e

# Word navigation keybindings (cross-terminal: Alacritty, Ghostty, iTerm2)
# Alt+Arrow for word navigation - bind multiple escape sequences for compatibility
bindkey '^[[1;3D' backward-word # Alt+Left (xterm-style, most terminals)
bindkey '^[[1;3C' forward-word  # Alt+Right (xterm-style, most terminals)
bindkey '^[^[[D' backward-word  # ESC+Left (fallback)
bindkey '^[^[[C' forward-word   # ESC+Right (fallback)

# Word deletion
bindkey '^[^?' backward-kill-word # Alt+Backspace
bindkey '^[[3;5~' kill-word       # Ctrl+Delete

# Ctrl+L: the screen and the scrollback go, the way `clear` does it; the plain
# widget only moves the old lines into the scrollback
clear-screen-and-scrollback() {
	print -rn -- $'\e[H\e[2J\e[3J' >$TTY
	zle .reset-prompt
}
zle -N clear-screen-and-scrollback
bindkey '^L' clear-screen-and-scrollback

# Delete, Home and End: zsh binds them in no keymap by itself (macOS adds
# them in /etc/zshrc, Arch ships no such file), so the keys did nothing at
# the prompt. Home and End arrive as ^[[H and ^[[F, or as ^[OH and ^[OF from
# a terminal in application cursor mode.
for keymap in emacs viins vicmd; do
	bindkey -M $keymap '^[[3~' delete-char
	bindkey -M $keymap '^[[H' beginning-of-line
	bindkey -M $keymap '^[[F' end-of-line
	bindkey -M $keymap '^[OH' beginning-of-line
	bindkey -M $keymap '^[OF' end-of-line
done
unset keymap
