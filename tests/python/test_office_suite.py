"""LibreOffice is the declared office suite: spreadsheets open in Calc, documents in
Writer, presentations in Impress, applied through the existing MIME phase."""
import configparser
from pathlib import Path
import unittest

from test_media_player import entries, mime_defaults

APPS = {
    'libreoffice-calc.desktop': {
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',  # .xlsx
        'application/vnd.ms-excel',                                           # .xls
        'application/vnd.oasis.opendocument.spreadsheet',                     # .ods
    },
    'libreoffice-writer.desktop': {
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',  # .docx
        'application/msword',                                                       # .doc
        'application/vnd.oasis.opendocument.text',                                  # .odt
    },
    'libreoffice-impress.desktop': {
        'application/vnd.openxmlformats-officedocument.presentationml.presentation',  # .pptx
        'application/vnd.ms-powerpoint',                                              # .ppt
        'application/vnd.oasis.opendocument.presentation',                            # .odp
    },
}


class OfficeSuiteDefault(unittest.TestCase):
    def test_libreoffice_is_bootstrapped_on_desktop(self):
        self.assertIn('libreoffice-fresh', entries('packages-desktop.txt'))

    def test_office_files_open_in_the_matching_app(self):
        defaults = mime_defaults()
        for app, mimes in APPS.items():
            for mime in mimes:
                self.assertEqual(defaults.get(mime), [app], mime)

    def test_csv_stays_with_the_text_editor(self):
        self.assertNotIn('text/csv', mime_defaults(), 'CSV files are data for the editor, not Calc')

    def test_declared_types_are_ones_libreoffice_handles(self):
        for app in APPS:
            desktop = Path('/usr/share/applications') / app
            if not desktop.is_file():
                self.skipTest('libreoffice not installed on this host yet')
            parser = configparser.ConfigParser(interpolation=None)
            parser.read(desktop)
            handled = set(filter(None, parser['Desktop Entry']['MimeType'].split(';')))
            declared = {m for m, apps in mime_defaults().items() if apps == [app]}
            self.assertEqual(declared - handled, set(), app)


if __name__ == '__main__':
    unittest.main()
