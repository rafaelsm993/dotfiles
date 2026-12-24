"""obs-replay: OBS control over obs-websocket 5, tested against an in-process fake OBS."""
import base64
import hashlib
import importlib.machinery
import importlib.util
import json
import subprocess
import re
import socket
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


def load_script(name, relative):
    loader = importlib.machinery.SourceFileLoader(name, str(ROOT / relative))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _read(conn, n):
    data = b''
    while len(data) < n:
        chunk = conn.recv(n - len(data))
        if not chunk:
            raise ConnectionError
        data += chunk
    return data


def _recv(conn):
    head = _read(conn, 2)
    n = head[1] & 0x7F
    if n == 126:
        n = struct.unpack('!H', _read(conn, 2))[0]
    mask = _read(conn, 4)
    return json.loads(bytes(b ^ mask[i % 4] for i, b in enumerate(_read(conn, n))))


def _send(conn, payload):
    data = json.dumps(payload).encode()
    head = bytes([0x81, len(data)]) if len(data) < 126 else bytes([0x81, 126]) + struct.pack('!H', len(data))
    conn.sendall(head + data)


def _b64sha(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


class FakeObs(threading.Thread):
    """One-connection obs-websocket server. responses[requestType] is a dict, a callable(data), or an Exception."""

    def __init__(self, responses, password='secret'):
        super().__init__(daemon=True)
        self.responses, self.password, self.calls = responses, password, []
        self.server = socket.create_server(('127.0.0.1', 0))
        self.port = self.server.getsockname()[1]
        self.start()

    def run(self):
        conn, _ = self.server.accept()
        self.server.close()
        with conn:
            request = b''
            while b'\r\n\r\n' not in request:
                request += conn.recv(1024)
            key = re.search(rb'Sec-WebSocket-Key: (\S+)', request)[1].decode()
            accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            conn.sendall(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                          f'Sec-WebSocket-Accept: {accept}\r\n\r\n').encode())
            _send(conn, {'op': 0, 'd': {'rpcVersion': 1, 'authentication': {'challenge': 'c', 'salt': 's'}}})
            identify = _recv(conn)
            if identify['d'].get('authentication') != _b64sha(_b64sha(self.password + 's') + 'c'):
                conn.sendall(bytes([0x88, 2]) + struct.pack('!H', 4009))
                return
            _send(conn, {'op': 2, 'd': {'negotiatedRpcVersion': 1}})
            while True:
                try:
                    message = _recv(conn)['d']
                except ConnectionError:
                    return
                data = message.get('requestData') or {}
                self.calls.append((message['requestType'], data))
                answer = self.responses.get(message['requestType'], {})
                answer = answer(data) if callable(answer) else answer
                status = {'result': True, 'code': 100}
                if isinstance(answer, Exception):
                    status, answer = {'result': False, 'code': 600, 'comment': str(answer)}, None
                _send(conn, {'op': 7, 'd': {'requestType': message['requestType'], 'requestId': message['requestId'],
                                            'requestStatus': status, 'responseData': answer}})


def scene_responses(names, kinds=('ffmpeg_source', 'vkcapture-source')):
    return {'GetSceneList': {'scenes': [{'sceneName': name} for name in names]},
            'GetInputKindList': {'inputKinds': list(kinds)},
            'GetInputList': {'inputs': []},
            'GetVideoSettings': {'baseWidth': 1920, 'baseHeight': 1080},
            'CreateInput': {'sceneItemId': 7}}


