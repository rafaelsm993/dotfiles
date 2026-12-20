# Animated SilentSDDM Anime Tide — Implementation Plan

> **Execution:** Plan only until approved. Use the current dotfiles checkout and preserve its dirty state. No manager activation/restart, logout, reboot, real session lock, package installation, commits, branches, or pushes during planning. During execution, host installation/selection and real login tests are separate approval points; commit only explicitly authorized, reviewed paths after a green gate.

**Goal:** Add an opt-in animated anime theme to SilentSDDM’s boot/login cover without changing the secure in-session Noctalia locker.

**Architecture:** Add an **Anime Tide — animated SDDM only** variant of the existing pinned SilentSDDM, with a locally generated silent H.264 loop and the original PNG as its loading/error fallback. Generate the loop in unprivileged staging, reuse the installed QML and authenticated selector, and keep `anime-sea` as the static default and rollback. SDDM’s `[LockScreen]` is a login cover, not a secure locker for an already logged-in Hyprland session; Super+Escape and suspend continue to use Noctalia.

**Stack:** SilentSDDM `8ba4a082409a65465b7221903e91cd4205cceb9c`, Qt 6 Multimedia FFmpeg, Python stdlib, FFmpeg/libx264, Fish bootstrap, existing Python/Fish fixtures.

## Observed baseline and design

- Working tree `/mnt/FILES/Projects/dotfiles`. SDDM `0.21.0-8` is **active and selected**, greetd is inactive, and `/etc/sddm.conf.d/90-dotfiles-screen-theme.conf` selects `silent-dotfiles-anime-sea`. This is not a manager migration. Do **not** run `loginactivate` on this host.
- `apps/screen-themes/build.py` currently assigns a still image to both `LockScreen.background` and `LoginScreen.background`; Noctalia `5.7.0-1.1` separately points at the Anime Sea still. `hypr/.config/hypr/hyprland.lua:324` routes Super+Escape through `noc "session lock"`. A greeter preview must never be bound to that shortcut or launched over the desktop as a substitute lock. Noctalia wallpaper-video rendering has **not** been established for the installed version. If the intended target is instead the post-login lock, stop before changing that surface: an actual animated locker requires a separate supported secure-session-lock design and approval, not SDDM QML.
- Pinned `Main.qml` already loops supported video with `MediaPlayer.Infinite`, `muted: true`, and an image placeholder. `configs/rei.conf` uses the same video filename in both views; follow that known pattern rather than relying on switching media sources during password reveal. No upstream installer, QML fork, external art download, or new dependency at login time.
- Host FFmpeg/ffprobe are present and libx264 is listed. `wallpapers/Pictures/Wallpapers/Anime1.png` is the existing 3440×1440 art. Create a 1920×804, 24 fps, 8-second, muted breathing zoom with no hard cuts or flashing. Keep the subject on the right and the cover clock on the left; the password panel stays the already-tested 320×44 with 16px text and opaque dark backing. This is motion treatment of existing anime artwork, not a promise of separately animated characters. Do not commit generated MP4 or distribute artwork without rights.
- Baseline acceptance evidence this wave is not run in plan mode. Each test below has an expected result, not a receipt.

## Tasks

### 1. Encode one loop without touching the greeter

**Files:** `tests/python/test_screen_themes.py`, `apps/screen-themes/build.py`, `scripts/packages-desktop.txt`.

In `ScreenThemes`, add this regression (add `import shutil` at the top; the file already imports `subprocess` before test collection):

```python
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'video tools absent')
    def test_anime_motion_is_a_muted_h264_loop(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / 'motion.mp4'
            self.builder().render_motion(ROOT / 'wallpapers/Pictures/Wallpapers/Anime1.png', target)
            probe = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(target)],
                                   check=True, capture_output=True, text=True)
            video, = json.loads(probe.stdout)['streams']  # Exactly one stream; no audio.
            self.assertEqual((video['codec_name'], video['width'], video['height'], video['pix_fmt']),
                             ('h264', 1920, 804, 'yuv420p'))
            self.assertEqual(video['avg_frame_rate'], '24/1')
            self.assertAlmostEqual(float(video['duration']), 8.0, delta=0.05)
            self.assertLess(target.stat().st_size, 12 * 1024 * 1024)
            frames = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(target), '-vf',
                                     "select=eq(n\\,0)+eq(n\\,96)", '-fps_mode', 'vfr',
                                     '-f', 'framemd5', '-'],
                                    check=True, capture_output=True, text=True)
            first, middle = [line.rsplit(',', 1)[-1].strip() for line in frames.stdout.splitlines()
                             if line and not line.startswith('#')]
            self.assertNotEqual(first, middle)
```

