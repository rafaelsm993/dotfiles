#!/usr/bin/python3
"""One menu on the terminal for the fish phases; prints the chosen key.

  menu.py TEXT key=label [key=label ...]

Same look and keys as the setup wizard (j/k, Enter, q). It draws on /dev/tty,
so `set choice (menu.py ...)` in fish still shows it. Exit 130 when closed
with q/Esc/Ctrl+C. Tests and scripts answer through ask_choice in lib.fish
(DOTFILES_ANSWER_<id>), never through this file.
"""
import curses
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import setup_ui  # noqa: E402


def parse(argv):
    if len(argv) < 2 or not all('=' in arg for arg in argv[1:]):
        raise SystemExit('usage: menu.py TEXT key=label [key=label ...]')
    return argv[0], [tuple(arg.split('=', 1)) for arg in argv[1:]]


def main(argv=None):
    text, options = parse(sys.argv[1:] if argv is None else argv)
    result = os.dup(1)
    tty = os.open('/dev/tty', os.O_RDWR)
    os.dup2(tty, 0)
    os.dup2(tty, 1)
    try:
        choice = curses.wrapper(setup_ui._action_menu, text, options)
    except (KeyboardInterrupt, curses.error):
        choice = 'save'
    if choice == 'save':
        return 130
    os.write(result, (choice + '\n').encode())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
