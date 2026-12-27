#!/usr/bin/env python3
"""Windows Terminal: open the dotfiles fish profile by default and leave Ctrl+V to nvim/herdr.

Changes only defaultProfile and one keybinding. Leaves settings.json alone when it doesn't exist yet
(Windows Terminal writes it on first start) or isn't plain JSON (comments: you edited it by hand).
"""
import json
from pathlib import Path
import sys

PROFILE = '{9a0e6597-5e55-5cc8-b8aa-d697305da746}'  # WT's uuid5 for fragment app 'dotfiles', profile 'Fish (dotfiles)'
UNBIND = {'id': None, 'keys': 'ctrl+v'}            # "id": null unbinds; paste stays on Ctrl+Shift+V


def main(path):
    path = Path(path)
    if not path.is_file():
        print(f'{path} does not exist yet: open Windows Terminal once, then ./bootstrap.sh --only links')
        return 0
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except ValueError:
        print(f'{path} is not plain JSON: pick "Fish (dotfiles)" as the default profile in Settings by hand')
        return 0
    data['defaultProfile'] = PROFILE
    bindings = data.setdefault('keybindings', [])
    if UNBIND not in bindings:
        bindings.append(dict(UNBIND))
    path.write_text(json.dumps(data, indent=4) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1]))