Run `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/python -p test_screen_themes.py -k test_anime_motion_is_a_muted_h264_loop -v`. RED: `render_motion` missing. Add `import subprocess` and the following before `compose` in `build.py`:

```python
def render_motion(source, target):
    """Render one muted, seamless breathing zoom from the local still."""
    vf = ("scale=5160:-2,zoompan=z='1+0.055*(1-cos(2*PI*on/192))/2':"
          "x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=192:s=1920x804:fps=24")
    subprocess.run([
        'ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-n',
        '-i', str(source), '-map', '0:v:0', '-vf', vf, '-frames:v', '192',
        '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-preset', 'fast',
        '-crf', '21', '-movflags', '+faststart', str(target),
    ], check=True, timeout=120)
    if not target.is_file() or not 0 < target.stat().st_size < 12 * 1024 * 1024:
        raise ValueError('animated greeter clip is missing or exceeds its 12 MiB budget')
```

GREEN: one test `OK`, not skipped on this host. Add `ffmpeg` as one package line in `scripts/packages-desktop.txt` (adjacent to the Qt multimedia dependency); confirm `pacman -Si ffmpeg` resolves and `grep -Fxc ffmpeg scripts/packages-desktop.txt` returns `1`. Keep `qt6-multimedia-ffmpeg` already present. If visual pan/zoom jitters or sizing fails, stay on the static preset; don't accept a lower-quality loop merely because the codec test passes.

### 2. Add the variant to staging and preserve the stills

**Files:** `apps/screen-themes/catalog.json`, `apps/screen-themes/build.py`, `tests/python/test_screen_themes.py`.

In the `ScreenThemes` staging test, extend the tuple with `('anime-tide', '.png')`; in the selector allowlist expectation in `test_catalog_and_both_greeter_views`, append `anime-tide`. Stub the renderer for the existing fast fixture test by calling `stage` inside `with patch.object(module, 'render_motion', create=True, side_effect=lambda source, target: target.write_bytes(b'fake-mp4')):`. Add these assertions after the per-preset checks:

```python
            animated = destination / 'silent-dotfiles-anime-tide'
            self.assertEqual((animated / 'backgrounds/motion.mp4').read_bytes(), b'fake-mp4')
            config = configparser.ConfigParser(interpolation=None)
            config.read(animated / 'configs/dotfiles.conf')
            self.assertEqual(config['General']['animated-background-placeholder'], '"asset.png"')
            for section in ('LockScreen', 'LoginScreen'):
                self.assertEqual(config[section]['background'], '"motion.mp4"')
            self.assertTrue(config.getboolean('LockScreen', 'display'))
            self.assertFalse((destination / 'silent-dotfiles-anime-sea/backgrounds/motion.mp4').exists())
```

Run the screen theme tests: RED, the staged fourth directory and video do not exist. Add the catalog row at the end:

```json
{"id":"anime-tide","label":"Anime Tide — animated SDDM only","source":"wallpapers/Pictures/Wallpapers/Anime1.png","motion":true,"sddm_only":true}
```

In `build.py`, extend `IDS` to `('anime-sea', 'moon-wreck', 'berserk', 'anime-tide')`, and import `tempfile`. Change the `compose` signature to `def compose(base, asset, *, motion=False):`. In its existing loop over `LockScreen` and `LoginScreen`, assign `json.dumps('motion.mp4' if motion else asset)` as `background`. Replace the placeholder assignment with:

