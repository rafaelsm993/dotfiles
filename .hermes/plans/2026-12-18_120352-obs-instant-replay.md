# OBS instant replay + Shift+Alt+F1/F2 — Implementation Plan

> **Execution rules:** work in `/mnt/FILES/Projects/dotfiles`, preserve the dirty worktree, TDD per task, full gate
> `./tests/run_all.sh; echo GATE_EXIT=$?` after every task. **No commits by the agent** — each "Checkpoint" line is a
> commit the user runs himself if he wants it. Never edit OBS files while OBS is running (OBS rewrites them on exit).
> Never edit Steam's `localconfig.vdf` (Steam rewrites it); launch options are set by the user in the Steam UI.

**Goal:** Shift+Alt+F1 toggles OBS recording and Shift+Alt+F2 saves the last 20 s of the game window and plays it on an
"Instant Replay" scene, reproducible from `bootstrap.fish` and listed in the keymaps app.

**Architecture:** OBS on Wayland has no global hotkeys, so both keys are **Hyprland binds** that run a small stdlib-Python
client, `obs-replay`, which talks to OBS through its built-in **obs-websocket 5** (localhost, password read from OBS's own
config). This is the video's "easy version" with one improvement from its advanced part: the replay buffer records a
dedicated **Gameplay** scene whose only source is an **obs-vkcapture Game Capture** (the hooked game window — no overlays,
no desktop), and the client does the Stream-Deck multi-action itself (save → load clip → show Instant Replay scene → wait
for the clip to end → switch back). Bootstrap installs the capture layer/plugin, enables the replay buffer and websocket,
stows the client + binds, and the keymaps app picks the binds up automatically from `hyprland.lua`.

**Stack:** OBS Studio Flatpak 33.0.3 (apps-drive installation), obs-websocket 5 (bundled), Flathub extension
`com.obsproject.Studio.Plugin.OBSVkCapture`, host `obs-vkcapture` + `lib32-obs-vkcapture` (cachyos repo, 1.5.6-3),
Hyprland Lua config, Python 3 stdlib, Fish bootstrap.

---

## Decisions (assumed — veto before execution)

- **D1 — F1 toggles.** Shift+Alt+F1 starts recording, pressing it again stops (OBS `ToggleRecord`). A start-only key
  would leave no way to stop without focusing OBS.
