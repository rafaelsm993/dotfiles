import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / 'apps/keymap-sheet'

class KeymapModules(unittest.TestCase):
    def test_shared_persistence_is_not_owned_by_settings(self):
        self.assertTrue((APP / 'storage.py').is_file())
        names = {n.name for n in ast.parse((APP / 'settings.py').read_text()).body
                 if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        self.assertTrue({'_read', '_replace', 'ValidationError', 'ConflictError', 'SaveError'}.isdisjoint(names))

    def test_mangohud_is_an_independent_protocol_module(self):
        self.assertTrue((APP / 'mangohud.py').is_file())
        tree = ast.parse((APP / 'mangohud.py').read_text())
        imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
        self.assertFalse(any(isinstance(n, ast.ImportFrom) and n.module == 'settings' for n in imports))
        names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertTrue({'load_mangohud', 'save_mangohud', 'capture_mangohud'} <= names)
