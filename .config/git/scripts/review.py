#!/usr/bin/env python3
"""An interactive, fullscreen TUI for reviewing a range of git commits.

This is a Python port of ``scripts/review.sh``.  It walks over every commit in
the given revision range, showing the commit metadata for the selected commit
plus an in-TUI stat view.  Diffs are rendered with ``delta``/``less`` by
default, or inside the TUI when ``--no-external-diff`` is passed.  Only the
standard library is used (``curses`` is the only "external" dependency, and it
ships with CPython).
"""

from __future__ import annotations

import argparse
import curses
import locale
import shlex
import shutil
import subprocess
import sys

# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------

MODE_COMMIT = "commit"
MODE_DIFF = "diff"
MODE_STAT = "stat"
MODE_HELP = "help"


# ---------------------------------------------------------------------------
# Argument parsing / git helpers
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="git review",
        usage=(
            "git review [-h] [--no-tests] [--no-markdown] [--no-external-diff] "
            "<revision> [git flags...]"
        ),
        description="Review a range of git commits.",
        epilog=(
            "examples:\n"
            "  $ git review main..HEAD --no-tests\n"
            "  $ git review main\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument("revision", nargs="?", help="revision range to review")
    parser.add_argument(
        "--no-tests",
        "--ignore-tests",
        action="store_true",
        dest="no_tests",
        help="exclude golang test files from the review",
    )
    parser.add_argument(
        "--no-markdown",
        "--no-md",
        action="store_true",
        dest="no_markdown",
        help="exclude markdown files from the review",
    )
    parser.add_argument(
        "--no-external-diff",
        action="store_false",
        dest="external_diff",
        default=True,
        help="render diffs inside the TUI instead of delta/less",
    )
    return parser


def parse_args(argv: list[str]) -> tuple[str | None, list[str], list[str], bool]:
    """Parse the CLI, forwarding any unknown flag on to git.

    Returns ``(revision, flags, patterns, external_diff)``.
    """
    parser = build_parser()
    namespace, flags = parser.parse_known_args(argv)

    patterns: list[str] = []
    if namespace.no_tests:
        patterns.append(":(exclude)*_test.go")
    if namespace.no_markdown:
        patterns.append(":(exclude)*.md")

    return namespace.revision, list(flags), patterns, namespace.external_diff


def run_git(args: list[str], check: bool = True) -> str:
    """Run ``git <args>`` and return stdout, exiting on failure."""
    proc = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        errors="replace",
    )
    if check and proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit(proc.returncode)
    return proc.stdout


def is_blank(line: list[tuple[str, int]]) -> bool:
    return all(not text for text, _ in line)


# ---------------------------------------------------------------------------
# The application
# ---------------------------------------------------------------------------