- **D2 — F2 = save + on-screen replay** (the video's flow). Every press keeps a new timestamped clip in `~/Videos`
  (`Replay <date>.mp4`) instead of the video's overwrite-one-`replay.mp4` trick: the client asks OBS for the saved path
  (`GetLastReplayBufferReplay`) and points the media source at it, so nothing is lost.
- **D3 — 20 s buffer, RAM cap 512 MB** (OBS default cap; at the current 6 Mbps a 20 s buffer is ≈ 15 MB, matching the
  video's "well below 100 MB").
- **D4 — Out of scope (follow-ups, not built):** per-source Branch Output/Source Record, browser stinger transition, VHS
  shader, colour correction, the paid countdown widget, game-only audio. They are polish for streaming; the Flathub
  extensions `SourceRecord`, `Shaderfilter`, `RetroEffects`, `PipeWireAudioCapture` exist if wanted later.
- **D5 — Encoder unchanged** (profile currently `SimpleOutput RecEncoder=x264`). See Risks: moving to VAAPI on the
  RX 9070 is recommended but OBS 33's Simple mode exposes no VAAPI string in its locale, so it is a separate UI step.

## Current context (read-only inspection, 2026-12-18)

- OBS: Flatpak `com.obsproject.Studio` 33.0.3, `system (apps-drive)`; permissions include `devices=all`, `shared=ipc;network`.
  Config root `~/.var/app/com.obsproject.Studio/config/obs-studio/`; `user.ini [Basic] ProfileDir=Untitled`,
  `SceneCollectionFile=Untitled.json`.
- Profile `basic/profiles/Untitled/basic.ini`: `[Output] Mode=Simple`; `[SimpleOutput] FilePath=/home/user/Videos`,
  `RecFormat2=hybrid_mp4`, `RecQuality=Small`, `RecEncoder=x264`, `RecRB=false`, `RecRBTime=20`, `RecRBSize=512`,
  `RecRBPrefix=Replay`; `[AdvOut] RecRB=false`; `[Hotkeys] OBSBasic.SaveReplayBuffer={"bindings":[]}`. Canvas 1920×1080 @60.
- Scenes: one scene `Scene` with `pipewire-screen-capture-source` "Screen Capture (PipeWire)". No hotkeys bound.
- `plugin_config/obs-websocket/config.json`: `server_enabled: false`, `auth_required: true`, `server_port: 4455`,
  password **set** (value not read into this plan).
- Not installed: `obs-vkcapture`, `lib32-obs-vkcapture` (both in `cachyos`), Flatpak `…Plugin.OBSVkCapture` (on Flathub).
- Hyprland: `hypr/.config/hypr/hyprland.lua`; no existing F1/F2 or Shift+Alt binds. Helper scripts live in
  `hypr/.config/hypr/scripts/`; user commands in `~/.local/bin` (on PATH via `uwsm/.config/uwsm/env`).
- Keymaps app: `apps/keymap-sheet/build.py` `parse_hyprland()` indexes every `hl.bind(...)` line; a trailing
  `-- comment` becomes the description. So new binds appear in the app with no app change.
- Bootstrap: phases sourced in `bootstrap.fish` line 19, ordered in `scripts/bootstrap/profiles.fish` (desktop `PHASES`
  line 24, `STOW_PACKAGES` line 23); Flatpak list `scripts/flatpak-desktop.txt`; pacman list `scripts/packages-desktop.txt`
  (sync-DB guard test `tests/python/test_media_player.py`). Fish tests `tests/test_bootstrap.fish` (`_boot` = dry-run).
- CS2: `/mnt/FILES/Games/SteamLibrary`, video config already 1280×960; launch options empty; `gamescope` was suggested
  earlier but is **not installed**.

---

## Task 1 — `obs-replay` client: websocket + auth + record (TDD)

**Files:** create `tests/python/test_obs_replay.py`, create `obs/.local/bin/obs-replay` (stow package `obs`).

**1a. RED — create `tests/python/test_obs_replay.py`:**

```python
"""obs-replay: OBS control over obs-websocket 5, tested against an in-process fake OBS."""
import base64
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import socket
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


def load_client():
    loader = importlib.machinery.SourceFileLoader('obs_replay', str(ROOT / 'obs/.local/bin/obs-replay'))
    spec = importlib.util.spec_from_loader('obs_replay', loader)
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
    """One-connection obs-websocket server. `responses[requestType]` is a dict, a callable(data), or an Exception."""

    def __init__(self, responses, password='secret'):
        super().__init__(daemon=True)
        self.responses, self.password, self.calls = responses, password, []
        self.server = socket.create_server(('127.0.0.1', 0))
        self.port = self.server.getsockname()[1]
        self.start()

    def run(self):
        conn, _ = self.server.accept()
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


class ObsReplayClient(unittest.TestCase):
    def setUp(self):
        self.client = load_client()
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
            root = Path(folder)
            path = root / 'plugin_config/obs-websocket/config.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'server_enabled': False, 'server_port': 4455, 'server_password': 'pw'}))
            with self.assertRaisesRegex(self.client.ObsError, 'bootstrap.fish --only obs'):
                self.client.websocket_config(root)
            path.write_text(json.dumps({'server_enabled': True, 'auth_required': True,
                                        'server_port': 4456, 'server_password': 'pw'}))
            self.assertEqual(self.client.websocket_config(root), (4456, 'pw'))


if __name__ == '__main__':
    unittest.main()
```

Run: `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest tests.python.test_obs_replay -v`
Expected: 4 errors, `FileNotFoundError: … obs/.local/bin/obs-replay`.

**1b. GREEN — create `obs/.local/bin/obs-replay`** (then `chmod +x obs/.local/bin/obs-replay`):

```python
#!/usr/bin/env python3
"""obs-replay — OBS controls for Hyprland keybinds (OBS has no global hotkeys on Wayland).

usage: obs-replay record   toggle recording                              (Shift+Alt+F1)
       obs-replay replay   save the last 20 s and play it on "Instant Replay" (Shift+Alt+F2)
       obs-replay setup    create the Gameplay / Instant Replay scenes if missing
"""
import base64
import fcntl
import hashlib
import json
import os
import socket
import struct
import subprocess
import sys
import time
import uuid
from pathlib import Path

CONFIG_ROOT = Path.home() / '.var/app/com.obsproject.Studio/config/obs-studio'
GAMEPLAY, REPLAY_SCENE = 'Gameplay', 'Instant Replay'
GAME_SOURCE, PLAYBACK = 'Game Capture', 'Replay Playback'
GAME_KIND = 'vkcapture-source'
GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


class ObsError(RuntimeError):
    """Anything that should end as a desktop notification instead of a traceback."""


class ObsSocket:
    """Minimal obs-websocket 5 client (RFC 6455 text frames, JSON encoding)."""

    def __init__(self, port, password, timeout=5.0):
        self.sock = socket.create_connection(('127.0.0.1', port), timeout=timeout)
        try:
            self._handshake()
            self._identify(password)
        except BaseException:
            self.sock.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.sock.close()

    def call(self, request_type, data=None):
        request_id = uuid.uuid4().hex
        self._send({'op': 6, 'd': {'requestType': request_type, 'requestId': request_id, 'requestData': data or {}}})
        while True:
            message = self._receive()
            if message.get('op') == 7 and message['d'].get('requestId') == request_id:
                break
        status = message['d']['requestStatus']
        if not status['result']:
            raise ObsError(f"{request_type} failed ({status['code']}): {status.get('comment', '')}")
        return message['d'].get('responseData') or {}

    # -- protocol -----------------------------------------------------------
    def _read(self, n):
        data = b''
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise ObsError('OBS closed the connection')
            data += chunk
        return data

    def _handshake(self):
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((
            'GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
            f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n'
            'Sec-WebSocket-Protocol: obswebsocket.json\r\n\r\n').encode())
        head = b''
        while b'\r\n\r\n' not in head:
            head += self._read(1)
        lines = head.decode('latin-1').split('\r\n')
        if lines[0].split()[1:2] != ['101']:
            raise ObsError('OBS refused the websocket upgrade: ' + lines[0])
        headers = {k.strip().lower(): v.strip() for k, _, v in (line.partition(':') for line in lines[1:] if line)}
        expected = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        if headers.get('sec-websocket-accept') != expected:
            raise ObsError('OBS sent a bad websocket accept key')

    def _identify(self, password):
        auth = self._receive()['d'].get('authentication')
        identify = {'rpcVersion': 1, 'eventSubscriptions': 0}
        if auth:
            if not password:
                raise ObsError('OBS requires a websocket password; run ./bootstrap.fish --only obs')
            secret = _b64sha(password + auth['salt'])
            identify['authentication'] = _b64sha(secret + auth['challenge'])
        self._send({'op': 1, 'd': identify})
        if self._receive().get('op') != 2:
            raise ObsError('OBS did not accept the identification')

    def _write(self, opcode, data):
        n = len(data)
        if n < 126:
            head = bytes([0x80 | opcode, 0x80 | n])
        elif n < 65536:
            head = bytes([0x80 | opcode, 0x80 | 126]) + struct.pack('!H', n)
        else:
            head = bytes([0x80 | opcode, 0x80 | 127]) + struct.pack('!Q', n)
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _send(self, payload):
        self._write(0x1, json.dumps(payload).encode())

    def _receive(self):
        parts = []
        while True:
            b0, b1 = self._read(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack('!H', self._read(2))[0]
            elif n == 127:
                n = struct.unpack('!Q', self._read(8))[0]
            mask = self._read(4) if b1 & 0x80 else None
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            opcode = b0 & 0x0F
            if opcode == 0x8:
                code = struct.unpack('!H', data[:2])[0] if len(data) >= 2 else 0
                raise ObsError(f'OBS closed the connection ({code}); wrong websocket password?')
            if opcode == 0x9:
                self._write(0xA, data)
                continue
            if opcode == 0xA:
                continue
            parts.append(data)
            if b0 & 0x80:
                return json.loads(b''.join(parts))


def _b64sha(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def websocket_config(root=None):
    path = Path(root or CONFIG_ROOT) / 'plugin_config/obs-websocket/config.json'
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        raise ObsError(f'No obs-websocket config at {path}; run ./bootstrap.fish --only obs') from None
    if not data.get('server_enabled'):
        raise ObsError('OBS websocket server is disabled; close OBS and run ./bootstrap.fish --only obs')
    password = data.get('server_password', '') if data.get('auth_required', True) else ''
    return int(data.get('server_port', 4455)), password


def connect(root=None):
    port, password = websocket_config(root)
    try:
        return ObsSocket(port, password)
    except OSError as error:
        raise ObsError(f'OBS is not running (nothing on websocket port {port})') from error


def notify(message, urgent=False):
    print(message)
    try:
        subprocess.run(['notify-send', '-a', 'OBS', '-u', 'critical' if urgent else 'normal', 'OBS', message],
                       check=False, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def record(obs):
    active = obs.call('ToggleRecord').get('outputActive')
    notify('Recording started' if active else 'Recording stopped')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    commands = {'record': record}
    if len(argv) != 1 or argv[0] not in commands:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        with connect() as obs:
            commands[argv[0]](obs)
        return 0
    except ObsError as error:
        notify(str(error), urgent=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
```

Run the 1a command → `Ran 4 tests … OK`. Gate → `GATE_EXIT=0` (Python count +4).
Checkpoint (user): `git add obs/.local/bin/obs-replay tests/python/test_obs_replay.py`.

## Task 2 — scenes (`setup`) and instant replay (`replay`) (TDD)

**2a. RED — append to class `ObsReplayClient` in `tests/python/test_obs_replay.py`:**

```python
    def scenes(self, names):
        return {'GetSceneList': {'scenes': [{'sceneName': name} for name in names]},
                'GetInputKindList': {'inputKinds': ['ffmpeg_source', 'vkcapture-source']},
                'GetInputList': {'inputs': []},
                'GetVideoSettings': {'baseWidth': 1920, 'baseHeight': 1080},
                'CreateInput': {'sceneItemId': 7}}

    def test_setup_creates_both_scenes_fitted_and_selects_gameplay(self):
        obs = FakeObs(self.scenes(['Scene']))
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            self.assertTrue(self.client.ensure_scenes(connection))
        made = [(name, data) for name, data in obs.calls if name in ('CreateScene', 'CreateInput', 'SetCurrentProgramScene')]
        self.assertEqual([d.get('sceneName') for _, d in made],
                         ['Gameplay', 'Gameplay', 'Instant Replay', 'Instant Replay', 'Gameplay'])
        game = next(d for n, d in made if n == 'CreateInput' and d['inputName'] == 'Game Capture')
        self.assertEqual(game['inputKind'], 'vkcapture-source')
        playback = next(d for n, d in made if n == 'CreateInput' and d['inputName'] == 'Replay Playback')
        self.assertTrue(playback['inputSettings']['restart_on_activate'])
        self.assertTrue(playback['inputSettings']['close_when_inactive'])
        transform = [d['sceneItemTransform'] for n, d in obs.calls if n == 'SetSceneItemTransform']
        self.assertEqual(len(transform), 2)
        self.assertEqual(transform[0]['boundsType'], 'OBS_BOUNDS_SCALE_INNER')  # letterbox, never stretch

    def test_setup_is_idempotent_and_needs_the_capture_plugin(self):
        obs = FakeObs(self.scenes(['Gameplay', 'Instant Replay']))
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            self.assertFalse(self.client.ensure_scenes(connection))
        self.assertNotIn('CreateScene', [name for name, _ in obs.calls])
        responses = self.scenes(['Scene'])
        responses['GetInputKindList'] = {'inputKinds': ['ffmpeg_source']}
        obs = FakeObs(responses)
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            with self.assertRaisesRegex(self.client.ObsError, 'bootstrap.fish'):
                self.client.ensure_scenes(connection)

    def test_replay_arms_an_inactive_buffer_without_saving(self):
        responses = self.scenes(['Gameplay', 'Instant Replay'])
        responses['GetReplayBufferStatus'] = {'outputActive': False}
        obs = FakeObs(responses)
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            self.assertIsNone(self.client.replay(connection, poll=0))
        names = [name for name, _ in obs.calls]
        self.assertIn('StartReplayBuffer', names)
        self.assertNotIn('SaveReplayBuffer', names)
        self.assertIn('Replay buffer started', self.notes[-1])

    def test_replay_saves_plays_the_new_clip_and_returns(self):
        state = {'scene': 'Scene', 'saved': None, 'media': iter(['OBS_MEDIA_STATE_PLAYING', 'OBS_MEDIA_STATE_ENDED'])}
        clip = '/home/user/Videos/Replay 2026-12-18 12-00-00.mp4'

        def last(_):
            return {'savedReplayPath': state['saved']} if state['saved'] else RuntimeError('no replay yet')

        def save(_):
            state['saved'] = clip
            return {}

        def switch(data):
            state['scene'] = data['sceneName']
            return {}

        responses = self.scenes(['Scene', 'Gameplay', 'Instant Replay'])
        responses.update({
            'GetReplayBufferStatus': {'outputActive': True},
            'GetLastReplayBufferReplay': last,
            'SaveReplayBuffer': save,
            'GetCurrentProgramScene': lambda _: {'currentProgramSceneName': state['scene']},
            'SetCurrentProgramScene': switch,
            'GetMediaInputStatus': lambda _: {'mediaState': next(state['media'], 'OBS_MEDIA_STATE_ENDED')},
        })
        obs = FakeObs(responses)
        with self.client.ObsSocket(obs.port, 'secret') as connection:
            self.assertEqual(self.client.replay(connection, poll=0), clip)
        steps = [(n, d) for n, d in obs.calls if n in ('SaveReplayBuffer', 'SetInputSettings', 'SetCurrentProgramScene')]
        self.assertEqual(steps, [
            ('SaveReplayBuffer', {}),
            ('SetInputSettings', {'inputName': 'Replay Playback', 'inputSettings': {'local_file': clip}}),
            ('SetCurrentProgramScene', {'sceneName': 'Instant Replay'}),
            ('SetCurrentProgramScene', {'sceneName': 'Scene'}),
        ])
        self.assertIn('Replay saved: Replay 2026-12-18 12-00-00.mp4', self.notes)

    def test_cli_rejects_unknown_commands(self):
        with patch('sys.stderr'):
            self.assertEqual(self.client.main(['dance']), 2)
```

Run the module → 5 new errors (`AttributeError: … 'ensure_scenes'` / `'replay'`; `main(['dance'])` passes already).

**2b. GREEN — in `obs/.local/bin/obs-replay`**, add below `record`:

```python
def wait_for(check, poll, timeout, failure=None):
    """Poll `check` until truthy; raise ObsError(failure) on timeout, or return None if failure is None."""
    deadline = time.monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        if time.monotonic() >= deadline:
            if failure:
                raise ObsError(failure)
            return None
        time.sleep(poll)


def ensure_scenes(obs):
    """Create Gameplay (game capture) and Instant Replay (clip player) if missing. True when Gameplay was created."""
    scenes = {scene['sceneName'] for scene in obs.call('GetSceneList')['scenes']}
    missing = [scene for scene in (GAMEPLAY, REPLAY_SCENE) if scene not in scenes]
    if not missing:
        return False
    if GAMEPLAY in missing and GAME_KIND not in obs.call('GetInputKindList')['inputKinds']:
        raise ObsError('Game Capture plugin (obs-vkcapture) missing; run ./bootstrap.fish --profile desktop --only flatpak')
    inputs = {item['inputName'] for item in obs.call('GetInputList')['inputs']}
    video = obs.call('GetVideoSettings')
    sources = {
        GAMEPLAY: (GAME_SOURCE, GAME_KIND, {}),
        REPLAY_SCENE: (PLAYBACK, 'ffmpeg_source', {'is_local_file': True, 'restart_on_activate': True,
                                                   'close_when_inactive': True, 'hw_decode': True}),
    }
    for scene in missing:
        name, kind, settings = sources[scene]
        obs.call('CreateScene', {'sceneName': scene})
        if name in inputs:  # input survived a deleted scene: reuse it
            item = obs.call('CreateSceneItem', {'sceneName': scene, 'sourceName': name})['sceneItemId']
        else:
            item = obs.call('CreateInput', {'sceneName': scene, 'inputName': name, 'inputKind': kind,
                                            'inputSettings': settings})['sceneItemId']
        obs.call('SetSceneItemTransform', {'sceneName': scene, 'sceneItemId': item, 'sceneItemTransform': {
            'boundsType': 'OBS_BOUNDS_SCALE_INNER', 'boundsAlignment': 0, 'alignment': 0,
            'boundsWidth': video['baseWidth'], 'boundsHeight': video['baseHeight'],
            'positionX': video['baseWidth'] / 2, 'positionY': video['baseHeight'] / 2}})
    if GAMEPLAY in missing:
        obs.call('SetCurrentProgramScene', {'sceneName': GAMEPLAY})  # the replay buffer records the program scene
        return True
    return False


def last_replay(obs):
    try:
        return obs.call('GetLastReplayBufferReplay').get('savedReplayPath')
    except ObsError:  # nothing saved yet in this OBS session
        return None


def replay(obs, poll=0.1, save_timeout=10.0, play_timeout=60.0):
    """Save the replay buffer, show the clip on the Instant Replay scene, then return to the previous scene."""
    ensure_scenes(obs)
    if not obs.call('GetReplayBufferStatus')['outputActive']:
        obs.call('StartReplayBuffer')
        notify('Replay buffer started — clips are available once it has filled (20 s)')
        return None
    before = last_replay(obs)
    previous = obs.call('GetCurrentProgramScene')['currentProgramSceneName']
    if previous == REPLAY_SCENE:
        previous = GAMEPLAY
    obs.call('SaveReplayBuffer')

    def saved():
        path = last_replay(obs)
        return path if path and path != before else None

    path = wait_for(saved, poll, save_timeout, 'OBS did not write the replay file in time')
    notify('Replay saved: ' + Path(path).name)

    def media(state):
        return lambda: obs.call('GetMediaInputStatus', {'inputName': PLAYBACK})['mediaState'] == state

    obs.call('SetInputSettings', {'inputName': PLAYBACK, 'inputSettings': {'local_file': path}})
    obs.call('SetCurrentProgramScene', {'sceneName': REPLAY_SCENE})
    try:
        if wait_for(media('OBS_MEDIA_STATE_PLAYING'), poll, 5.0):
            wait_for(media('OBS_MEDIA_STATE_ENDED'), poll, play_timeout)
    finally:
        if obs.call('GetCurrentProgramScene')['currentProgramSceneName'] == REPLAY_SCENE:
            obs.call('SetCurrentProgramScene', {'sceneName': previous})
    return path


def setup(obs):
    ensure_scenes(obs)
    notify('OBS scenes ready: Gameplay, Instant Replay')


def single_flight(command):
    """One replay at a time: a second Shift+Alt+F2 during playback is ignored, not queued."""
    handle = open(Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp')) / f'obs-replay-{command}.lock', 'w')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle
```

Replace `main` with:

```python
def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    commands = {'record': record, 'replay': replay, 'setup': setup}
    if len(argv) != 1 or argv[0] not in commands:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    lock = single_flight(argv[0])
    if lock is None:
        notify(f'obs-replay {argv[0]} is already running')
        return 1
    try:
        with connect() as obs:
            commands[argv[0]](obs)
        return 0
    except ObsError as error:
        notify(str(error), urgent=True)
        return 1
    finally:
        lock.close()
```

Run → `Ran 9 tests … OK`. Gate → `GATE_EXIT=0`. Checkpoint (user): same two paths.

## Task 3 — Configure OBS for replay buffer + websocket (TDD)

**Files:** create `apps/obs/configure.py`; add class `ObsConfigure` to `tests/python/test_obs_replay.py`.

**3a. RED — append to `tests/python/test_obs_replay.py` (before `if __name__`):**

```python
def load_configure():
    spec = importlib.util.spec_from_file_location('obs_configure', ROOT / 'apps/obs/configure.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ObsConfigure(unittest.TestCase):
    def fixture(self, folder, password='keep-me'):
        root = Path(folder)
        (root / 'basic/profiles/Untitled').mkdir(parents=True)
        (root / 'user.ini').write_text('[Basic]\nProfile=Untitled\nProfileDir=Untitled\n')
        (root / 'basic/profiles/Untitled/basic.ini').write_text(
            '\ufeff[Output]\nMode=Simple\n\n[SimpleOutput]\nRecRB=false\nRecRBTime=30\nRecQuality=Small\n\n'
            '[Hotkeys]\nOBSBasic.SaveReplayBuffer={"bindings":[]}\n')
        ws = root / 'plugin_config/obs-websocket/config.json'
        ws.parent.mkdir(parents=True)
        ws.write_text(json.dumps({'first_load': False, 'server_enabled': False, 'auth_required': True,
                                  'server_port': 4455, 'server_password': password}))
        return root

    def test_enables_replay_buffer_and_websocket_idempotently(self):
        configure = load_configure()
        with tempfile.TemporaryDirectory() as folder:
            root = self.fixture(folder)
            self.assertIn('SimpleOutput.RecRB', configure.configure(root))
            basic = (root / 'basic/profiles/Untitled/basic.ini').read_text()
            for line in ('RecRB=true', 'RecRBTime=20', 'RecRBSize=512', 'Mode=Simple',
                         'OBSBasic.SaveReplayBuffer={"bindings":[]}'):
                self.assertIn(line, basic)
            ws_path = root / 'plugin_config/obs-websocket/config.json'
            ws = json.loads(ws_path.read_text())
            self.assertEqual((ws['server_enabled'], ws['server_password'], ws['first_load']), (True, 'keep-me', False))
            self.assertEqual(ws_path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(configure.configure(root), [])

    def test_generates_a_password_only_when_missing(self):
        configure = load_configure()
        with tempfile.TemporaryDirectory() as folder:
            root = self.fixture(folder, password='')
            configure.configure(root)
            ws = json.loads((root / 'plugin_config/obs-websocket/config.json').read_text())
            self.assertGreaterEqual(len(ws['server_password']), 24)

    def test_refuses_without_a_profile(self):
        configure = load_configure()
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'user.ini').write_text('[General]\n')
            with self.assertRaisesRegex(SystemExit, 'launch OBS once'):
                configure.configure(Path(folder))
```

Run module → 3 errors (`FileNotFoundError … apps/obs/configure.py`).

**3b. GREEN — create `apps/obs/configure.py`:**

```python
#!/usr/bin/env python3
"""Configure Flatpak OBS for instant replay: 20 s replay buffer and a password-protected local websocket.

Run only while OBS is closed: OBS rewrites its config files on exit.
"""
import argparse
import configparser
import json
import os
import secrets
from io import StringIO
from pathlib import Path

DEFAULT_ROOT = Path.home() / '.var/app/com.obsproject.Studio/config/obs-studio'
REPLAY_BUFFER = {'RecRB': 'true', 'RecRBTime': '20', 'RecRBSize': '512'}


def load_ini(path):
    parser = configparser.ConfigParser(interpolation=None, strict=False, delimiters=('=',))
    parser.optionxform = str  # OBS keys are case-sensitive
    parser.read(path, encoding='utf-8-sig')
    return parser


def replace(path, text):
    temp = path.with_name(path.name + '.dotfiles-tmp')
    temp.write_text(text, encoding='utf-8')
    os.replace(temp, path)


def configure(root):
    root = Path(root)
    profile = load_ini(root / 'user.ini').get('Basic', 'ProfileDir', fallback=None)
    basic_path = root / 'basic/profiles' / str(profile) / 'basic.ini'
    if not profile or not basic_path.is_file():
        raise SystemExit(f'No OBS profile under {root}; launch OBS once, close it, then rerun')
    basic, changed = load_ini(basic_path), []
    for section in ('SimpleOutput', 'AdvOut'):  # both output modes, so switching mode keeps the buffer
        if not basic.has_section(section):
            basic.add_section(section)
        for key, value in REPLAY_BUFFER.items():
            if basic.get(section, key, fallback=None) != value:
                basic.set(section, key, value)
                changed.append(f'{section}.{key}')
    if basic.get('SimpleOutput', 'RecQuality', fallback='Small') == 'Lossless':  # Lossless disables the buffer
        basic.set('SimpleOutput', 'RecQuality', 'HQ')
        changed.append('SimpleOutput.RecQuality')
    if changed:
        buffer = StringIO()
        basic.write(buffer, space_around_delimiters=False)
        replace(basic_path, buffer.getvalue())

    ws_path = root / 'plugin_config/obs-websocket/config.json'
    current = json.loads(ws_path.read_text()) if ws_path.is_file() else {}
    wanted = dict(current, server_enabled=True, auth_required=True,
                  server_port=current.get('server_port', 4455))
    if not current.get('server_password'):
        wanted['server_password'] = secrets.token_urlsafe(24)
    if wanted != current:
        ws_path.parent.mkdir(parents=True, exist_ok=True)
        replace(ws_path, json.dumps(wanted, indent=4) + '\n')
        changed.append('obs-websocket')
    os.chmod(ws_path, 0o600)
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config-root', type=Path, default=DEFAULT_ROOT)
    changed = configure(parser.parse_args().config_root)
    print('OBS instant replay configured: ' + (', '.join(changed) if changed else 'already up to date'))


if __name__ == '__main__':
    main()
```

Run module → `Ran 12 tests … OK`. Gate green. Checkpoint (user): `apps/obs/configure.py`.

## Task 4 — Bootstrap: packages, Flatpak plugin, `obs` phase, stow package (TDD)

**4a. RED — append to `tests/test_bootstrap.fish`:**

```fish
function test_obs_instant_replay_is_bootstrapped
    set -l out (_boot --dry-run --profile desktop --only flatpak)
    assert_contains 'com.obsproject.Studio.Plugin.OBSVkCapture' $out; or return 1
    set -l root (mktemp -d -t dotfiles-obs.XXXXXXXX)
    touch $root/user.ini
    set -l out (env DOTFILES_OBS_CONFIG_ROOT=$root fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only obs 2>&1)
    rm -rf $root
    assert_contains 'Phase: OBS instant replay' $out; or return 1
    assert_contains "apps/obs/configure.py --config-root $root" $out; or return 1
    set -l out (_boot --dry-run --profile desktop --only stow)
    assert_contains 'stowed obs' $out
end

function test_obs_phase_waits_for_first_obs_launch
    set -l root (mktemp -d -t dotfiles-obs.XXXXXXXX)
    set -l out (env DOTFILES_OBS_CONFIG_ROOT=$root fish $REPO_ROOT/bootstrap.fish --dry-run --profile desktop --only obs 2>&1)
    rm -rf $root
    assert_contains 'launch it once' $out
end
```

and in the existing phase-order assertion (line 158) change `services desktop prune` to `services desktop obs prune`.
Also add to `tests/python/test_media_player.py`'s guard coverage nothing — it already checks every name in
`scripts/packages-desktop.txt` resolves.

Run `fish tests/run.fish 2>&1 | tail -5` → `FAIL test_obs_instant_replay_is_bootstrapped`, `FAIL test_obs_phase_waits…`, phase-order FAIL.

**4b. GREEN:**

1. `scripts/packages-desktop.txt` — append (no trailing blank line):
   ```
   # --- OBS game capture: Vulkan/OpenGL layer that feeds the Flatpak "Game Capture" source ---
   obs-vkcapture
   lib32-obs-vkcapture
   ```
2. `scripts/flatpak-desktop.txt` — add `com.obsproject.Studio.Plugin.OBSVkCapture` right after `com.obsproject.Studio`.
3. Create `scripts/bootstrap/phases/obs.fish`:
   ```fish
   # OBS instant replay: replay buffer + local websocket for the Shift+Alt+F1/F2 Hyprland binds (obs-replay).
   function phase_obs
       log_info "Phase: OBS instant replay"
       set -l root $HOME/.var/app/com.obsproject.Studio/config/obs-studio
       set -q DOTFILES_OBS_CONFIG_ROOT; and set root $DOTFILES_OBS_CONFIG_ROOT
       if not test -f $root/user.ini
           log_skip "OBS has no config yet - launch it once, close it, then run: ./bootstrap.fish --profile desktop --only obs"
           return 0
       end
       if test $DOTFILES_DRY_RUN -eq 0; and flatpak ps --columns=application 2>/dev/null | string match -q com.obsproject.Studio
           log_warn "OBS is running - close it, then run: ./bootstrap.fish --profile desktop --only obs"
           return 0
       end
       run /usr/bin/python3 $REPO_ROOT/apps/obs/configure.py --config-root $root
   end
   ```
4. `bootstrap.fish` line 19: add `obs` to the sourced phase list after `desktop`.
5. `scripts/bootstrap/profiles.fish`: desktop `STOW_PACKAGES` append `obs`; desktop `PHASES` insert `obs` between
   `desktop` and `prune`.
6. Create `obs/.local/share/applications/com.obsproject.Studio.desktop` (user override of the Flatpak export: launching OBS
   from the launcher arms the replay buffer, so the first Shift+Alt+F2 already has footage):
   ```ini
   [Desktop Entry]
   Version=1.0
   Name=OBS Studio
   GenericName=Streaming/Recording Software
   Comment=Free and Open Source Streaming/Recording Software
   Exec=/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=obs com.obsproject.Studio --startreplaybuffer
   Icon=com.obsproject.Studio
   Terminal=false
   Type=Application
   Categories=AudioVideo;Recorder;
   StartupNotify=true
   StartupWMClass=obs
   X-Flatpak=com.obsproject.Studio
   ```
   Add to `ObsReplayClient`-file a guard (new class in `tests/python/test_obs_replay.py`):
   ```python
   class ObsLauncher(unittest.TestCase):
       def test_launcher_arms_replay_buffer_and_matches_the_flatpak_export(self):
           exec_line = next(line for line in (ROOT / 'obs/.local/share/applications/com.obsproject.Studio.desktop')
                            .read_text().splitlines() if line.startswith('Exec='))
           self.assertTrue(exec_line.endswith(' --startreplaybuffer'))
           export = Path('/mnt/FILES/Apps/flatpak/exports/share/applications/com.obsproject.Studio.desktop')
           if export.is_file():
               upstream = next(l for l in export.read_text().splitlines() if l.startswith('Exec='))
               self.assertEqual(exec_line, upstream + ' --startreplaybuffer')
   ```
7. `fish -n scripts/bootstrap/phases/obs.fish; fish_indent --check scripts/bootstrap/phases/obs.fish` → no output.

Run `fish tests/run.fish 2>&1 | tail -3` → `# pass 37, fail 0` (35 + 2 new; adjust to the real baseline printed
before the change). Gate green. Checkpoint (user): the files above.

## Task 5 — Hyprland binds + keymaps app (TDD)

**5a. RED — append to `tests/python/test_obs_replay.py`:**

```python
class ObsKeymaps(unittest.TestCase):
    def test_binds_are_in_hyprland_and_the_keymap_sheet(self):
        spec = importlib.util.spec_from_file_location('keymap_build', ROOT / 'apps/keymap-sheet/build.py')
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        index = {(e['app'], e['key']): e['description'] for e in build.build_index(ROOT)}
        self.assertIn('OBS: start/stop recording', index[('Hyprland', 'SHIFT + ALT + F1')])
        self.assertIn('OBS: instant replay', index[('Hyprland', 'SHIFT + ALT + F2')])
        self.assertIn('obs-replay', index[('Hyprland', 'SHIFT + ALT + F2')])
```

Run module → `KeyError: ('Hyprland', 'SHIFT + ALT + F1')`.

**5b. GREEN — `hypr/.config/hypr/hyprland.lua`**, directly after the `CTRL + SHIFT + Print` flameshot bind:

```lua

-- ── OBS (Flatpak) — through obs-websocket: OBS has no global hotkeys on Wayland ──
local obsReplay = "~/.local/bin/obs-replay"
hl.bind("SHIFT + ALT + F1", hl.dsp.exec_cmd(obsReplay .. " record"))  -- OBS: start/stop recording
hl.bind("SHIFT + ALT + F2", hl.dsp.exec_cmd(obsReplay .. " replay"))  -- OBS: instant replay (save last 20 s and play it)
```

Run module → OK. Check the keymaps CLI output too:
`/usr/bin/python3 apps/keymap-sheet/build.py | grep -c 'SHIFT + ALT + F[12]'` → `2`.
Conflict check: `grep -n 'ALT + F[12]' hypr/.config/hypr/hyprland.lua` → exactly the two new lines; MangoHud keys are all
Right Ctrl (`apps/keymap-sheet/mangohud.py`), so no overlap. Gate green. Checkpoint (user): `hypr/.config/hypr/hyprland.lua`.

## Task 6 — Docs

1. Create `docs/OBS-INSTANT-REPLAY.md` with: what the two keys do; one-time setup (the Acceptance commands below); CS2
   launch options; where clips go (`~/Videos/Replay *.mp4`); troubleshooting (`obs-replay setup` from a terminal prints
   the same message as the notification; "OBS is not running"; "websocket server is disabled → close OBS, `--only obs`";
   black Game Capture → the game was not launched through `obs-gamecapture`).
2. `README.md` phase table: add row `| \`obs\` | desktop | OBS replay buffer (20 s) + local websocket for Shift+Alt+F1/F2 (\`obs-replay\`) |`.
3. Gate `./tests/run_all.sh; echo GATE_EXIT=$?` → `GATE_EXIT=0`; `git diff --check` → no output.

## Acceptance on the host (user-run, one command per step; agent only verifies output)

1. Install the capture layer (needs your password): `sudo pacman -S --needed obs-vkcapture lib32-obs-vkcapture`
2. Install the OBS plugin: `./bootstrap.fish --profile desktop --only flatpak` → ends with the plugin installed or `already installed`.
3. Close OBS, then: `./bootstrap.fish --profile desktop --only obs` → `OBS instant replay configured: SimpleOutput.RecRB, …, obs-websocket`.
4. Link the client, binds and launcher: `stow -n -v --target=$HOME obs` (expect only LINK lines), then `./bootstrap.fish --profile desktop --only stow`.
5. Reload Hyprland: `hyprctl reload && hyprctl configerrors` → no errors listed.
6. Start OBS **from the launcher** (Super+Space → OBS Studio), then `obs-replay setup` → `OBS scenes ready: Gameplay, Instant Replay`.
7. Steam → CS2 → Properties → Launch Options:
   - without gamescope: `obs-gamecapture %command%`
   - with the earlier 4:3 gamescope setup: `gamescope -w 1280 -h 960 -W 3440 -H 1440 -r 180 -f -S fit -- obs-gamecapture %command%`
8. Play ≥ 20 s, press **Shift+Alt+F2** → notification `Replay saved: Replay ….mp4`; OBS shows Instant Replay then returns.
   Verify: `ffprobe -v error -show_entries format=duration -of csv=p=0 "$(ls -t ~/Videos/Replay* | head -1)"` → ≈ `20`.
9. **Shift+Alt+F1** → `Recording started`; again → `Recording stopped`; a new file in `~/Videos`.
10. Open the keymaps app (`dotfiles-keymaps`) and search `OBS` → both binds listed.

## Risks, tradeoffs, open questions

- **Network exposure.** obs-websocket 5 listens on all interfaces (no bind-address option). It stays password-protected
  (existing password kept; generated with `secrets` only if empty; file mode 600). If the PC is on untrusted networks,
  block TCP 4455 in the firewall. Open question: add a firewall rule to bootstrap?
- **CPU encoder while gaming.** x264 1080p60 + a CPU-heavy CS2 can cost FPS. Recommended follow-up: Settings → Output →
  Output Mode **Advanced** → Recording → Encoder **FFmpeg VAAPI H.264** (RX 9070), then extend `configure.py` with the
  resulting `[AdvOut]` keys once read back from `basic.ini`. Not automated now because OBS 33 Simple mode shows no VAAPI
  option and the exact Advanced keys must be read from a real save first.
- **vkcapture + gamescope** nesting (step 7, second variant) is untested here; if Game Capture stays black, try
  `OBS_VKCAPTURE=1 gamescope … -- %command%` or drop gamescope. The replay itself always works on any program scene.
- **Scene switch during a stream/recording is intended** (that is the on-air replay). If you only want clips saved without
  the scene switch, say so: `replay()` can stop after the notification (a `--save-only` flag is one `if`).
- **Gameplay is selected once** when `setup` first creates it, because the replay buffer records the program scene. Your
  old `Scene` (PipeWire screen capture) is left untouched.
- **Audio**: the replay contains all OBS audio tracks (desktop + mic if configured). Game-only audio (video's tip) needs
  the `PipeWireAudioCapture` plugin — follow-up.
- **Config drift**: OBS rewrites `basic.ini` on exit; the phase is idempotent and refuses to run while OBS is open, so
  re-running `--only obs` after a UI change only re-applies the three replay keys.