class ObsReplayClient(unittest.TestCase):
    def setUp(self):
        self.client = load_script('obs_replay', 'config/apps/obs/.local/bin/obs-replay')
        self.notes = []
        patcher = patch.object(self.client, 'notify', side_effect=lambda msg, urgent=False: self.notes.append(msg))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_authenticates_and_toggles_recording(self):
        obs = FakeObs({'ToggleRecord': {'outputActive': True}})
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            self.client.record(connection)
        self.assertEqual(obs.calls, [('ToggleRecord', {})])
        self.assertEqual(self.notes, ['Recording started'])

    def test_wrong_password_is_refused(self):
        obs = FakeObs({})
        with self.assertRaises(self.client.ObsError):
            self.client.ObsSocket(obs.port, 'wrong')

    def test_failed_request_raises_with_obs_comment(self):
        obs = FakeObs({'ToggleRecord': RuntimeError('no output')})
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            with self.assertRaisesRegex(self.client.ObsError, 'no output'):
                connection.call('ToggleRecord')

    def test_websocket_config_requires_enabled_server(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'plugin_config/obs-websocket/config.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'server_enabled': False, 'server_port': 4455, 'server_password': 'pw'}))
            with self.assertRaisesRegex(self.client.ObsError, 'bootstrap.fish'):
                self.client.websocket_config(folder)
            path.write_text(json.dumps({'server_enabled': True, 'auth_required': True,
                                        'server_port': 4456, 'server_password': 'pw'}))
            self.assertEqual(self.client.websocket_config(folder), (4456, 'pw'))

    def test_setup_creates_a_fitted_gameplay_scene_once(self):
        obs = FakeObs(scene_responses(['Scene']))
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            self.assertTrue(self.client.ensure_gameplay(connection))
        created = [d for name, d in obs.calls if name == 'CreateInput']
        self.assertEqual([(d['sceneName'], d['inputName'], d['inputKind']) for d in created],
                         [('Gameplay', 'Game Capture', 'vkcapture-source')])
        transform = [d['sceneItemTransform'] for n, d in obs.calls if n == 'SetSceneItemTransform']
        self.assertEqual(transform[0]['boundsType'], 'OBS_BOUNDS_SCALE_INNER')  # letterbox, never stretch
        self.assertIn(('SetCurrentProgramScene', {'sceneName': 'Gameplay'}), obs.calls)
        obs = FakeObs(scene_responses(['Scene', 'Gameplay']))
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            self.assertFalse(self.client.ensure_gameplay(connection))
        self.assertEqual([n for n, _ in obs.calls], ['GetSceneList'])

    def test_setup_needs_the_capture_plugin(self):
        obs = FakeObs(scene_responses(['Scene'], kinds=['ffmpeg_source']))
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            with self.assertRaisesRegex(self.client.ObsError, 'bootstrap.fish'):
                self.client.ensure_gameplay(connection)

    def test_replay_arms_an_inactive_buffer_without_saving(self):
        obs = FakeObs({'GetReplayBufferStatus': {'outputActive': False}})
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            self.assertIsNone(self.client.replay(connection, poll=0))
        names = [name for name, _ in obs.calls]
        self.assertIn('StartReplayBuffer', names)
        self.assertNotIn('SaveReplayBuffer', names)
        self.assertIn('Replay buffer started', self.notes[-1])

    def test_replay_saves_quietly_and_names_the_clip(self):
        with tempfile.TemporaryDirectory() as folder:
            written = Path(folder) / 'Instant Replay Recording 2026-12-18 12-00-00.mp4'
            state = {'saved': None}

            def save(_):
                written.write_bytes(b'clip')
                state['saved'] = str(written)
                return {}

            obs = FakeObs({
                'GetReplayBufferStatus': {'outputActive': True},
                'GetLastReplayBufferReplay': lambda _: ({'savedReplayPath': state['saved']} if state['saved']
                                                        else RuntimeError('no replay yet')),
                'SaveReplayBuffer': save,
            })
            with self.client.ObsSocket(obs.port, 'secret') as connection:
                path = self.client.replay(connection, poll=0)
            self.assertEqual(Path(path).name, 'Instant Replay 2026-12-18 12-00-00.mp4')
            self.assertTrue(Path(path).is_file())
            self.assertFalse(written.exists())
            self.assertNotIn('SetCurrentProgramScene', [n for n, _ in obs.calls])  # no scene switch
            self.assertEqual(self.notes, ['Instant replay saved: Instant Replay 2026-12-18 12-00-00.mp4'])

    def test_clip_names_never_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            taken = Path(folder) / 'Instant Replay 2026-12-18 12-00-00.mp4'
            taken.write_bytes(b'old')
            fresh = Path(folder) / 'Instant Replay Recording 2026-12-18 12-00-00.mp4'
            fresh.write_bytes(b'new')
            self.assertEqual(self.client.tidy_replay_name(fresh), fresh)
            self.assertEqual(taken.read_bytes(), b'old')
            plain = Path(folder) / 'Something.mp4'
            self.assertEqual(self.client.tidy_replay_name(plain), plain)

    def test_cli_rejects_unknown_commands(self):
        with patch('sys.stderr'):
            self.assertEqual(self.client.main(['dance']), 2)


class ObsConfigure(unittest.TestCase):
    def setUp(self):
        self.configure = load_script('obs_configure', 'apps/obs/configure.py')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / 'obs-studio'
        self.profile = self.root / 'basic/profiles/Untitled'
        self.profile.mkdir(parents=True)
        (self.root / 'user.ini').write_text('[Basic]\nProfile=Untitled\nProfileDir=Untitled\n')
        (self.profile / 'basic.ini').write_text(
            '\ufeff[Output]\nMode=Simple\nFilenameFormatting=%CCYY-%MM-%DD %hh-%mm-%ss\n\n'
            '[SimpleOutput]\nFilePath=/home/user/Videos\nRecRB=false\nRecRBTime=30\nRecRBPrefix=Replay\n\n'
            '[AdvOut]\nRecEncoder=none\nRecFilePath=/home/user\nRecFormat2=hybrid_mp4\n\n'
            '[Hotkeys]\nOBSBasic.SaveReplayBuffer={"bindings":[]}\n')
        (self.profile / 'recordEncoder.json').write_text('{"ffmpeg_opts": "keep"}')
        self.ws = self.root / 'plugin_config/obs-websocket/config.json'
        self.ws.parent.mkdir(parents=True)
        self.ws.write_text(json.dumps({'first_load': False, 'server_enabled': False, 'auth_required': True,
                                       'server_port': 4455, 'server_password': 'keep-me'}))
        self.drm = Path(folder.name) / 'drm'
        for node, vendor, vram in (('renderD128', '0x1002', 17095983104), ('renderD129', '0x1002', 536870912)):
            (self.drm / node / 'device').mkdir(parents=True)
            (self.drm / node / 'device/vendor').write_text(vendor + '\n')
            (self.drm / node / 'device/mem_info_vram_total').write_text(f'{vram}\n')

    def ini(self):
        return self.configure.load_ini(self.profile / 'basic.ini')

    def test_pins_vaapi_replay_buffer_names_and_websocket_idempotently(self):
        changed = self.configure.configure(self.root, self.drm)
        self.assertIn('AdvOut.RecEncoder', changed)
        ini = self.ini()
        self.assertEqual(ini['Output']['Mode'], 'Advanced')
        self.assertEqual(ini['Output']['FilenameFormatting'], 'Recording %CCYY-%MM-%DD %hh-%mm-%ss')
        self.assertEqual(ini['SimpleOutput']['RecRBPrefix'], 'Instant Replay')
        for key, value in (('RecType', 'Standard'), ('RecEncoder', 'ffmpeg_vaapi_tex'), ('RecRB', 'true'),
                           ('RecRBTime', '20'), ('RecRBSize', '512'), ('RecFilePath', '/home/user/Videos'),
                           ('RecFormat2', 'hybrid_mp4')):
            self.assertEqual(ini['AdvOut'][key], value)
        self.assertEqual(ini['Hotkeys']['OBSBasic.SaveReplayBuffer'], '{"bindings":[]}')
        encoder = json.loads((self.profile / 'recordEncoder.json').read_text())
        self.assertEqual(encoder, {'ffmpeg_opts': 'keep', 'vaapi_device': '/dev/dri/renderD128', 'rate_control': 'CBR',
                                   'bitrate': 20000, 'keyint_sec': 2, 'profile': 100, 'bf': 0})
        ws = json.loads(self.ws.read_text())
        self.assertEqual((ws['server_enabled'], ws['server_password'], ws['first_load']), (True, 'keep-me', False))
        self.assertEqual(self.ws.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.configure.configure(self.root, self.drm), [])

    def test_without_a_vaapi_gpu_keeps_simple_mode_but_enables_the_buffer(self):
        (self.drm / 'renderD128/device/vendor').write_text('0x10de\n')
        (self.drm / 'renderD129/device/vendor').write_text('0x10de\n')
        with redirect_stdout(StringIO()) as out:
            self.configure.configure(self.root, self.drm)
        self.assertIn('no AMD/Intel GPU', out.getvalue())
        ini = self.ini()
        self.assertEqual(ini['Output']['Mode'], 'Simple')
        self.assertEqual((ini['SimpleOutput']['RecRB'], ini['SimpleOutput']['RecRBTime']), ('true', '20'))
        self.assertEqual(json.loads((self.profile / 'recordEncoder.json').read_text()), {'ffmpeg_opts': 'keep'})

    def test_generates_a_password_only_when_missing(self):
        self.ws.write_text(json.dumps({'server_password': ''}))
        self.configure.configure(self.root, self.drm)
        self.assertGreaterEqual(len(json.loads(self.ws.read_text())['server_password']), 24)

    def test_check_is_read_only_and_passes_only_once_configured(self):
        before = (self.profile / 'basic.ini').read_bytes()
        with redirect_stdout(StringIO()):
            self.assertFalse(self.configure.check(self.root, self.drm))
            self.assertEqual((self.profile / 'basic.ini').read_bytes(), before)
            self.configure.configure(self.root, self.drm)
            self.assertTrue(self.configure.check(self.root, self.drm))

    def test_the_wizard_verifier_command_exists(self):
        # setup_tasks runs: configure.py --check --config-root <root>
        script = Path(__file__).resolve().parents[2] / 'apps/obs/configure.py'
        result = subprocess.run(['/usr/bin/python3', '-B', str(script), '--check', '--config-root', str(self.root)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn('unrecognized arguments', result.stderr)

    def test_refuses_without_a_profile(self):
        (self.root / 'user.ini').write_text('[General]\n')
        with self.assertRaisesRegex(SystemExit, 'launch OBS once'):
            self.configure.configure(self.root, self.drm)


class RecordingOverlayState(unittest.TestCase):
    def setUp(self):
        self.overlay = load_script('obs_rec_overlay', 'config/apps/obs/.local/bin/obs-rec-overlay')
        self.client = self.overlay.client

    def test_label_shows_elapsed_time_or_pause(self):
        self.assertEqual(self.overlay.label({'outputActive': True, 'outputDuration': 83_400}), '● REC  01:23')
        self.assertEqual(self.overlay.label({'outputActive': True, 'outputDuration': 3_723_000}), '● REC  1:02:03')
        self.assertEqual(self.overlay.label({'outputActive': True, 'outputPaused': True, 'outputDuration': 5000}),
                         '❚❚ PAUSED  00:05')
        self.assertIsNone(self.overlay.label({'outputActive': False}))

    def test_watch_follows_obs_and_hides_when_obs_goes_away(self):
        obs = FakeObs({'GetRecordStatus': {'outputActive': True, 'outputDuration': 1000}})
        attempts = []

        def connect():
            attempts.append(1)
            if len(attempts) == 1:
                raise self.client.ObsError('OBS is not running')
            return self.client.ObsSocket(obs.port, 'secret')

        watch = self.overlay.RecordingWatch(connect, retry_seconds=0)
        self.assertIsNone(watch.poll())             # OBS not running yet: hidden, no traceback
        self.assertEqual(watch.poll(), '● REC  00:01')
        watch.connection.sock.shutdown(socket.SHUT_RDWR)  # OBS quits
        self.assertIsNone(watch.poll())
        self.assertIsNone(watch.connection)



class ObsDesktopWiring(unittest.TestCase):
    def test_binds_are_in_hyprland_and_the_keymap_sheet(self):
        build = load_script('keymap_build', 'apps/keymap-sheet/build.py')
        index = {(e['app'], e['key']): e['description'] for e in build.build_index(ROOT)}
        self.assertIn('OBS: start/stop recording', index[('Hyprland', 'SHIFT + ALT + F1')])
        self.assertIn('OBS: save instant replay', index[('Hyprland', 'SHIFT + ALT + F2')])
        config = (ROOT / 'config/desktop/hypr/.config/hypr/hyprland.lua').read_text()
        self.assertEqual(len(re.findall(r'"SHIFT \+ ALT \+ F[12]"', config)), 2)

    def test_login_starts_obs_in_the_tray_with_the_buffer_and_the_overlay(self):
        config = (ROOT / 'config/desktop/hypr/.config/hypr/hyprland.lua').read_text()
        start = config[config.index('hl.on("hyprland.start"'):]
        start = start[:start.index('end)')]
        self.assertIn('--startreplaybuffer --minimize-to-tray', start)
        self.assertIn('obs-rec-overlay', start)

    def test_launcher_arms_replay_buffer_and_matches_the_flatpak_export(self):
        exec_line = next(line for line in (ROOT / 'config/apps/obs/.local/share/applications/com.obsproject.Studio.desktop')
                         .read_text().splitlines() if line.startswith('Exec='))
        self.assertTrue(exec_line.endswith(' --startreplaybuffer'))
        export = Path('/mnt/FILES/Apps/flatpak/exports/share/applications/com.obsproject.Studio.desktop')
        if export.is_file():
            upstream = next(line for line in export.read_text().splitlines() if line.startswith('Exec='))
            self.assertEqual(exec_line, upstream + ' --startreplaybuffer')


if __name__ == '__main__':
    unittest.main()