```python
    parser['General']['animated-background-placeholder'] = json.dumps(asset if motion else '')
    if motion:
        parser['LockScreen']['display'] = 'true'
        parser['LockScreen']['brightness'] = '-0.20'
        parser['LockScreen.Clock'].update({'font-size': '104', 'font-weight': '900'})
```

Split staging mechanically: move everything from `destination.mkdir(parents=True)` through `return destination` into `_publish_stage(repo, upstream, destination, base_config, metadata, catalog, clips)`, preserving the original order and hardlink-safe metadata rewrite. Keep the source, upstream, and destination existence checks in `stage`; then pre-render before calling `_publish_stage`:

```python
    with tempfile.TemporaryDirectory(prefix='silent-sddm-motion-') as work:
        clips = {}
        for item in catalog:
            if item.get('motion', False):
                clip = Path(work) / (item['id'] + '.mp4')
                render_motion(repo / item['source'], clip)
                clips[item['id']] = clip
        return _publish_stage(repo, upstream, destination, base_config, metadata, catalog, clips)
```

Inside `_publish_stage`, replace its `configs/dotfiles.conf` write with:

```python
        clip = clips.get(item['id'])
        if clip is not None:
            shutil.copyfile(clip, target / 'backgrounds/motion.mp4')
        (target / 'configs/dotfiles.conf').write_text(compose(base_config, asset, motion=clip is not None))
```

Add a focused regression for failure: use `self.upstream_fixture(directory)`, patch `render_motion` to raise `OSError('no encoder')`, assert `stage(ROOT, upstream, target)` raises and `target.exists()` is false. First run that test against a post-render-in-destination implementation or before the pre-render move, then verify GREEN. `metadata.desktop` still names `backgrounds/asset.png` as the screenshot; existing variants still render the original static assets.

### 3. Offer a clearly labeled SDDM-only choice

**Files:** `apps/screen-themes/app.py`, `scripts/login-theme-select`, `tests/python/test_screen_themes.py`.

Add the following methods to `ScreenThemeController` and `ScreenThemeRootHelper` respectively, then run the focused module to demonstrate RED:

```python
    def test_tide_selects_only_sddm(self):
        (self.module.THEME_ROOT / 'silent-dotfiles-anime-tide/backgrounds/motion.mp4').write_bytes(b'fixture')
        with patch.object(self.module, 'get_value') as get, patch.object(self.module, 'set_value') as set_, \
             patch.object(self.module, 'run', side_effect=self.fake_run) as run:
            self.assertEqual(self.module.apply_theme('anime-tide'), 0)
        get.assert_not_called()
        set_.assert_not_called()
        run.assert_called_once_with(['pkexec', self.module.HELPER, 'anime-tide'])
        self.assertIn('Noctalia lock unchanged', self.inform.call_args.args[0])
```

```python
    def test_motion_selection_requires_both_assets(self):
        folder = self.themes / 'silent-dotfiles-anime-tide/backgrounds'
        folder.mkdir()
        before = self.selected.read_bytes()
        self.assertNotEqual(self.invoke(['anime-tide']).returncode, 0)
        (folder / 'motion.mp4').write_bytes(b'movie')
        self.assertNotEqual(self.invoke(['anime-tide']).returncode, 0)
        self.assertEqual(self.selected.read_bytes(), before)
        (folder / 'asset.png').write_bytes(b'still')
        self.assertEqual(self.invoke(['anime-tide']).returncode, 0)
        self.assertEqual(self.selected.read_text(), '[Theme]\nCurrent=silent-dotfiles-anime-tide\n')
```

GREEN edits:

- In `app.py`, extend `IDS` with `anime-tide`. In `apply_theme`, after checking `asset.is_file()` and before the original Noctalia read, add the following. Existing presets use the original code including its tests.

```python
    if item.get('sddm_only', False):
        clip = directory / 'backgrounds/motion.mp4'
        if not clip.is_file():
            raise FileNotFoundError(clip)
        run(['pkexec', HELPER, preset])
        if system_selection() != 'silent-dotfiles-' + preset:
            inform('SDDM selection did not take effect; Noctalia lock unchanged.', critical=True)
            return 1
        inform('Theme selected: Anime Tide for the next greeter; Noctalia lock unchanged.')
        return 0
```

