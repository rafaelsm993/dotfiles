"""Curses selection wizard. Pure model; never installs or writes a journal.

Inject the authoritative catalog resolver from setup.py. run_wizard returns a
reviewed decision; only action == 'start' authorizes the caller to run phases.
"""
import curses
import textwrap
import os
import sys

PAGES = ('Welcome', 'Platform and tools', 'Applications', 'Configurations',
         'Projects', 'Appearance', 'Remove apps and extras', 'Review')
# Why each scripts/remove-desktop.txt package goes (what replaces it).
REMOVAL_REASONS = {
    'micro': 'terminal editor; Neovim replaces it',
    'cachyos-micro-settings': "CachyOS's settings for micro",
    'alacritty': 'terminal; WezTerm replaces it',
    'firefox': 'browser; Vivaldi replaces it',
    'meld': 'diff tool; Neovim diff replaces it',
    'shelly': 'graphical package manager; pacman/yay are used',
    'flameshot': 'screenshots; Swash replaces it',
}
EXTRAS = {
    'feature:hermes': 'Hermes Agent: install it, then restore a backup (FILES drive or a zip you point to) '
                      'or set it up fresh (nothing is removed)',
    'feature:loginactivate': 'Themed login screen (SDDM) from the next boot; never restarts your session',
}
FOOTER = ('j/k move | g/G top/bottom | Ctrl-d/u half page | Space toggle | o open/close group | '
          'h/l or Esc/Enter back/next page | q save/exit')
HALF_PAGE = 10
TOKYO_NIGHT = {'mode': 'tokyo', 'surface': '#1a1b26', 'on_surface': '#c0caf5', 'primary': '#7aa2f7',
               'secondary': '#bb9af7', 'error': '#f7768e'}
ROLES = ('surface', 'on_surface', 'primary', 'secondary', 'error')
# Attributes used by render(); interact() swaps in palette colours when the terminal has them.
THEME = {'normal': 0, 'selected': curses.A_REVERSE, 'header': curses.A_BOLD, 'footer': curses.A_BOLD}


def _hex(value):
    return isinstance(value, str) and len(value) == 7 and value[0] == '#' and all(
        c in '0123456789abcdefABCDEF' for c in value[1:])


def load_palette(runtime=None, home=None):
    """Same source order as WezTerm: the published palette, else the live Noctalia
    export (fresh installs, before the dotfiles exist), else Tokyo Night."""
    import json
    import re
    from pathlib import Path
    runtime = Path(runtime or os.environ.get('XDG_RUNTIME_DIR') or '/nonexistent')
    home = Path(home or Path.home())
    try:
        data = json.loads((runtime / 'dotfiles-palette.json').read_text())
        if data.get('mode') in ('noctalia', 'tokyo') and all(_hex(data.get(role)) for role in ROLES):
            return {key: data[key] for key in ('mode',) + ROLES}
    except (OSError, ValueError, AttributeError):
        pass
    try:
        live = any(runtime.glob('noctalia-wayland-*'))
        export = (home / '.config/hypr/noctalia.lua').read_text() if live else ''
    except OSError:
        export = ''
    found = {role: '#' + value.lower() for role, value in
             re.findall(r'local (\w+) = "rgb\(([0-9a-fA-F]{6})\)"', export)}
    if all(role in found for role in ROLES):
        return dict({role: found[role] for role in ROLES}, mode='noctalia')
    return dict(TOKYO_NIGHT)