class ReviewApp:
    def __init__(
        self,
        commits: list[str],
        commitlogs: list[tuple[str, str, str]],
        revision: str,
        patterns: list[str],
        external_diff: bool,
    ) -> None:
        self.commits = commits
        self.commitlogs = commitlogs
        self.revision = revision
        self.patterns = patterns
        self.external_diff = external_diff

        self.index = 0
        self.mode = MODE_COMMIT
        self.scroll = 0
        self.body_height = 1
        self.list_page = 1

        self.colors: dict[str, int] = {}
        self._cache: dict[tuple[str, str], list[list[tuple[str, int]]]] = {}
        self._remotes: set[str] | None = None
        self.stdscr: curses.window | None = None

    # -- lifecycle ---------------------------------------------------------

    def __call__(self, stdscr: curses.window):
        return self.run(stdscr)

    def run(self, stdscr: curses.window) -> None:
        self.stdscr = stdscr
        try:
            self.setup_screen()
        except curses.error:
            # Fall back to a bare terminal if colour / cursor setup fails.
            self.colors = {}

        try:
            self.loop()
        finally:
            self.teardown_screen()

    def setup_screen(self) -> None:
        try:
            locale.setlocale(locale.LC_ALL, "")
        except locale.Error:
            pass

        self.stdscr.keypad(True)
        try:
            curses.curs_set(0)
        except curses.error:
            pass

        try:
            self.init_colors()
        except curses.error:
            self.colors = {}

    def teardown_screen(self) -> None:
        try:
            curses.curs_set(1)
        except curses.error:
            pass

    def init_colors(self) -> None:
        curses.start_color()
        try:
            curses.use_default_colors()
        except curses.error:
            pass

        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_YELLOW, -1)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
        curses.init_pair(4, curses.COLOR_RED, -1)
        curses.init_pair(5, curses.COLOR_MAGENTA, -1)
        curses.init_pair(6, curses.COLOR_WHITE, -1)
        curses.init_pair(7, curses.COLOR_WHITE, curses.COLOR_BLUE)
        curses.init_pair(8, curses.COLOR_CYAN, curses.COLOR_BLUE)
        curses.init_pair(9, curses.COLOR_GREEN, curses.COLOR_BLUE)
        curses.init_pair(10, curses.COLOR_RED, curses.COLOR_BLUE)
        curses.init_pair(11, curses.COLOR_YELLOW, curses.COLOR_BLUE)

        self.colors = {
            "normal": 0,
            "accent": curses.color_pair(1),
            "dim": curses.color_pair(1) | curses.A_DIM,
            "hash": curses.color_pair(2) | curses.A_BOLD,
            "added": curses.color_pair(3),
            "removed": curses.color_pair(4),
            "hunk": curses.color_pair(5),
            "highlight": curses.color_pair(7) | curses.A_BOLD,
            "title": curses.color_pair(7) | curses.A_BOLD,
            "key": curses.color_pair(2) | curses.A_BOLD,
            # Git-style ref decoration colours.
            "head": curses.color_pair(1),
            "branch": curses.color_pair(3) | curses.A_BOLD,
            "remote": curses.color_pair(4),
            "tag": curses.color_pair(2),
            # Decoration colours that read on the selected row's blue bar.
            "hl_head": curses.color_pair(8) | curses.A_BOLD,
            "hl_branch": curses.color_pair(9) | curses.A_BOLD,
            "hl_remote": curses.color_pair(10) | curses.A_BOLD,
            "hl_tag": curses.color_pair(11) | curses.A_BOLD,
        }

    def A(self, name: str) -> int:
        """Return the attribute for a named style, with a bold fallback."""
        if name in self.colors:
            return self.colors[name]
        if name in ("title", "highlight", "hash", "key", "branch", "hl_branch"):
            return curses.A_BOLD
        return 0

    # -- event loop --------------------------------------------------------

    def loop(self) -> None:
        while True:
            self.draw()
            try:
                ch = self.stdscr.getch()
            except KeyboardInterrupt:
                break
            if ch == -1:
                continue
            if not self.handle_key(ch):
                break

    def handle_key(self, ch: int) -> bool:
        if ch == curses.KEY_RESIZE:
            return True
        if self.mode == MODE_COMMIT:
            return self.handle_commit_key(ch)
        return self.handle_overlay_key(ch)

    def handle_commit_key(self, ch: int) -> bool:
        if ch == ord("q"):
            return False
        if ch in (ord("n"), ord("j"), curses.KEY_DOWN):
            self.move(1)
        elif ch in (ord("p"), ord("k"), curses.KEY_UP):
            self.move(-1)
        elif ch in (ord("g"), curses.KEY_HOME):
            self.index = 0
            self.scroll = 0
        elif ch in (ord("G"), curses.KEY_END):
            self.index = len(self.commits) - 1
            self.scroll = 0
        elif ch == 4:  # ctrl+d: page down through the commit list
            self.move(self.list_page)
        elif ch == 21:  # ctrl+u: page up through the commit list
            self.move(-self.list_page)
        elif ch == ord("d"):
            self.open_diff()
        elif ch == ord("s"):
            self.mode = MODE_STAT
            self.scroll = 0
        elif ch in (ord("h"), ord("?")):
            self.mode = MODE_HELP
            self.scroll = 0
        return True

    def handle_overlay_key(self, ch: int) -> bool:
        if ch in (ord("q"), 27):  # q or escape closes the overlay
            self.mode = MODE_COMMIT
            self.scroll = 0
        elif ch in (ord("j"), curses.KEY_DOWN):
            self.scroll += 1
        elif ch in (ord("k"), curses.KEY_UP):
            self.scroll -= 1
        elif ch in (ord(" "), curses.KEY_NPAGE) or (
            self.mode == MODE_DIFF and ch in (ord("d"), 4)
        ):
            self.scroll += self.body_height
        elif ch == curses.KEY_PPAGE or (
            self.mode == MODE_DIFF and ch in (ord("u"), 21)
        ):
            self.scroll -= self.body_height
        elif ch in (ord("g"), curses.KEY_HOME):
            self.scroll = 0
        elif ch in (ord("G"), curses.KEY_END):
            self.scroll = 1 << 30
        elif ch == ord("n"):
            self.move(1)
        elif ch == ord("p"):
            self.move(-1)
        return True

    def move(self, delta: int) -> None:
        # Clamp instead of wrapping, matching the shell script.
        self.index = min(max(self.index + delta, 0), len(self.commits) - 1)
        self.scroll = 0

    # -- diff handling -----------------------------------------------------

    def open_diff(self) -> None:
        if self.external_diff:
            self.run_external_diff()
        else:
            self.mode = MODE_DIFF
            self.scroll = 0

    @staticmethod
    def pick_pager() -> str:
        if shutil.which("delta"):
            return (
                "delta "
                "--no-gitconfig "
                "--side-by-side "
                "--paging always "
                "--navigate "
                "--line-numbers "
                "--line-numbers-left-format '{nm:<3}│' "
                "--line-numbers-right-format '{np:<3}│' "
            )
        if shutil.which("less"):
            return "less -R"
        return "cat"

    def run_external_diff(self) -> None:
        commit = self.commits[self.index]
        show = ["git", "show", commit, "--", *self.patterns]
        command = " ".join(shlex.quote(part) for part in show)
        command += " | " + self.pick_pager()

        # Leave the curses screen, run the pager, then restore the TUI.
        curses.def_prog_mode()
        curses.endwin()
        try:
            subprocess.run(command, shell=True)
        except OSError as exc:  # pragma: no cover - defensive
            sys.stderr.write(f"error: could not run pager: {exc}\n")
        finally:
            curses.reset_prog_mode()
            try:
                self.stdscr.refresh()
            except curses.error:
                pass

    # -- content -----------------------------------------------------------

    def meta_lines(self) -> list[list[tuple[str, int]]]:
        commit = self.commits[self.index]
        key = ("meta", commit)
        if key not in self._cache:
            self._cache[key] = self.style_git_output(run_git(["log", "-1", commit]))
        return self._cache[key]

    def diff_lines(self) -> list[list[tuple[str, int]]]:
        commit = self.commits[self.index]
        key = ("diff", commit)
        if key not in self._cache:
            out = run_git(["show", commit, "--", *self.patterns])
            self._cache[key] = self.style_git_output(out, diff=True)
        return self._cache[key]

    def stat_lines(self) -> list[list[tuple[str, int]]]:
        key = ("stat", self.revision)
        if key not in self._cache:
            out = run_git(["show", "--stat", self.revision])
            self._cache[key] = self.style_git_output(out)
        return self._cache[key]

    def commit_line_segments(self, line: str) -> list[tuple[str, int]]:
        """Colour a ``commit <hash> (<refs>)`` line the way git does."""
        prefix = "commit "
        commit_hash, _, tail = line[len(prefix) :].partition(" ")
        segments: list[tuple[str, int]] = [
            (prefix, self.A("hash")),
            (commit_hash, self.A("hash")),
        ]
        if not tail:
            return segments

        segments.append((" ", self.A("normal")))
        if tail.startswith("("):
            close = tail.find(")")
            if close != -1:
                segments.extend(self.decoration_segments(tail[1:close], False))
                remainder = tail[close + 1 :]
                if remainder:
                    segments.append((remainder, self.A("normal")))
                return segments
        segments.append((tail, self.A("normal")))
        return segments

    def style_git_output(
        self, text: str, diff: bool = False
    ) -> list[list[tuple[str, int]]]:
        lines: list[list[tuple[str, int]]] = []
        normal = self.A("normal")

        for line in text.split("\n"):
            if line.startswith("commit "):
                lines.append(self.commit_line_segments(line))
            elif line.startswith(("Author:", "Date:", "Merge:")):
                prefix, _, rest = line.partition(":")
                lines.append([(prefix + ":", self.A("accent")), (rest, normal)])
            elif diff and line.startswith("diff --git"):
                lines.append([(line, normal | curses.A_BOLD)])
            elif diff and line.startswith(
                (
                    "index ",
                    "new file",
                    "deleted file",
                    "similarity index",
                    "rename ",
                    "old mode",
                    "new mode",
                )
            ):
                lines.append([(line, self.A("dim"))])
            elif diff and line.startswith("--- "):
                lines.append([(line, self.A("removed"))])
            elif diff and line.startswith("+++ "):
                lines.append([(line, self.A("added"))])
            elif diff and line.startswith("@@"):
                lines.append([(line, self.A("hunk"))])
            elif diff and line.startswith("+"):
                lines.append([(line, self.A("added"))])
            elif diff and line.startswith("-"):
                lines.append([(line, self.A("removed"))])
            elif diff and line.startswith("\\"):
                lines.append([(line, self.A("dim"))])
            else:
                lines.append([(line, normal)])

        while lines and is_blank(lines[-1]):
            lines.pop()
        return lines

    def help_lines(self) -> list[list[tuple[str, int]]]:
        accent = self.A("accent") | curses.A_BOLD
        key = self.A("key")
        normal = self.A("normal")
        dim = self.A("dim")

        lines: list[list[tuple[str, int]]] = []

        def add(segs: list[tuple[str, int]]) -> None:
            lines.append(segs)

        add([("", normal)])
        add([("  Review a range of git commits.", accent)])
        add([("", normal)])
        add([("  Usage", accent)])
        add(
            [
                (
                    "    git review <revision> [--no-tests] [--no-markdown] "
                    "[--no-external-diff] [git flags...]",
                    normal,
                )
            ]
        )
        add([("", normal)])
        add([("  Flags", accent)])
        add(
            [
                ("    --no-tests, --ignore-tests", key),
                ("  exclude golang test files", dim),
            ]
        )
        add(
            [("    --no-markdown, --no-md", key), ("      exclude markdown files", dim)]
        )
        add(
            [
                ("    --no-external-diff", key),
                ("          render diffs in the TUI", dim),
            ]
        )
        add(
            [
                ("    -h, --help", key),
                ("                  print this help message", dim),
            ]
        )
        add([("", normal)])
        add([("  Keys", accent)])
        add([("    j / n / down", key), ("      move down (next commit)", dim)])
        add([("    k / p / up", key), ("        move up (previous commit)", dim)])
        add([("    g / G", key), ("             jump to first / last commit", dim)])
        add([("    ^d / ^u", key), ("            page through the commit list", dim)])
        add([("    d", key), ("                 show the commit diff", dim)])
        add([("    d/^d u/^u", key), ("         page the diff view", dim)])
        add([("    s", key), ("                 show the revision stat", dim)])
        add([("    h / ?", key), ("             show this help", dim)])
        add([("    q", key), ("                 quit / close the current view", dim)])
        add([("", normal)])

        return lines

    # -- rendering ---------------------------------------------------------

    def wrap_lines(
        self, logical: list[list[tuple[str, int]]], width: int
    ) -> list[list[tuple[str, int]]]:
        width = max(1, width)
        out: list[list[tuple[str, int]]] = []

        for segs in logical:
            expanded = [(text.expandtabs(4), attr) for text, attr in segs]
            cur: list[tuple[str, int]] = []
            cur_len = 0
            for text, attr in expanded:
                while text:
                    space = width - cur_len
                    if space <= 0:
                        out.append(cur)
                        cur = []
                        cur_len = 0
                        space = width
                    piece = text[:space]
                    text = text[space:]
                    if piece:
                        cur.append((piece, attr))
                        cur_len += len(piece)
            out.append(cur)

        return out

    def body_lines(self, width: int) -> list[list[tuple[str, int]]]:
        if self.mode == MODE_DIFF:
            logical = self.diff_lines()
        elif self.mode == MODE_STAT:
            logical = self.stat_lines()
        elif self.mode == MODE_HELP:
            logical = self.help_lines()
        else:
            logical = self.meta_lines()
        return self.wrap_lines(logical, width)

    def hline(self, y: int, width: int) -> None:
        try:
            self.stdscr.attron(self.A("dim"))
            self.stdscr.hline(y, 0, curses.ACS_HLINE, width)
            self.stdscr.attroff(self.A("dim"))
        except curses.error:
            pass

    def safe_addstr(
        self, y: int, x: int, text: str, attr: int = 0, max_width: int | None = None
    ) -> None:
        if not text:
            return
        if max_width is not None:
            text = text[: max(0, max_width - x)]
            if not text:
                return
        try:
            self.stdscr.addstr(y, x, text, attr)
        except curses.error:
            pass

    def list_height(self, height: int) -> int:
        return max(1, min(len(self.commits), (height - 4) // 2))

    def draw(self) -> None:
        self.stdscr.erase()
        height, width = self.stdscr.getmaxyx()

        if height < 6 or width < 20:
            self.safe_addstr(0, 0, "terminal too small", 0, width)
            self.stdscr.refresh()
            return

        list_h = self.list_height(height)
        self.list_page = list_h
        body_top = 1 + list_h + 1
        self.body_height = max(1, height - body_top - 1)

        self.draw_title(width)
        self.draw_commit_list(1, list_h, width)
        self.hline(1 + list_h, width)
        self.draw_body(body_top, self.body_height, width)
        self.draw_footer(height - 1, width)

        self.stdscr.refresh()

    def draw_title(self, width: int) -> None:
        mode_label = {
            MODE_COMMIT: "view",
            MODE_DIFF: "diff",
            MODE_STAT: "stat",
            MODE_HELP: "help",
        }[self.mode]
        title = f" git review {self.revision}  [{mode_label}] "
        right = f" commit {self.index + 1}/{len(self.commits)} "
        self.safe_addstr(0, 0, title.ljust(width), self.A("title"), width)
        if len(right) < width:
            self.safe_addstr(0, width - len(right), right, self.A("title"), width)

    def remotes(self) -> set[str]:
        """Names of configured remotes, used to tell remote refs from branches."""
        if self._remotes is None:
            self._remotes = set(run_git(["remote"]).split())
        return self._remotes

    def decoration_segments(
        self, decoration: str, selected: bool
    ) -> list[tuple[str, int]]:
        """Colourise a git ``%D`` decoration the way ``git log`` does.

        HEAD is cyan, local branches are bold green, remote branches are red
        and tags are yellow.  ``selected`` swaps in variants painted on top of
        the selected row's blue background.
        """
        if selected:
            plain = self.A("highlight")
            head = self.A("hl_head")
            branch = self.A("hl_branch")
            remote = self.A("hl_remote")
            tag = self.A("hl_tag")
        else:
            plain = self.A("normal")
            head = self.A("head")
            branch = self.A("branch")
            remote = self.A("remote")
            tag = self.A("tag")

        remotes = self.remotes()

        def ref_style(name: str) -> int:
            """Remote-tracking refs are red, local branches bold green."""
            if "/" in name and name.split("/", 1)[0] in remotes:
                return remote
            return branch

        segments: list[tuple[str, int]] = [("(", plain)]
        for i, item in enumerate(decoration.split(", ")):
            if i:
                segments.append((", ", plain))
            if item.startswith("HEAD -> "):
                target = item[len("HEAD -> ") :]
                segments.append(("HEAD -> ", head))
                segments.append((target, ref_style(target)))
            elif item == "HEAD":
                segments.append(("HEAD", head))
            elif item.startswith("tag: "):
                segments.append((item, tag))
            elif " -> " in item:
                source, _, target = item.partition(" -> ")
                segments.append((source, ref_style(source)))
                segments.append((" -> ", plain))
                segments.append((target, ref_style(target)))
            else:
                segments.append((item, ref_style(item)))
        segments.append((")", plain))
        return segments

    def logline_segments(
        self, commit_hash: str, decoration: str, subject: str, selected: bool
    ) -> list[tuple[str, int]]:
        if selected:
            base = self.A("highlight")
            marker = self.A("highlight")
            hash_style = self.A("highlight")
            subject_style = self.A("highlight")
        else:
            base = self.A("normal")
            marker = self.A("dim")
            hash_style = self.A("hash")
            subject_style = self.A("normal")

        segments: list[tuple[str, int]] = [
            ("    ", marker),
            (commit_hash, hash_style),
        ]
        if decoration:
            segments.append((" ", base))
            segments.extend(self.decoration_segments(decoration, selected))
        if subject:
            segments.append((" " + subject, subject_style))
        return segments

    def draw_commit_list(self, top: int, height: int, width: int) -> None:
        total = len(self.commitlogs)
        first = 0
        if total > height:
            first = min(max(0, self.index - height // 2), total - height)

        for row in range(height):
            idx = first + row
            if idx >= total:
                break
            commit_hash, decoration, subject = self.commitlogs[idx]
            selected = idx == self.index
            segments = self.logline_segments(commit_hash, decoration, subject, selected)
            if selected:
                used = sum(len(text) for text, _ in segments)
                if used < width:
                    segments.append((" " * (width - used), self.A("highlight")))
            self.draw_segments(top + row, segments, width)

    def draw_body(self, top: int, height: int, width: int) -> None:
        lines = self.body_lines(width)

        max_scroll = max(0, len(lines) - height)
        if self.scroll > max_scroll:
            self.scroll = max_scroll
        if self.scroll < 0:
            self.scroll = 0

        for row in range(height):
            line_index = self.scroll + row
            if line_index >= len(lines):
                break
            self.draw_segments(top + row, lines[line_index], width)

    def draw_segments(
        self, y: int, segments: list[tuple[str, int]], width: int
    ) -> None:
        x = 0
        for text, attr in segments:
            if x >= width:
                break
            piece = text[: width - x]
            self.safe_addstr(y, x, piece, attr, width)
            x += len(piece)

    def draw_footer(self, y: int, width: int) -> None:
        if self.mode == MODE_COMMIT:
            keys = [
                ("n/j", "down"),
                ("p/k", "up"),
                ("g/G", "top/bottom"),
                ("^d/^u", "page"),
                ("d", "diff"),
                ("s", "stat"),
                ("h", "help"),
                ("q", "quit"),
            ]
        elif self.mode == MODE_DIFF:
            keys = [
                ("n/p", "next/prev commit"),
                ("j/k", "scroll"),
                ("d/^d", "page down"),
                ("u/^u", "page up"),
                ("g/G", "top/bottom"),
                ("q/esc", "close"),
            ]
        elif self.mode == MODE_HELP:
            keys = [("q/esc", "close"), ("j/k", "scroll"), ("g/G", "top/bottom")]
        else:
            keys = [
                ("n/p", "next/prev commit"),
                ("j/k", "scroll"),
                ("space/pgdn", "page"),
                ("g/G", "top/bottom"),
                ("q/esc", "close"),
            ]

        x = 1
        for key, label in keys:
            if x >= width - 1:
                break
            self.safe_addstr(y, x, key, self.A("key"), width)
            x += len(key)
            chunk = " " + label + " "
            self.safe_addstr(y, x, chunk, self.A("dim"), width)
            x += len(chunk)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write(
            "Error: One revision is required. "
            '(example: "review main..", "review main..HEAD")\n'
        )
        return 1

    revision, flags, patterns, external_diff = parse_args(argv)
    if not revision:
        sys.stderr.write("Error: no revision given\n")
        return 1

    if not sys.stdout.isatty():
        sys.stderr.write("Error: review requires an interactive terminal\n")
        return 1

    commits = run_git(
        ["log", "--reverse", "--pretty=tformat:%H", *flags, revision, "--", *patterns]
    ).splitlines()
    commitlogs = [
        tuple(line.split("\x00", 2))
        for line in run_git(
            [
                "log",
                "--reverse",
                "--pretty=format:%H%x00%D%x00%s",
                *flags,
                revision,
                "--",
                *patterns,
            ]
        ).splitlines()
        if line
    ]

    if not commits:
        sys.stderr.write(f"Error: no commits found for revision {revision!r}\n")
        return 1

    app = ReviewApp(commits, commitlogs, revision, patterns, external_diff)
    curses.wrapper(app)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