- In `scripts/login-theme-select`, add `anime-tide` to the closed `case` list. Add checks below the existing file checks; an incomplete variant must never change `Current`:

```sh
if [ "$preset" = anime-tide ]; then
    [ -s "$root/silent-dotfiles-anime-tide/backgrounds/motion.mp4" ] || exit 1
    [ -s "$root/silent-dotfiles-anime-tide/backgrounds/asset.png" ] || exit 1
fi
```

- Extend the `ScreenThemeRootHelper.setUp` fixture tuple and the launcher CLI list expectation near the bottom of `tests/python/test_screen_themes.py`. The controller fixture already iterates the catalog and creates PNGs. Add a copy of the controller test with a later drop-in selecting `silent-dotfiles-berserk`: assert return `1`, no Noctalia calls, and no success notification. `dotfiles-screen-theme list` must show the fourth label; dismissing the menu still does nothing.

### 4. Make bootstrap install it, never select it silently

**Files:** `scripts/bootstrap/phases/login.fish`, `tests/fish/test_login.fish`, `docs/LOGIN-AND-LOCK.md`.

In `tests/fish/test_login.fish`, add `"anime-tide"` to the generated builder's `for name in ...` and add a line inside that fixture loop ` if name=="anime-tide": (p/"backgrounds/motion.mp4").write_bytes(b"fixture")`. Immediately after the original installation checks, add:

```fish
set -l motion $fixture/system/themes/silent-dotfiles-anime-tide/backgrounds/motion.mp4
check 'animated asset installed' (test -s "$motion"; and echo yes)
```

Use `env DOTFILES_TEST_ROOT="$PWD" fish --no-config tests/fish/test_login.fish`. RED: `FAIL animated asset installed`. Implement the following exact-list changes in `login.fish`:

- Change `four managed runtime directories` to `five managed runtime directories` in the dry-run message.
- Append `silent-dotfiles-anime-tide` to the installation `names` and `anime-tide` to the activation directory loop. In both selection regexes use `anime-sea|moon-wreck|berserk|anime-tide`. Keep the first-install selector call **`anime-sea`**.
- After Python staging succeeds, before the first `sudo`, check `test -s "$work/themes/silent-dotfiles-anime-tide/backgrounds/motion.mp4"; or return 1`. In `phase_loginactivate`, immediately after the existing directory/asset loop, add:

```fish
    if not test -s /usr/share/sddm/themes/silent-dotfiles-anime-tide/backgrounds/motion.mp4
        log_error 'missing Anime Tide motion asset; refusing activation'
        return 1
    end
```

- Extend test coverage: switch the reinstall fixture `Current=` and assertion from Berserk to Anime Tide; the default bootstrap still seeds static Anime Sea. After creating the fixture manager symlink, temporarily move `$motion` out of the way, call `phase_loginactivate`, assert nonzero with no `systemctl` in `$calls`, then restore it. Preserve the older tests including the unset-`TMPDIR` check.
- GREEN: `DOTFILES_LOGIN_OK`; `./bootstrap.fish --profile desktop --only login --dry-run` prints five managed directories, static first-install selection and separate activation. Document Anime Tide, its asset/license rule, native-lock separation, and static rollback in `docs/LOGIN-AND-LOCK.md`. Run `sh -n scripts/login-theme-select`, `fish_indent --check scripts/bootstrap/phases/login.fish tests/fish/test_login.fish`, `./tests/run_all.sh`, and `git diff --check`: all exit zero before any separately approved commit.

### 5. Visual proof using staging only — stop if the animation or fallback fails

**Files:** no repo edits; execution artifacts live under `$TMPDIR`. Source pin verification precedes staging.