def xterm256(color):
    """Nearest xterm-256 index (colour cube or grey ramp) for a #rrggbb colour."""
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    levels = (0, 95, 135, 175, 215, 255)
    best = None
    for index in range(216):
        cube = (levels[index // 36], levels[index // 6 % 6], levels[index % 6])
        distance = sum((a - b) ** 2 for a, b in zip(cube, rgb))
        if best is None or distance < best[0]:
            best = (distance, 16 + index)
    for step in range(24):
        grey = 8 + 10 * step
        distance = sum((grey - c) ** 2 for c in rgb)
        if distance < best[0]:
            best = (distance, 232 + step)
    return best[1]


def _contrast_text(color):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return '#000000' if 0.2126 * r + 0.7152 * g + 0.0722 * b > 140 else '#ffffff'


def apply_palette(screen, palette):
    """Filled-background selection in the palette's primary colour; plain attributes
    stay in place on terminals without 256 colours."""
    try:
        curses.start_color()
        if curses.COLORS < 256:
            return
        pairs = {'normal': (palette['on_surface'], palette['surface']),
                 'selected': (_contrast_text(palette['primary']), palette['primary']),
                 'header': (palette['primary'], palette['surface']),
                 'footer': (palette['secondary'], palette['surface'])}
        for number, (name, (fg, bg)) in enumerate(pairs.items(), 1):
            curses.init_pair(number, xterm256(fg), xterm256(bg))
            THEME[name] = curses.color_pair(number) | (curses.A_BOLD if name in ('header', 'footer') else 0)
        screen.bkgd(' ', curses.color_pair(1))
    except curses.error:
        pass


def menu_key(key, cursor, count):
    """Small menus: j/k/g/G move; l or Enter accepts the row; q/h/Esc save and exit."""
    if key in ('j', 'DOWN'):
        return min(count - 1, cursor + 1), None
    if key in ('k', 'UP'):
        return max(0, cursor - 1), None
    if key == 'g':
        return 0, None
    if key == 'G':
        return count - 1, None
    if key in ('l', 'ENTER'):
        return cursor, cursor
    if key in ('q', 'Q', 'h', 'ESC'):
        return cursor, 'save'
    return cursor, None
MACHINES = {'pc': ('desktop', 'This PC (bare-metal desktop)'),
            'vm': ('desktop', 'Test VM (desktop + SSH from the host + guest tools)'),
            'wsl': ('wsl', 'WSL inside Windows'),
            'windows': ('windows', 'This PC (native Windows, fish in MSYS2)')}


class WizardModel:
    def __init__(self, items, resolver, *, repo, profile, screen_theme='rei',
                 existing_run=False, catalog_loader=None, machine=None, drive=None, installed=None,
                 resume_page=None):
        self.resume_page = resume_page if resume_page is not None else len(PAGES) - 1
        self.drive = drive or ('unknown', '')
        self.installed = installed
        self.existing_run = existing_run
        self.catalog_loader = catalog_loader
        self.items = list(items)
        self.resolver = resolver
        self.repo = str(repo)
        self.profile = profile
        self.screen_theme = screen_theme
        self.choices = {}
        self.cleanup_confirmed = False
        self.page = 0
        self.cursor = 0
        self.expanded = set()
        self.message = ''
        self._skip_absent_removals()
        self.machine = machine or ('wsl' if profile == 'wsl' else 'pc')
        self.detected = self.machine
        self._guest_tools(self.machine == 'vm')

    def removable(self):
        """Removal candidates actually installed now (all of them when not probed)."""
        rows = [x for x in self.items if x['kind'] == 'remove']
        if self.installed is None:
            return rows
        # Asked once per package: rows() runs on every keypress, and pacman -Q per
        # package per redraw made this page lag (most visibly in a VM).
        cache = self.__dict__.setdefault('_installed_now', {})
        for x in rows:
            name = x['id'].split(':', 1)[1]
            if name not in cache:
                cache[name] = bool(self.installed(name))
        return [x for x in rows if cache[x['id'].split(':', 1)[1]]]

    def _skip_absent_removals(self):
        present = {x['id'] for x in self.removable()}
        for item in self.items:
            if item['kind'] == 'remove' and item['id'] not in present:
                self.choices[item['id']] = False

    def _guest_tools(self, wanted):
        if any(x['id'] == 'feature:vmguest' for x in self.items):
            self.choices['feature:vmguest'] = wanted

    def choose_machine(self, machine):
        profile = MACHINES[machine][0]
        if profile != self.profile and self.catalog_loader is not None:
            cursor = self.cursor
            self.change_profile(profile, self.catalog_loader)
            self.cursor = cursor
        self.machine = machine
        self._guest_tools(machine == 'vm')

    def selected(self):
        return set(self.resolver(self.items, self.choices)['selected'])

    def toggle(self, identifier):
        if identifier.startswith('machine:'):
            self.choose_machine(identifier.split(':', 1)[1])
            return
        if identifier.startswith('profile:') and self.catalog_loader is not None:
            self.change_profile(identifier.split(':', 1)[1], self.catalog_loader)
            return
        if identifier.startswith('theme:'):
            self.screen_theme = identifier.split(':', 1)[1]
            return
        if identifier == 'action:confirm-cleanup':
            self.cleanup_confirmed = not self.cleanup_confirmed
            return
        if identifier.startswith('group:'):
            category = identifier.split(':', 1)[1]
            children = [x for x in self.items if x['id'].startswith('config:' + category + '/') and not x['required']]
            value = not all(x['id'] in self.selected() for x in children)
            for child in children:
                self.choices[child['id']] = value
            self.cleanup_confirmed = False
            return
        item = next(x for x in self.items if x['id'] == identifier)
        if not item['required']:
            self.choices[identifier] = identifier not in self.selected()
            self.cleanup_confirmed = False
        self.message = self.explanation(identifier)

    def explanation(self, identifier):
        item = next(x for x in self.items if x['id'] == identifier)
        reasons = []
        if item['required']:
            reasons.append('Required platform dependency; cannot deselect')
        if item['requires']:
            reasons.append('Requires: ' + ', '.join(item['requires']))
        return '; '.join(reasons)

    def change_profile(self, profile, catalog):
        self.items = list(catalog(profile))
        self.profile = profile
        self.choices.clear()
        self.cleanup_confirmed = False
        self.page = self.cursor = 0
        self.expanded.clear()
        self._skip_absent_removals()

    def rows(self):
        def row(identifier, label):
            return dict(id=identifier, label=label)
        if self.page == 0:
            rows = ([row('action:resume', 'Resume saved setup (re-probe actual conditions)')] if self.existing_run else [])
            rows.append(row('action:new', 'New setup (nothing runs until Start)'))
            if self.catalog_loader is not None:
                # MSYS2 can only run the windows profile, and Linux can't run it: offer the same platform.
                on_windows = 'windows' in (self.detected, self.profile)
                rows.extend(row('machine:' + key, 'Installing on: ' + label + (' (detected)' if key == self.detected else ''))
                            for key, (_, label) in MACHINES.items() if (key == 'windows') == on_windows)
            return rows
        if self.page == 1:
            platform = [x for x in self.items if x['kind'] in ('package', 'tool')]
            required = [x for x in platform if x['required']]
            rows = [x for x in platform if not x['required']]
            if required:
                rows.append(row('info:required', f'+ {len(required)} required packages, always installed '
                                '(the base system; listed on Review)'))
            return rows
        if self.page == 2:
            return [x for x in self.items if x['kind'] == 'app']
        if self.page == 3:
            result = []
            configs = [x for x in self.items if x['kind'] == 'config']
            for category in sorted({x['id'].split(':', 1)[1].split('/')[0] for x in configs}):
                result.append(row('group:' + category, ('v ' if category in self.expanded else '> ') + category +
                                  ' (o to ' + ('close' if category in self.expanded else 'open') + ')'))
                if category in self.expanded:
                    result.extend(x for x in configs if x['id'].startswith('config:' + category + '/'))
            return result
        if self.page == 4:
            rows = [x for x in self.items if x['kind'] == 'project' or x['id'] == 'feature:projects']
            if any(x['id'] == 'feature:repos' for x in self.items):
                rows.append(row('feature:repos', 'Your GitHub repositories, private ones too: sign in to GitHub '
                                'during setup, then pick which to clone'))
            return rows
        if self.page == 5:
            # Login-screen/wallpaper presets exist only on the desktop profile.
            if self.profile != 'desktop':
                return []
            return [row('theme:' + name, name) for name in ('rei', 'anime-sea', 'moon-wreck', 'berserk')]
        if self.page == 6:
            rows = [row('info:remove', 'REMOVE APPS this setup replaces (only ones installed now)')]
            present = self.removable()
            if present and any(x['id'] == 'feature:cleanup' for x in self.items):
                rows.append(row('feature:cleanup', 'Remove the checked apps below'))
                rows.extend(row(x['id'], 'Remove ' + x['id'].split(':', 1)[1] + ': ' +
                                REMOVAL_REASONS.get(x['id'].split(':', 1)[1], 'not used by this setup'))
                            for x in present)
                rows.append(row('action:confirm-cleanup', 'Yes, really remove them (pacman checks dependencies '
                                'first; personal files and settings are kept)'))
            else:
                rows.append(row('info:nothing', 'Nothing to remove: none of the listed apps are installed'))
            extras = [row(x['id'], EXTRAS.get(x['id'], x['label'])) for x in self.items if x['id'] in EXTRAS]
            if extras:
                rows.append(row('info:extras', 'EXTRAS (off unless you turn them on; Space toggles)'))
                rows.extend(extras)
            return rows
        return [row('action:start', 'Start selected setup'), row('action:back', 'Back to choices'),
                row('action:save', 'Save without installing')] + [
                    row('review:' + x['id'], self.review_line(x)) for x in self.items if x['id'] in self.selected()]

    def review_line(self, item):
        action = {'config': 'Configure', 'remove': 'Remove' if self.cleanup_confirmed else 'Removal NOT authorized',
                  'project': 'Prepare project'}.get(item['kind'], 'Install/enable')
        return action + ': ' + item['id'] + ('; ' + self.explanation(item['id']) if item['requires'] else '')

    def is_selected(self, identifier):
        if identifier.startswith('machine:'):
            return identifier == 'machine:' + self.machine
        if identifier.startswith('profile:'):
            return identifier == 'profile:' + self.profile
        if identifier.startswith('theme:'):
            return identifier == 'theme:' + self.screen_theme
        if identifier == 'action:confirm-cleanup':
            return self.cleanup_confirmed
        if identifier.startswith('group:'):
            children = [x['id'] for x in self.items if x['id'].startswith('config:' + identifier[6:] + '/')]
            return bool(children) and all(x in self.selected() for x in children)
        return identifier in self.selected()

    def decision(self, action):
        return dict(action=action, schema=1, repo=self.repo, profile=self.profile, machine=self.machine,
                    choices=dict(self.choices), selected=sorted(self.selected()), page=self.page,
                    screen_theme=self.screen_theme, cleanup_confirmed=self.cleanup_confirmed)

    def _has_choices(self, page):
        """Welcome and Review always show; any other page only when it has something to toggle."""
        if page in (0, len(PAGES) - 1):
            return True
        current = self.page
        self.page = page
        try:
            rows = self.rows()
        finally:
            self.page = current
        return any(not r['id'].startswith(('info:', 'action:', 'review:')) for r in rows)

    def _turn(self, step):
        """Move one page forward (+1) or back (-1), skipping pages with nothing to choose."""
        page = self.page + step
        while 0 < page < len(PAGES) - 1 and not self._has_choices(page):
            page += step
        self.page, self.cursor = page, 0

    def key(self, key):
        rows = self.rows()
        current = rows[self.cursor]['id'] if rows else ''
        group = current.startswith('group:')
        if key == 'j':
            key = 'DOWN'
        elif key == 'k':
            key = 'UP'
        elif key == 'o':
            if not group:
                return None
            key = 'LEFT' if current[6:] in self.expanded else 'RIGHT'
        elif key == 'l':
            key = 'ENTER'
        elif key == 'h':
            if self.page == 0:
                return None
            key = 'ESC'
        if key in ('g', 'G', 'CTRL_D', 'CTRL_U'):
            last = max(0, len(rows) - 1)
            self.cursor = {'g': 0, 'G': last, 'CTRL_D': min(last, self.cursor + HALF_PAGE),
                           'CTRL_U': max(0, self.cursor - HALF_PAGE)}[key]
            return None
        if key in ('q', 'Q'):
            return self.decision('save')
        if key == 'ESC':
            if self.page == 0:
                return self.decision('save')
            self._turn(-1)
        elif key in ('DOWN', 'UP'):
            self.cursor = max(0, min(len(rows) - 1, self.cursor + (1 if key == 'DOWN' else -1)))
        elif key in ('RIGHT', 'LEFT') and rows and rows[self.cursor]['id'].startswith('group:'):
            category = rows[self.cursor]['id'][6:]
            if key == 'RIGHT':
                self.expanded.add(category)
            else:
                self.expanded.discard(category)
        elif key == 'SPACE' and rows:
            identifier = rows[self.cursor]['id']
            if not identifier.startswith(('action:', 'review:', 'info:')) or identifier == 'action:confirm-cleanup':
                self.toggle(identifier)
        elif key == 'ENTER':
            if self.page == 0 and rows and rows[self.cursor]['id'] == 'action:resume':
                self.page, self.cursor = self.resume_page, 0  # back where you left off
                return None
            if self.page == 0 and rows and rows[self.cursor]['id'].startswith('profile:'):
                self.toggle(rows[self.cursor]['id'])
                return None
            if self.page == 0 and rows and rows[self.cursor]['id'].startswith('machine:'):
                self.toggle(rows[self.cursor]['id'])  # pick it, then continue like New setup
            if self.page < len(PAGES) - 1:
                self._turn(1)
            elif rows:
                action = rows[self.cursor]['id']
                if action == 'action:back':
                    self.page = 0
                    self._turn(1)   # first page with a choice
                elif action in ('action:start', 'action:save'):
                    return self.decision(action.split(':')[1])
        return None


def render(screen, model):
    """Filled selected rows and bold focused row; safe even on tiny terminals."""
    height, width = screen.getmaxyx()
    screen.erase()
    def write(y, text, attr=0):
        if 0 <= y < height and width > 1:
            try:
                screen.addnstr(y, 0, text, width - 1, attr)
            except curses.error:
                pass  # Terminal can shrink between size query and draw.
    write(0, f'{model.page + 1}/{len(PAGES)} {PAGES[model.page]} - {model.profile} ({model.machine})', THEME['header'])
    context = (model.repo + ' | Enter on a machine picks it; Enter on New setup continues') if model.page == 0 else (
        'Existing preset is preserved unless changed; only Rei provides animated locking.' if model.page == 5 else
        'Nothing is removed unless you also tick "Yes, really remove them".' if model.page == 6 else
        'Manual auth/session checkpoints; resume with ./bootstrap.sh --resume' if model.page == 7 else '')
    write(1, context)
    if model.page == 0 and model.drive[1]:
        warn = model.drive[0] in ('wrong-fs', 'elsewhere', 'readonly')
        write(2, ('! ' if warn else '') + model.drive[1], THEME['header'] if warn else THEME['footer'])
    rows = model.rows()
    footer_lines = textwrap.wrap(FOOTER, max(1, width - 1))
    footer_top = max(4, height - len(footer_lines))
    budget = max(1, footer_top - 5)
    entries = []
    focus_start = 0
    for index, item in enumerate(rows):
        attr = THEME['selected'] if model.is_selected(item['id']) else THEME['normal']
        if index == model.cursor:
            focus_start = len(entries)
            attr |= curses.A_BOLD | curses.A_UNDERLINE
        for line in textwrap.wrap(item['label'], max(1, width - 1)) or ['']:
            entries.append((line, attr))
    offset = max(0, focus_start - budget + 1)
    for y, (line, attr) in enumerate(entries[offset:offset + budget], 3):
        write(y, line.ljust(max(1, width - 1)), attr)
    message = model.message
    if rows and rows[model.cursor]['id'] in {x['id'] for x in model.items}:
        message = model.explanation(rows[model.cursor]['id']) or message
    write(footer_top - 1, message)
    for y, line in enumerate(footer_lines, footer_top):
        write(y, line, THEME['footer'])
    screen.refresh()


def read_key(screen):
    """One key press. ESC followed at once by more bytes is a terminal reply (cursor position
    ESC[12;1R, focus ESC[I) or an unknown key sequence: swallowed whole, returns None."""
    key = screen.get_wch()
    if key != '\x1b':
        return key
    screen.timeout(30)
    try:
        screen.get_wch()
    except curses.error:
        return key        # nothing followed: a real Esc
    else:
        while True:
            try:
                screen.get_wch()
            except curses.error:
                return None
    finally:
        screen.timeout(-1)


class UIUnavailable(ValueError):
    """Use explicit non-interactive selection or a supported terminal."""


def interact(screen, model):
    apply_palette(screen, load_palette())
    screen.keypad(True)
    curses.set_escdelay(25)
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    keys = {curses.KEY_UP: 'UP', curses.KEY_DOWN: 'DOWN',
            curses.KEY_RIGHT: 'RIGHT', curses.KEY_LEFT: 'LEFT',
            curses.KEY_ENTER: 'ENTER', '\n': 'ENTER', '\r': 'ENTER',
            '\x1b': 'ESC', ' ': 'SPACE', '\x04': 'CTRL_D', '\x15': 'CTRL_U'}
    while True:
        render(screen, model)
        try:
            pressed = read_key(screen)
        except curses.error:
            continue
        if pressed is None or pressed == curses.KEY_RESIZE:
            continue
        decision = model.key(keys.get(pressed, pressed))
        if decision is not None:
            return decision


def _action_menu(screen, title, options, body=()):
    """Title, then as much of body (newest last) as fits, then the menu, which always shows."""
    apply_palette(screen, load_palette())
    screen.keypad(True)
    cursor = 0
    while True:
        height, width = screen.getmaxyx()
        screen.erase()
        lines = textwrap.wrap(title, max(1, width - 1))
        room = max(0, height - len(lines) - len(options) - 1)
        shown = list(body)[-room:] if room else []
        lines += shown
        for y, text in enumerate(lines + [label for _, label in options] + ['j/k choose | l/Enter accept | q save/exit']):
            if y >= height:
                break
            attr = THEME['selected'] | curses.A_BOLD if y == len(lines) + cursor else THEME['normal']
            try:
                screen.addnstr(y, 0, text, max(0, width - 1), attr)
            except curses.error:
                pass
        screen.refresh()
        key = read_key(screen)
        if key is None:
            continue
        names = {curses.KEY_DOWN: 'DOWN', curses.KEY_UP: 'UP', curses.KEY_ENTER: 'ENTER',
                 '\n': 'ENTER', '\r': 'ENTER', '\x1b': 'ESC'}
        cursor, choice = menu_key(names.get(key, key), cursor, len(options))
        if choice == 'save':
            return 'save'
        if choice is not None:
            return options[choice][0]


def failure_action(task_id, title=None, lines=(), log=None, undo=False):
    """Call AFTER Runner.run returns 1, outside the backend's terminal lifetime."""
    head = f'Step failed: {title or task_id} ({task_id})'
    body = [f'Full log: {log}' if log else 'Last lines of its output:']
    body += ['  ' + line for line in lines] + ['']
    options = [('retry', 'Retry this step')]
    if undo:
        options.append(('undo', f'Undo this step (by hand: ./bootstrap.sh --undo {task_id})'))
    options += [('back', 'Back to choices'),
               ('save', 'Save and exit (resume later: ./bootstrap.sh --resume)')]
    try:
        return curses.wrapper(_action_menu, head, options, body)
    except (KeyboardInterrupt, curses.error):
        return 'save'


def checkpoint_action(message):
    """Continue means re-probe, never assume auth/login/reboot has happened."""
    try:
        return curses.wrapper(_action_menu, message,
                              [('continue', 'Continue checks'), ('save', 'Save and exit; ./bootstrap.sh --resume')])
    except (KeyboardInterrupt, curses.error):
        return 'save'


def run_wizard(model):
    """Return start/save decision with terminal restored before any backend work.

    Cancellation never creates a running journal. Caller may save selections, but
    must not interpret an interrupted/save result as installation authorization.
    """
    if not os.environ.get('TERM') or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise UIUnavailable('interactive setup requires a TTY and TERM; use --non-interactive or open a terminal')
    try:
        return curses.wrapper(interact, model)
    except KeyboardInterrupt:
        return dict(model.decision('save'), interrupted=True)
    except curses.error as error:
        raise UIUnavailable('terminal does not support curses; no installation started') from error
