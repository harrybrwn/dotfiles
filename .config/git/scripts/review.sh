#!/usr/bin/bash

set -euo pipefail

clear_screen() {
	printf "\033c"
}

clear_line() {
	printf "\r\033[K"
}

hide_cursor() {
	printf "\033[?25l"
}

show_cursor() {
	printf "\033[?25h"
}

if [ -z "${1:-}" ]; then
	echo 'Error: One revision is required. (example: "review main..", "review main..HEAD")'
	exit 1
fi

flags=()
args=()
patterns=()
declare revision=''
while [ $# -gt 0 ]; do
	case "$1" in
		--help|-h)
			echo 'Review a range of git commits.'
			echo
			echo 'Usage'
			echo '  git review <revision> [--no-tests] [git flags...]'
			echo
			echo 'Flags'
			echo '  --no-tests   exclude golang test files from the review'
			echo
			echo 'Examples'
			echo '  $ git review main..HEAD --no-tests'
			echo '  $ git review main'
			exit 0
			;;
		--ignore-tests|--no-tests)
			patterns+=(':(exclude)*_test.go')
			shift
			;;
		--no-markdown|--no-md)
			patterns+=(':(exclude)*.md')
			shift
			;;
		-*)
			flags+=("$1")
			shift
			;;
		*)
			if [ -n "${revision:-}" ]; then
				flags+=("$1")
			else
				revision="$1"
			fi
			shift
			;;
	esac
done

if [ -z "$revision" ]; then
	echo 'Error: no revision given'
	exit 1
fi

# Just a clean way to display the help message with colors.
key_legend() {
    local out="" keys label
    local dim reset
    dim=$(printf '\033[2;36m')
    reset=$(printf '\033[0m')
    while (($#)); do
        keys=$1 label=$2
        out+="${keys} ${dim}${label}${reset} "
        shift 2
    done
    printf '%s' "${out% }"
}

mapfile -t commits < <(git log --reverse --pretty='tformat:%H' "${flags[@]}" "$revision" "${args[@]}" -- "${patterns[@]}")
mapfile -t commitlogs < <(git log --reverse --oneline --no-abbrev-commit "${flags[@]}" "$revision" "${args[@]}" -- "${patterns[@]}")

i=0
do_clear=1
while [[ "$i" -lt ${#commits[@]} ]]; do
	c="${commits[$i]}"
	if ((do_clear)); then
		clear_screen
		for l in "${commitlogs[@]}"; do
			if [[ "${l}" == "${commits[$i]}"* ]]; then
				printf ' -> %s\n' "$l"
			else
				printf '    %s\n' "$l"
			fi
		done
		git log -1 "$c"
	fi
	do_clear=1
	# read -r -n 1 -p 'down (n/j) up (p/k) diff (d) quit (q) help (h): ' next_step
	hide_cursor
	# read -r -n 1 -p $"n/j \e[2;36mdown\e[0m p/k \e[2;36mup\e[0m d \e[2;36mdiff\e[0m q \e[2;36mquit\e[0m h \e[2;36mhelp\e[0m" next_step
	read -r -n 1 -p "$(key_legend n/j down p/k up d diff q quit h help)" next_step
	clear_line
	case "$next_step" in
		n|j) i=$((i+1)) ;;
		p|k) i=$((i-1)) ;;
		g)   i=0 ;;
		G)   i="${#commits[@]}"; i=$((i-1)) ;;
		d)
			# Pipe to delta to force the diff to be viewed with the pager. Without
			# this, a diff that fits into one terminal screen with be overwritten on
			# the next loop.
			git show "$c" -- "${patterns[@]}" | delta --paging always
			;;
		s)
			git show --stat "$revision"
			;;
		h|'?')
			clear_screen
			echo
			echo $'   command key     description'
			echo $'   h/?             \e[2;36mprint help message\e[0m'
			echo $'   j/n             \e[2;36mmove down\e[0m'
			echo $'   k/p             \e[2;36mmove up\e[0m'
			echo $'   d               \e[2;36mshow commit diff\e[0m'
			echo $'   q               \e[2;36mquit\e[0m'
			echo
			read -r -n 1 -p 'Press any key to continue...'
			;;
		q) echo; break ;;
		*)
			echo
			echo "Error: unknown command \"$next_step\""
			read -r -n 1 -p 'press any key to continue.'
			# break
			;;
	esac
	ncommits="${#commits[@]}"
	if ((i >= ncommits)); then
		i=$((ncommits-1))
		do_clear=0
	elif ((i < 0)); then
		i=0
		do_clear=0
	fi
done
show_cursor
