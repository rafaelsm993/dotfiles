"""Record every step's verifier probes and task inputs/selection on fixed fake paths.

python3 -B tests/python/verifier_golden.py > tests/fixtures/verifier-golden.json
The golden file freezes behaviour across refactors of setup_tasks.py.
"""
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/bootstrap'))
sys.dont_write_bytecode = True


def snapshot(probe_code=0, fields=('probes',)):
    import setup
    import setup_tasks
    result = {}
    env = {'XDG_STATE_HOME': '/h/.local/state', 'XDG_CONFIG_HOME': '/h/.config'}
    for name in ('DOTFILES_OBS_CONFIG_ROOT', 'DOTFILES_VIVALDI_PROFILE'):
        env[name] = ''
    with patch.dict(os.environ, env):
        os.environ.pop('DOTFILES_OBS_CONFIG_ROOT')
        os.environ.pop('DOTFILES_VIVALDI_PROFILE')
        for profile in ('desktop', 'wsl'):
            items = setup.catalog(ROOT, profile)
            selection = [i['id'] for i in items]  # everything: every step is built
            data = dict(profile=profile, selection=selection, screen_theme='rei', tasks={}, cleanup_confirmed=True)
            calls = []

            def probe(argv):
                calls.append(list(argv))
                return probe_code
            tasks = setup_tasks.build_tasks(ROOT, data, Path('/state/selection.json'), probe_backend=probe,
                                            home=Path('/h'), system_root=Path('/r'))
            for task in tasks:
                del calls[:]
                task.verify()
                text = json.dumps(dict(probes=calls, inputs=list(task.inputs), selection=list(task.selection),
                                       depends=list(task.depends)))
                record = json.loads(text.replace(str(ROOT), '{repo}'))
                result[f'{profile}:{task.id}'] = {k: record[k] for k in fields}
    return result


if __name__ == '__main__':
    print(json.dumps(dict(ok=snapshot(0, ('probes', 'inputs', 'selection', 'depends')),
                          fail=snapshot(1)), indent=1, sort_keys=True))
