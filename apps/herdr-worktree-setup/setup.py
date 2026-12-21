#!/usr/bin/env python3
"""Prepare a new Herdr worktree from its source checkout.

Repos whose tooling is untracked (tramontina-sf ignores everything except
force-app/ and manifest/) are useless as a bare worktree. On `worktree.created`
(or the manual "Set up worktree" action) this copies the listed untracked files
from the source checkout and symlinks the heavy shared folders, per rules.toml.
Existing worktree files always win; nothing is overwritten or deleted.
"""
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import tomllib

RULES = Path(os.environ.get('DOTFILES_WORKTREE_RULES', Path(__file__).with_name('rules.toml')))


def target_from_env():
    """(repo_name, source, worktree) or None when this is not a linked worktree."""
    if os.environ.get('HERDR_PLUGIN_EVENT_JSON'):
        data = json.loads(os.environ['HERDR_PLUGIN_EVENT_JSON'])['data']
        tree = data['workspace'].get('worktree') or {}
    else:
        tree = json.loads(os.environ.get('HERDR_PLUGIN_CONTEXT_JSON', '{}')).get('worktree') or {}
    if not tree.get('is_linked_worktree'):
        return None
    source, worktree = Path(tree['repo_root']), Path(tree['checkout_path'])
    if source.resolve() == worktree.resolve():
        return None
    return tree['repo_name'], source, worktree


def safe(entry):
    path = PurePosixPath(entry)
    if path.is_absolute() or '..' in path.parts or not path.parts:
        raise ValueError(f'unsafe rule entry: {entry!r} (must be relative, inside the checkout)')
    return path


def apply(rule, source, worktree):
    done, skipped = [], []
    entries = [(safe(e), 'copy') for e in rule.get('copy', [])] + [(safe(e), 'link') for e in rule.get('link', [])]
    for entry, mode in entries:
        src, dst = source / entry, worktree / entry
        if not src.exists():
            skipped.append(f'{entry} (not in source)')
            continue
        if dst.exists() or dst.is_symlink():
            skipped.append(f'{entry} (already in worktree)')
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if mode == 'link':
            dst.symlink_to(src.resolve(), target_is_directory=src.is_dir())
        elif src.is_dir():
            shutil.copytree(src, dst, symlinks=True)
        else:
            shutil.copy2(src, dst)
        done.append(f'{mode} {entry}')
    return done, skipped


def main():
    target = target_from_env()
    if target is None:
        return 0
    name, source, worktree = target
    rule = tomllib.loads(RULES.read_text()).get('repos', {}).get(name) if RULES.exists() else None
    if not rule:
        return 0
    try:
        done, skipped = apply(rule, source, worktree)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(f'{name}: prepared {worktree} from {source}')
    for line in done:
        print('  ' + line)
    for line in skipped:
        print('  skipped ' + line)
    return 0


if __name__ == '__main__':
    sys.exit(main())
