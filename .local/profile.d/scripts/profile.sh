#!/usr/bin/bash

function profile() {
	# shellcheck disable=SC1090
	source ~/.local/profile.d/lib/logging.sh 

	local flags=()
	local name=""
	local verbose=false

	declare -r BROWSER_CHROMIUM='chromium_chromium.desktop'
	declare -r BROWSER_CHROME='google-chrome.desktop'
	declare -r BROWSER_BRAVE='brave-browser.desktop'
	declare -ra CLAUDE_PLUGINS=(
		pistachio@agent-context
		slack@claude-plugins-official
	)

	function set-browser() {
		xdg-settings set default-web-browser "$1"
		log debug "Default browser set to \"$1\""
	}

	function set-git-email() {
		git config --global user.email "$1"
		log dbug "Set git email to \"$1\""
	}

	function link-github-token() {
		local dst="$HOME/.config/environment.d/03-github-token.conf"
		if [ -f "$1" ]; then
			if [ -L "${dst}" ]; then
				log i 'github token conf symlink already exists, removing it'
				rm "${dst}"
			fi
			ln -s "$1" "${dst}"
			log i "linking \"$1\" to \"${dst}\""
		elif [[ "$1" == "-" && -L "${dst}" ]]; then
			rm "${dst}"
			log i "unlinking github token"
		fi
	}

	function get-github-user() {
		declare -r github_user="$(ssh -T git@github.com | sed 's/^Hi \([^!]*\)!.*$/\1/')"
		if [[ "$github_user" == 'harrybrwn' && "$name" == 'work' ]]; then
			error "Invalid profile state. Check ssh keys and default browser \"$name\""
			return 1
		fi
	}

	function source-systemd-env() {
		local generator=/usr/lib/systemd/user-environment-generators/30-systemd-environment-d-generator
		if [ -x "${generator}" ]; then
			eval "$($generator | grep -i github)"
			export GITHUB_TOKEN
		else
			log w 'systemd environment generator not found'
		fi
	}

	function show-current-profile() {
			declare -r browser="$(xdg-settings get default-web-browser)"
			case "$browser" in
				"${BROWSER_CHROMIUM}"|"${BROWSER_CHROME}")
					name='work'
					;;
				"${BROWSER_BRAVE}"|com.brave.Browser.desktop)
					name='home'
					;;
				*)
					error "Could not deturmine profile"
					;;
			esac
			if ${verbose}; then
				get-github-user
			fi
			echo -e "${CYAN}Current Profile${NOCOL}: \"$name\""
			return 0
	}

	local CMD=''

	# parse flags
	while [ $# -gt 0 ]; do
		case "$1" in
			show)
				CMD=show
				shift
				;;
			-h|-help|--help|help)
				cat<<EOF
Usage
  profile [options...] <profile|command>

Options
  -h --help   print help message

Commands
  show    print the currently selected profile
  help    print help message

Profiles
  work
  home
EOF
				return 0
				;;
			test)
				CMD='test'
				shift
				;;
			-v|--verbose)
				verbose=true
				shift
				;;
			*)
				if [ -z "$name" ]; then
					name="$1"
					shift
				else
					echo -e "\e[031mError\e[0m: Unknown flag \"$1\"" 1>&2
					return 1
				fi
				;;
		esac
	done

	case "${CMD}" in
		show)
			show-current-profile
			return 0
			;;
		test)
			log i without date
			LOG_DATES=true log i with date
			export LOG_NOCOLORS=true
			log i without date and without colors
			export LOG_DATES=true
			log i with date and without colors
			;;
		'')
			# TODO: Show picker to select profile
			if [ -z "${name}" ]; then
				name="$(printf "home\nwork\n" | fzf --tmux)"
			fi
			;;
	esac

	# positional arguments
	case "$name" in
		work)
			log debug "Checking \$WORK_GIT_EMAIL"
			if [ -z "$WORK_GIT_EMAIL" ]; then
				error "\$WORK_GIT_EMAIL is not set"
				return 1
			fi
			if [[ -n "${WORK_GO_PRIVATE}" ]]; then
				local old
				old="$(go env GOPRIVATE)"
				go env -w GOPROXY=https://proxy.golang.org,https://riverqueue.com/goproxy,direct
				go env -w GONOSUMDB=riverqueue.com/riverpro
				go env -w GOPRIVATE="${old},${WORK_GO_PRIVATE}"
				export GOPRIVATE="${WORK_GO_PRIVATE}"
				log dbug "GOPRIVATE set to \"${WORK_GO_PRIVATE}\""
			fi
			set-browser "${BROWSER_CHROME}"
			set-git-email "${WORK_GIT_EMAIL}"
			link-github-token "${HOME}/work/ncsa/github-token.conf"
			source-systemd-env
			for p in "${CLAUDE_PLUGINS[@]}"; do
				claude plugin enable --scope user "$p"
			done
			# gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type 'nothing'
			;;
		home)
			go env -w GOPRIVATE='github.com/harrybrwn/*'
			export GOPRIVATE='github.com/harrybrwn/*'
			log debug 'GOPRIVATE set to ""'
			set-browser "${BROWSER_BRAVE}"
			set-git-email 'h@hrry.me'
			# link-github-token '-'
			link-github-token "${HOME}/.local/profile.d/env/github-token.conf"
			source-systemd-env
			unset GITHUB_TOKEN
			# gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type 'suspend'
			for p in "${CLAUDE_PLUGINS[@]}"; do
				claude plugin disable --scope user "$p"
			done
			;;
		'') # No argument
			error "Select a valid profile"
			return 1
			;;
		*)
			error "Unknown profile name \"${name}\""
			return 1
			;;
	esac

	if [ ! -f "$HOME/.ssh/profiles/$name" ]; then
		error "Could not find ssh profile \"$HOME/.ssh/profiles/$name\""
		return 1
	fi
	pushd ~/.ssh >/dev/null || return
	ln -f -s "profiles/$name" profile
	popd >/dev/null || true
	ssh -T git@github.com
	echo
	echo -e "${BOLD}${CYAN}Default Browser${NOCOL}: ${BLUE}$(xdg-settings get default-web-browser)${NOCOL}"
	echo -e "${BOLD}${CYAN}git email${NOCOL}:       ${BLUE}$(git config --global --get user.email)${NOCOL}"
	echo -e "${BOLD}${CYAN}profile set${NOCOL}:     ${BLUE}$name${NOCOL}"
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
	# file is being run as a script
	set -euo pipefail
	profile "$@"
else
	# file is being "sourced"
	:
fi

# vim: ts=2 sts=2 sw=2 noexpandtab
