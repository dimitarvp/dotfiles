source $HOME/.zsh/vendor/async.zsh
# fzf-tab runs fzf at every Tab with more than one choice: only where fzf is installed
((${+commands[fzf]})) && source $HOME/.zsh/vendor/fzf-tab/fzf-tab.zsh

export ZSH_AUTOSUGGEST_BUFFER_MAX_SIZE='32'
export ZSH_AUTOSUGGEST_USE_ASYNC=1
ZSH_AUTOSUGGEST_MANUAL_REBIND=1

source $HOME/.zsh/vendor/zsh-autosuggestions.zsh
source $HOME/.zsh/vendor/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
