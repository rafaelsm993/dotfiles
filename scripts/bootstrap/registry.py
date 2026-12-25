#!/usr/bin/python3
"""Read modules.toml: the single description of every bootstrap step.

fish:   registry.py phases <profile>   -> step ids in run order
        registry.py opt-in             -> opt-in step ids
"""
from dataclasses import dataclass, fields
from pathlib import Path
import sys
import tomllib

PROFILES = ('desktop', 'wsl', 'windows')


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    why: str
    backend: str
    profiles: tuple
    owner: str | None = None
    opt_in: bool = False
    rerun: bool = False
    depends: tuple = ()
    system: bool = False
    interactive: bool = False
    guided: bool = False  # after the system steps, one screen each: Step i of N, Next / Skip
    reboot: str | None = None  # what only applies after a reboot; the end of the run offers one  # needs the real terminal (curses picker, sign-in): run without a log
    home: tuple = ()
    undo_note: str | None = None
    verify: tuple = ()        # commands that must all exit 0 ({home}, {repo})
    verify_each: tuple = ()   # one command per selected row ({row}, {home}, {repo})
    inputs: tuple = ()        # repo files the step reads besides its own lists
    reads: tuple = ()         # other selection kinds it consults: config or all


class Registry:
    def __init__(self, steps):
        self.steps = {s.id: s for s in steps}
        self.order = [s.id for s in steps]

    def step(self, ident):
        return self.steps[ident]

    def phases(self, profile):
        return [i for i in self.order if profile in self.steps[i].profiles]

    def opt_in(self):
        return {i for i, s in self.steps.items() if s.opt_in}

    def rerun(self):
        return frozenset(i for i, s in self.steps.items() if s.rerun)

    def dependencies(self):
        return {i: s.depends for i, s in self.steps.items() if s.depends}

    def owners(self):
        return {i: s.owner for i, s in self.steps.items() if s.owner}

    def backends(self):
        return {i: s.backend for i, s in self.steps.items()}


def load(path=Path(__file__).with_name('modules.toml')):
    with open(path, 'rb') as handle:
        rows = tomllib.load(handle).get('step', [])
    known = {f.name for f in fields(Step)}
    steps, seen = [], set()
    for row in rows:
        unknown = set(row) - known
        if unknown:
            raise ValueError(f"{row.get('id', '?')}: unknown keys {sorted(unknown)}")
        step = Step(**dict(row, profiles=tuple(row['profiles']), depends=tuple(row.get('depends', ())),
                           home=tuple(row.get('home', ())),
                           verify=tuple(tuple(argv) for argv in row.get('verify', ())),
                           verify_each=tuple(row.get('verify_each', ())), inputs=tuple(row.get('inputs', ())),
                           reads=tuple(row.get('reads', ()))))
        if step.id in seen:
            raise ValueError(f'{step.id}: declared twice')
        if set(step.profiles) - set(PROFILES):
            raise ValueError(f'{step.id}: unknown profile in {step.profiles}')
        missing = [d for d in step.depends if d not in seen]
        if missing:
            raise ValueError(f'{step.id}: depends on {missing}, which must be declared earlier')
        seen.add(step.id)
        steps.append(step)
    return Registry(steps)


def main(argv):
    reg = load()
    if argv[:1] == ['phases'] and len(argv) == 2 and argv[1] in PROFILES:
        print(' '.join(reg.phases(argv[1])))
    elif argv == ['opt-in']:
        print(' '.join(i for i in reg.order if i in reg.opt_in()))
    else:
        print('usage: registry.py phases ' + '|'.join(PROFILES) + ' | opt-in', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
