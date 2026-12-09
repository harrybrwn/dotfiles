#!/bin/sh

export ZDOTDIR="$HOME/.config/zsh"

# if running bash
if [ -n "$BASH_VERSION" ]; then
    # include .bashrc if it exists
    if [ -f "$HOME/.bashrc" ]; then
      . "$HOME/.bashrc"
    fi
fi

# set PATH so it includes user's private bin if it exists
if [ -d "$HOME/bin" ] ; then
    PATH="$HOME/bin:$PATH"
fi

# set PATH so it includes user's private bin if it exists
case ":$PATH:" in
  *":${HOME}/.local/bin:"*) ;;
  *)
		export PATH="$HOME/.local/bin:$PATH"
		;;
esac


# Added by Antigravity CLI installer
export PATH="/home/harry/.local/bin:$PATH"