```bash
cd /mnt/FILES/Projects/dotfiles
pin=8ba4a082409a65465b7221903e91cd4205cceb9c
up="$HOME/.cache/dotfiles/SilentSDDM/$pin"
test "$(git -C "$up" rev-parse HEAD)" = "$pin" || exit 1
work=$(mktemp -d -t silent-anime-tide.XXXXXXXX)
python3 -B apps/screen-themes/build.py --repo "$PWD" --upstream "$up" --stage "$work/themes" || exit 1
variant="$work/themes/silent-dotfiles-anime-tide"
ffprobe -v error -show_entries stream=codec_name,width,height,pix_fmt,avg_frame_rate,duration -of json "$variant/backgrounds/motion.mp4"
env DISABLE_MANGOHUD=1 QT_IM_MODULE=qtvirtualkeyboard \
  QML2_IMPORT_PATH="$work/themes/silent-dotfiles-core/components" \
  sddm-greeter-qt6 --test-mode --theme "$variant"
```

Use an unlocked desktop terminal with its Wayland env, not sudo. Expected: visibly moving art before typing, no startup flash, no stutter at the loop seam; press a non-password key to show the login UI, and check unchanged input sizing/readability, contrast and cropping on both displays (3440×1440 and 3840×2160 when available). Capture a short clip or two timed frames with the existing Hyprland/grim workflow; a single screenshot does not prove motion. Close only the preview. For a failure-mode preview, make a **separate scratch copy** using `cp -a "$variant" "$work/no-video"`, rename `$work/no-video/backgrounds/motion.mp4` to `motion.disabled`, and rerun the same preview command against `$work/no-video`. The still must remain visible with a usable password panel. Never damage the installed MP4 or the only staged copy. If fallback or reveal fails, stop; diagnose the pinned QML and Qt Multimedia in scratch, no service restart. The previous MangoHud crash was on a preview; use its local environment guard for preview only unless the real greeter has its own separately diagnosed problem.

### 6. Separate host rollout and acceptance

**Files:** `docs/LOGIN-AND-LOCK.md` documents the following commands and boundary. None run during planning.

1. With visual approval, run `./bootstrap.fish --profile desktop --only login` on the host with normal sudo authorization. Expect `login theme assets installed; no display-manager services changed`. This installs a fifth root-owned directory; it does not activate or select a different theme. Verify `sudo -u sddm test -r /usr/share/sddm/themes/silent-dotfiles-anime-tide/backgrounds/motion.mp4` and the matching `asset.png` check; verify `Current` still reads `silent-dotfiles-anime-sea` unless the user independently switched it. Confirm `systemctl is-active sddm` still says `active`.
2. Run `dotfiles-screen-theme preview anime-tide` against installed assets and repeat the preview gate. Read `noctalia msg config-get lockscreen.wallpaper` before choosing the new preset.
3. After selection approval only, use `dotfiles-screen-theme apply anime-tide`. Expect `Current=silent-dotfiles-anime-tide` in the effective config, unchanged SDDM service/alias and exactly the same effective Noctalia wallpaper. Do not restart SDDM. At the next **user-initiated** boot/login, confirm cover, password reveal and successful login to the usual Hyprland/UWSM session. Test Super+Escape only with separate permission or by asking the user to check it: it should still be the existing secure Noctalia lock, not animated SDDM.
4. Roll back **only SDDM** if required: `sudo /usr/local/libexec/dotfiles-login-theme-select anime-sea`; expect `Current=silent-dotfiles-anime-sea` by readback. Do not use the combined picker for rollback if you need to preserve a user-chosen Noctalia wallpaper. If the greeter fails, use a previously verified TTY to select Anime Sea before the next user-initiated restart. Real credential prompts are never exercised by scripts.

## Risks and acceptance limits

- SDDM cannot render the lock covering a running session. Do not change `lockscreen.toml`, widgets, password/fingerprint/PAM policy, hotkeys, or suspend behavior in this wave. A genuine in-session animation would be a separate scope; keep secure locking as-is unless a supported implementation is demonstrated and approved.
- A motion background can expose Qt GPU/codec bugs and worsen power/CPU. Measure preview sustained reliability and fallback, not just the encode test. Keep Anime Sea static and installed. If newly built video fails, installer must stop before privileged writes and preserve the active selection.
- Changing the greeter is system-wide. Independent evidence: file/config tests, unprivileged preview, installed assets/readback, and a real boot login. Report which were actually performed; none was exercised during this planning turn.
