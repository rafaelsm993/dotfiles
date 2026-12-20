# Rei ultrawide upscale, Intelipost cleanup, standalone sf-neovim-dx — Implementation Plan

> **Execution rules.** The agent never commits, pushes, creates repos or runs `sudo`. Every
> "Checkpoint (user)" block lists commands the user runs himself, only after the gate shown above it
> is green. Each part is independent; run them in the order A → B → C, or any single part alone.
> The dotfiles worktree is very dirty with the user's own work: never `git add -A`, `git stash` or
> `git checkout` in `/mnt/FILES/Projects/dotfiles`; stage only the paths a checkpoint names.
> Never edit files under `/usr/share/sddm`, never restart SDDM, never log the user out.

**Goal:** (A) make the SilentSDDM `rei` login animation sharp at 3440×1440 and selectable with
`dotfiles-screen-theme apply rei`; (B) explain `tramontina-sf-intelipost` and finish moving the
Intelipost Bruno collection into `apis-collection`; (C) make `/mnt/FILES/Projects/sf-neovim-dx` the
only copy of the plugin, published to GitHub and loaded live by the dotfiles Neovim config.

**Architecture:**
- **A:** A small `apps/screen-themes/upscale.py` turns the upstream 1080p clip into a 3440×1440 clip
  using Real-ESRGAN's anime-video model. The result is committed as repo-owned artwork. `rei` then
  becomes a fourth catalog preset that keeps the upstream `rei.conf` look and only swaps its backgrounds.
- **B:** No code. It's an explanation, a key rotation and a two-path git cleanup.
- **C:** The plugin checkout moves out of the dotfiles to a sibling folder under `/mnt/FILES/Projects`
  (the same root the bootstrap `projects` phase clones into). The lazy spec points `dir =` at it, so
  edits there reach Neovim through the existing file watcher, and the plugin's self-updater is deleted.

**Stack:** Python 3 (stdlib), ffmpeg 9.1, Real-ESRGAN ncnn-vulkan 20220424, SilentSDDM pin
`8ba4a082409a65465b7221903e91cd4205cceb9c`, Neovim 0.13 + lazy.nvim, fish bootstrap, git.

---

## Current context (read-only inspection, 2026-12-20 15:55)

### A: why `rei` is blurry
- `rei.mp4` (cached at `~/.cache/dotfiles/screen-themes/backgrounds/<pin>/rei.mp4`) is h264
  **1920×1080, 25 fps, 11.28 s (282 frames), ~1.95 Mb/s**, with an audio track.
  `rei.png` (the placeholder) is 1920×1080.
- Monitor `DP-3` is **3440×1440 @ 180 Hz, scale 1**. `background-fill-mode = "fill"` enlarges
  the clip by 3440/1920 = **1.79×** and crops top and bottom.
- `rei.conf`: `[LoginScreen] blur = 0`, `[General] scale = 1.0`. The cover screen
  `[LockScreen]` has `blur = 32` **by upstream design** (see open question Q1).
- A frame sharpened with lanczos + unsharp mask at 3440×1440 looked almost the same as plain
  bilinear. A filter alone does not fix it.
- No upscaler is installed (`pacman -Ss realesrgan` is empty). The official Linux build is
  `realesrgan-ncnn-vulkan-20220424-ubuntu.zip` (46,931,474 bytes) from the
  `xinntao/Real-ESRGAN` release `v0.2.5.0`. It includes the `realesr-animevideov3-x2` model.
- **MangoHud crashes ffmpeg's Vulkan init on this host** (segfault seen today). Run every GPU
  tool with `DISABLE_MANGOHUD=1`.
- Three-preset assumptions are hard-coded in 7 places (all edited in A2):
  `apps/screen-themes/build.py:11` (`IDS`), `apps/screen-themes/app.py:19` (`IDS`),
  `scripts/login-theme-select:5` (`case`), `scripts/bootstrap/phases/login.fish` (the
  `names` list, the selection regex and the `loginactivate` loop), `tests/fish/test_login.fish:22`
  (fixture build), `tests/python/test_screen_themes.py:25,81,131` (expected IDs).
- The dotfiles repo is **public** (GitHub API 200). `.git` is 20 MB, and it already holds 1–5 MB
  wallpapers. SilentSDDM (and its `rei` artwork) is GPL-3.0.

### B: what `/mnt/FILES/Projects/tramontina-sf-intelipost` is
- It is **not a separate repository**. Its `.git` file says
  `gitdir: /mnt/FILES/Projects/tramontina-sf/.git/worktrees/tramontina-sf-intelipost`. It is a
  **git worktree** of `tramontina-sf` with branch `Intelipost-API` checked out (HEAD `7f00f80`,
  tracking `origin/Intelipost-API`).
- An older version of the bootstrap `projects` phase created it (the 5th column of
  `scripts/projects.txt` adds worktrees) so that the Bruno collection, which then lived only on
  that branch, was on disk.
- On 2026-12-11 the collection moved to the dedicated repo
  `apis-collection` (commit `7f72d8b`). `scripts/projects.txt` dropped the worktree, and
  `tests/test_bootstrap.fish::test_projects_restores_bruno_from_the_dedicated_repo` now fails if
  bootstrap provisions it again. Bootstrap never deletes folders, so this one stayed.
- It is **also the only place the Intelipost Apex work is checked out**: the 9 `Intelipost*`
  classes, with **uncommitted changes in 6 files (+58/−1)**. That code is Salesforce metadata and
  belongs in the Salesforce repo, not in Bruno. Only the API collection moves.
- Bruno's live workspace (`~/.config/bruno/default-workspace/workspace.yml`) **already** opens
  `/mnt/FILES/Projects/apis-collection/Intelipost`.
- The `bruno/Intelipost` copy on branch `Intelipost-API` is stale and **less safe** than the
  `apis-collection` copy:
  - `02 - Create Shipment Order.yml` hard-codes test-customer data (name, email, phone, a company
    tax ID, an address). The `apis-collection` copy uses `{{testCustomer*}}` secret variables.
  - `environments/Staging.yml` holds a **64-character `apiKey` value, without `secret: true`**.
    It was committed in `7aa1d9a` (2026-11-17) and pushed to `origin/Intelipost-API`. The GitHub
    API returns 404 for `rafaelsm993/tramontina-sf` without auth, so the repo is private or
    hidden. Its visibility was not confirmed with `gh`, which is not logged in.
  - In `apis-collection`, `apiKey` is empty with `secret: true`.
- No other repo under `/mnt/FILES/Projects` holds Bruno, Postman or `.http` collections. I checked
  `git ls-files` of `tramontina-sf`, `tramontina-cgapp` and `tauri-app`.

### C: sf-neovim-dx today
- The checkout lives inside the dotfiles at `plugins/sf-neovim-dx`. It is its own git repo with
  **0 commits and no remote**; everything is untracked. `.gitmodules` (untracked) registers it as a
  submodule that was never added.
- `https://github.com/rafaelsm993/sf-neovim-dx.git` exists, is public and is **empty**
  (`git ls-remote` returns no refs).
- `nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua:3-4` loads it from
  `$DOTFILES_PLUGINS` or `<dotfiles>/plugins/sf-neovim-dx`. Line 49 attaches
  `sf_neovim_dx.mirror`, which does two things:
  1. It watches `lua/**/*.lua` and reloads the plugin when idle. This is exactly the "edit the repo
     → Neovim follows" behaviour you asked for, and it stays.
  2. It runs `scripts/update-mirror.py` to fast-forward from GitHub every 6 h. This is wrong for a
     development checkout, and it goes.
- Gate wiring: `tests/run_all.sh:9,28-37`; `tests/nvim/test_sf_neovim_dx.lua:5`;
  `tests/nvim/reload_sf_neovim_dx.lua:5-6`; `scripts/bootstrap/phases/dotfiles.fish`
  (`sync_sf_neovim_dx_mirror` plus its call in `phase_stow`);
  `tests/test_bootstrap.fish::test_stow_prepares_salesforce_plugin_mirror`; `README.md:73-79`.
- `scripts/bootstrap/phases/projects.fish` clones every `scripts/projects.txt` row into
  `<FILES>/Projects/<dir>` (or `~/Projects`). The dotfiles repo is itself cloned there, so
  `<dotfiles>/../sf-neovim-dx` is always the plugin's place.
- **This replaces** Wave 0 (submodule) and Wave 1 (moving the updater) of
  `.hermes/plans/2026-12-18_125044-sf-neovim-dx-publish-and-oop-refactor.md`. Waves 2–6 of that plan
  still apply, but their paths change from `plugins/sf-neovim-dx/...` to
  `/mnt/FILES/Projects/sf-neovim-dx/...`. Regenerate that plan as v2 before executing it.

## Commands used throughout

- **G (dotfiles gate):**
  `cd /mnt/FILES/Projects/dotfiles && ./tests/run_all.sh > "$TMPDIR/gate.log" 2>&1; echo GATE_EXIT=$?`
  - Green means `GATE_EXIT=0`.
  - Baseline before any task (2026-12-20 15:50): `GATE_EXIT=0`, `# pass 37, fail 0`,
    `Ran 176 tests ... OK (skipped=1)`.
- **PY (screen-theme tests only):**
  `cd /mnt/FILES/Projects/dotfiles && /usr/bin/python3 -m unittest tests.python.test_screen_themes tests.python.test_upscale_background 2>&1 | tail -3`
- **PS (plugin suite):**
  `cd /mnt/FILES/Projects/sf-neovim-dx && nvim --headless -u NONE -i NONE -c 'set rtp^=.' -c 'luafile tests/run.lua'`
  - Green means the last line is `SF_NEOVIM_DX_TESTS_OK <n> files`.

---

## Part A — Upscale `rei` and make it a real preset

### Wave A1 — Upscaler and artwork (ends at a visual approval checkpoint)

#### Task A1.1: Upscaler tests — RED

**Create:** `tests/python/test_upscale_background.py`

```python
"""apps/screen-themes/upscale.py builds an ultrawide login background from an upstream clip."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load():
    path = ROOT / 'apps/screen-themes/upscale.py'
    spec = importlib.util.spec_from_file_location('screen_theme_upscale', path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class UpscaleBackground(unittest.TestCase):
    def setUp(self):
        self.module = load()

    def test_fill_matches_the_greeter_fill_mode(self):
        self.assertEqual(self.module.fill(3440, 1440),
                         'scale=3440:1440:force_original_aspect_ratio=increase:flags=lanczos,crop=3440:1440')

    def test_upscale_uses_the_anime_video_model_at_2x_with_bundled_models(self):
        argv = self.module.upscale_argv('/opt/esr/realesrgan-ncnn-vulkan', Path('in'), Path('out'), 1)
        self.assertEqual(argv, ['/opt/esr/realesrgan-ncnn-vulkan', '-i', 'in', '-o', 'out',
                                '-m', '/opt/esr/models', '-n', 'realesr-animevideov3', '-s', '2',
                                '-f', 'png', '-g', '1'])

    def test_encode_is_silent_high_quality_h264_at_the_source_rate(self):
        argv = self.module.encode_argv(Path('big'), '25/1', 3440, 1440, Path('out.mp4'))
        joined = ' '.join(argv)
        for part in ('-framerate 25/1', '-c:v libx264', '-crf 16', '-pix_fmt yuv420p',
                     '-movflags +faststart', '-an'):
            self.assertIn(part, joined)
        self.assertEqual(argv[argv.index('-vf') + 1], self.module.fill(3440, 1440))
        self.assertEqual(argv[-1], 'out.mp4')

    def test_pipeline_order_output_names_and_mangohud_guard(self):
        calls = []

        def fake_run(argv, **kwargs):
            calls.append((argv, kwargs))

        with tempfile.TemporaryDirectory() as out, \
                patch.object(self.module.subprocess, 'run', side_effect=fake_run), \
                patch.object(self.module, 'frame_rate', return_value='25/1'):
            video, still = self.module.upscale(Path('/src/rei.mp4'), Path('/src/rei.png'), Path(out),
                                               '/opt/esr/realesrgan-ncnn-vulkan', 1, 3440, 1440)
        programs = [Path(argv[0]).name for argv, _ in calls]
        self.assertEqual(programs, ['ffmpeg', 'realesrgan-ncnn-vulkan', 'ffmpeg', 'realesrgan-ncnn-vulkan', 'ffmpeg'])
        self.assertEqual((video.name, still.name), ('rei-3440x1440.mp4', 'rei-3440x1440.png'))
        for _, kwargs in calls:
            self.assertTrue(kwargs['check'])
            self.assertEqual(kwargs['env']['DISABLE_MANGOHUD'], '1')


if __name__ == '__main__':
    unittest.main()
```

Run **PY**. Expected RED: `FileNotFoundError: ... apps/screen-themes/upscale.py` in 4 errors.

#### Task A1.2: Upscaler — GREEN

**Create:** `apps/screen-themes/upscale.py`

```python
"""Upscale an upstream SilentSDDM animated background for an ultrawide login screen.

usage: upscale.py <clip.mp4> <placeholder.png> <out-dir> --realesrgan <binary> --gpu <id>
Writes <out-dir>/<clip stem>-<W>x<H>.mp4 and .png, cropped exactly like the greeter's
"fill" mode. Real-ESRGAN's anime-video model redraws line art at 2x, then lanczos fits it
to the screen; the clip is re-encoded silently (the greeter never plays sound).
"""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

MODEL = 'realesr-animevideov3'


def fill(width, height):
    """ffmpeg filter equal to background-fill-mode "fill": cover the screen, crop the centre."""
    return f'scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height}'


def extract_argv(video, frames):
    return ['ffmpeg', '-v', 'error', '-i', str(video), '-fps_mode', 'passthrough', str(frames / '%05d.png')]


def upscale_argv(binary, source, target, gpu):
    models = Path(binary).parent / 'models'
    return [str(binary), '-i', str(source), '-o', str(target), '-m', str(models),
            '-n', MODEL, '-s', '2', '-f', 'png', '-g', str(gpu)]


def encode_argv(frames, rate, width, height, output):
    return ['ffmpeg', '-v', 'error', '-y', '-framerate', rate, '-i', str(frames / '%05d.png'),
            '-vf', fill(width, height), '-c:v', 'libx264', '-preset', 'slow', '-crf', '16',
            '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', str(output)]


def still_argv(image, width, height, output):
    return ['ffmpeg', '-v', 'error', '-y', '-i', str(image), '-vf', fill(width, height),
            '-frames:v', '1', str(output)]


def frame_rate(video):
    result = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                             'stream=r_frame_rate', '-of', 'default=nw=1:nk=1', str(video)],
                            check=True, text=True, capture_output=True)
    return result.stdout.strip()


def run(argv):
    # MangoHud's implicit Vulkan layer crashes GPU tools on this host.
    subprocess.run(argv, check=True, env=dict(os.environ, DISABLE_MANGOHUD='1'))


def upscale(video, image, out_dir, binary, gpu, width, height):
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f'{video.stem}-{width}x{height}'
    clip, still = out_dir / (stem + '.mp4'), out_dir / (stem + '.png')
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        frames, large = work / 'frames', work / 'large'
        frames.mkdir()
        large.mkdir()
        run(extract_argv(video, frames))
        run(upscale_argv(binary, frames, large, gpu))
        run(encode_argv(large, frame_rate(video), width, height, clip))
        run(upscale_argv(binary, image, work / 'still.png', gpu))
        run(still_argv(work / 'still.png', width, height, still))
    return clip, still


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('video', type=Path)
    parser.add_argument('image', type=Path)
    parser.add_argument('out_dir', type=Path)
    parser.add_argument('--realesrgan', required=True, help='path to realesrgan-ncnn-vulkan')
    parser.add_argument('--gpu', type=int, required=True, help='Vulkan device id printed by realesrgan')
    parser.add_argument('--width', type=int, default=3440)
    parser.add_argument('--height', type=int, default=1440)
    args = parser.parse_args()
    for path in upscale(args.video, args.image, args.out_dir, args.realesrgan, args.gpu, args.width, args.height):
        print(path)


if __name__ == '__main__':
    main()
```

Run **PY**. Expected: the new 4 tests are OK, and `test_screen_themes` is unchanged (29 + 4 = `Ran 33 tests`, `OK`).

#### Task A1.3: Fetch the Real-ESRGAN binary into the cache (not the repo)

Run these one at a time from any directory:

1. `mkdir -p ~/.cache/dotfiles/realesrgan && cd ~/.cache/dotfiles/realesrgan`
2. `curl -L -o realesrgan.zip https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-ubuntu.zip`
3. `stat -c %s realesrgan.zip` → expected `46931474`. Stop if the size differs.
4. `sha256sum realesrgan.zip`: write the hash into the A1 handoff notes, so a later rerun can be
   compared against it.
5. `unzip -o realesrgan.zip -d . && chmod +x realesrgan-ncnn-vulkan`
6. `ls models | grep animevideov3-x2` → expected two lines: `realesr-animevideov3-x2.bin` and
   `realesr-animevideov3-x2.param`.

#### Task A1.4: Pick the RX 9070's Vulkan id

1. `cd ~/.cache/dotfiles/realesrgan`
2. `DISABLE_MANGOHUD=1 ./realesrgan-ncnn-vulkan -i (ls ~/.cache/dotfiles/screen-themes/backgrounds/*/rei.png) -o /tmp/esr-probe.png -m models -n realesr-animevideov3 -s 2 -g 0 2>&1 | grep -E '^\[[0-9]'`
   - Expected: lines like `[0 AMD Radeon RX 9070 ...]` and `[1 AMD Radeon Graphics ...]`.
3. Use the number in front of **RX 9070** as `GPU` below. It is the discrete card: the
   `renderD128` device with 17 GB of VRAM. The iGPU would take far longer.
4. `rm /tmp/esr-probe.png`

#### Task A1.5: Produce the artwork

1. `cd /mnt/FILES/Projects/dotfiles`
2. Check space: `df -h $TMPDIR | tail -1` must show at least 5 GB free. The 282 intermediate
   3840×2160 PNG frames take about 2–3 GB and are deleted afterwards.
3. Run, with `GPU` replaced by the id from A1.4:
   `/usr/bin/python3 -B apps/screen-themes/upscale.py (ls ~/.cache/dotfiles/screen-themes/backgrounds/*/rei.mp4) (ls ~/.cache/dotfiles/screen-themes/backgrounds/*/rei.png) apps/screen-themes/assets --realesrgan ~/.cache/dotfiles/realesrgan/realesrgan-ncnn-vulkan --gpu GPU`
   - Expected last two lines:
     `apps/screen-themes/assets/rei-3440x1440.mp4` and `apps/screen-themes/assets/rei-3440x1440.png`.
4. Verify the clip:
   `ffprobe -v error -show_entries stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames -of csv=p=0 apps/screen-themes/assets/rei-3440x1440.mp4`
   → expected exactly one line: `video,h264,3440,1440,25/1,282`. No `audio` line.
5. Verify the still: `file apps/screen-themes/assets/rei-3440x1440.png` → contains `3440 x 1440`.
6. Size: `du -h apps/screen-themes/assets/*`. If the mp4 is over **30 MB**, re-encode once with
   `-crf 18` (change `'16'` in `encode_argv` and its test together) and record both sizes.

#### Task A1.6: Before/after evidence (no install)

1. Write two comparison frames at the same instant:
   - Before: `ffmpeg -v error -y -ss 5 -i (ls ~/.cache/dotfiles/screen-themes/backgrounds/*/rei.mp4) -frames:v 1 -vf "scale=3440:1440:force_original_aspect_ratio=increase:flags=bilinear,crop=3440:1440" $TMPDIR/rei-before.png`
   - After: `ffmpeg -v error -y -ss 5 -i apps/screen-themes/assets/rei-3440x1440.mp4 -frames:v 1 $TMPDIR/rei-after.png`
2. Make one side-by-side crop of the character (800×500 from x=1400, y=250 of each) with PIL
   into `$TMPDIR/rei-compare.png`, and look at it. Lines must be visibly crisper on the right, with
   no halos or smeared detail.
3. Send `rei-compare.png` to the user.

**Checkpoint A1 (user approval required):** the user looks at `rei-compare.png` and says go or no-go.
- No-go: stop here. Delete `apps/screen-themes/assets/`, and keep `upscale.py` + its tests only if
  the user wants them.
- Nothing is installed or committed in A1.

### Wave A2 — `rei` as a fourth preset (keeps the upstream look)

#### Task A2.1: Builder tests — RED

**Modify:** `tests/python/test_screen_themes.py`

1. Line 25: change the expected IDs to
   `['anime-sea', 'moon-wreck', 'berserk', 'rei']`.
2. In `upstream_fixture` (lines 52–62), replace the `configs/rei.conf` line with:

```python
        (upstream / 'configs/rei.conf').write_text(
            '[General]\nscale = 1.0\nanimated-background-placeholder = rei.png\n'
            '[LockScreen]\nbackground = "rei.mp4"\nblur = 32\n'
            '[LoginScreen]\nbackground = "rei.mp4"\nblur = 0\n'
            '[LoginScreen.LoginArea]\nposition = "center"\n')
```

3. In `test_stage_preserves_upstream_and_has_only_local_assets`, change the loop tuple to
   `(('anime-sea', '.png'), ('moon-wreck', '.png'), ('berserk', '.jpg'), ('rei', '.png'))`.
   Then append, inside the `with` block after the loop:

```python
            rei = destination / 'silent-dotfiles-rei'
            self.assertTrue((rei / 'backgrounds/asset.mp4').is_file(), 'the ultrawide clip is installed')
            config = configparser.ConfigParser(interpolation=None)
            config.read(rei / 'configs/dotfiles.conf')
            self.assertEqual(config['LoginScreen']['background'], '"asset.mp4"')
            self.assertEqual(config['LockScreen']['background'], '"asset.mp4"')
            self.assertEqual(config['General']['animated-background-placeholder'], '"asset.png"')
            self.assertEqual(config['LockScreen']['blur'], '32', 'upstream look is kept')
            self.assertEqual(config['LoginScreen.LoginArea']['position'], '"center"', 'no dotfiles overlay')
```

4. In the helper fixture (line 131), change the tuple to `('anime-sea', 'moon-wreck', 'berserk', 'rei')`,
   and add after `test_allowlisted_selection_has_exact_bytes_and_mode`:

```python
    def test_rei_is_allowlisted(self):
        result = self.invoke(['rei'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.selected.read_text(), '[Theme]\nCurrent=silent-dotfiles-rei\n')
```

5. In class `UpstreamPresets` (added 2026-12-20), `rei` stops being an upstream-only config,
   so rename the fixture config `configs/rei.conf` to `configs/ken.conf`. Edit the fixture and the
   three tests that name it:
   - in `test_upstream_preview_selects_its_config_with_only_its_backgrounds`, replace every `rei` with
     `ken`, including `rei.mp4`/`rei.png`, the URLs and `configs/rei.conf`;
   - in `test_upstream_presets_are_preview_only`, use `'ken'`;
   - in `test_unknown_or_unsafe_names_are_rejected_before_any_work`, use `'../ken'`;
   - set the expected list in `test_list_shows_dotfiles_presets_then_upstream_configs` to
     `['anime-sea', 'moon-wreck', 'berserk', 'rei', 'ken', 'nord']`.

Run **PY**. Expected RED: `test_catalog_and_both_greeter_views` (3 ≠ 4 IDs),
`test_stage_preserves...` (no `silent-dotfiles-rei`), `test_rei_is_allowlisted` (exit 2), and
the list test (no `rei` in the catalog).

#### Task A2.2: Catalog entry

**Modify:** `apps/screen-themes/catalog.json`. Replace the whole file with:

```json
[
  {"id":"anime-sea","label":"Anime Sea","source":"wallpapers/Pictures/Wallpapers/Anime1.png"},
  {"id":"moon-wreck","label":"Moon Wreck","source":"wallpapers/Pictures/Wallpapers/Anime3.png"},
  {"id":"berserk","label":"Berserk","source":"wallpapers/Pictures/Wallpapers/Berserk.jpg"},
  {"id":"rei","label":"Rei","source":"apps/screen-themes/assets/rei-3440x1440.png","video":"apps/screen-themes/assets/rei-3440x1440.mp4","config":"rei"}
]
```

What the keys mean:
- `source` is the still image. It becomes `asset.png` and the Noctalia lock wallpaper.
- `video` and `config` together mean: use upstream `configs/<config>.conf` as is, with only the
  backgrounds swapped, and no dotfiles overlay.

#### Task A2.3: Builder — GREEN

**Modify:** `apps/screen-themes/build.py`

1. Line 11: `IDS = ('anime-sea', 'moon-wreck', 'berserk', 'rei')`
2. Add `import re` to the imports.
3. Insert above `def render(asset):`:

```python
def retarget(base, image, video):
    """Keep an upstream preset's look; only point its backgrounds at our ultrawide artwork."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(base)
    for section in ('General', 'LockScreen', 'LoginScreen'):
        if not parser.has_section(section):
            parser.add_section(section)
    for section in ('LockScreen', 'LoginScreen'):
        parser[section]['background'] = json.dumps(video)
    parser['General']['animated-background-placeholder'] = json.dumps(image)
    output = io.StringIO()
    parser.write(output)
    return output.getvalue()
```

4. Replace the validation loop in `stage` (from `for item in catalog:` to `raise FileNotFoundError(source)`) with:

```python
    for item in catalog:
        if 'config' in item and not re.fullmatch(r'[a-z0-9-]+', item['config']):
            raise ValueError('unsafe upstream config name')
        for key in ('source', 'video'):
            if key not in item:
                continue
            source = (repo / item[key]).resolve()
            source.relative_to(repo.resolve())
            if not source.is_file():
                raise FileNotFoundError(source)
```

5. In the variant loop, replace the line
   `(target / 'configs/dotfiles.conf').write_text(compose(base_config, asset))` with:

```python
        if 'config' in item:
            video = 'asset' + Path(item['video']).suffix.lower()
            shutil.copyfile(repo / item['video'], target / 'backgrounds' / video)
            base = (upstream / 'configs' / (item['config'] + '.conf')).read_text()
            (target / 'configs/dotfiles.conf').write_text(retarget(base, asset, video))
        else:
            (target / 'configs/dotfiles.conf').write_text(compose(base_config, asset))
```

#### Task A2.4: Controller and root helper

1. `apps/screen-themes/app.py`: in the `IDS = (...)` line, change it to
   `IDS = ('anime-sea', 'moon-wreck', 'berserk', 'rei')`.
   - No other change: `apply_theme` already uses `asset.png` (the 3440×1440 still) as the
     Noctalia lock wallpaper.
   - `upstream_presets()` already excludes `IDS`, so `rei` is now listed once, as a real preset.
2. `scripts/login-theme-select`, line 5: change it to
   `case "$1" in anime-sea|moon-wreck|berserk|rei) preset=$1 ;; *) exit 2 ;; esac`

Run **PY**. Expected: `OK`, with the same test count as after A2.1.

#### Task A2.5: Bootstrap install and activation checks

**Modify:** `scripts/bootstrap/phases/login.fish`

1. Line 6: change the dry-run message to `would acquire SilentSDDM at $pin, build and install five managed runtime directories`.
2. The `set -l names ...` line becomes:
   `set -l names silent-dotfiles-core silent-dotfiles-anime-sea silent-dotfiles-moon-wreck silent-dotfiles-berserk silent-dotfiles-rei`
3. The selection guard regex becomes:
   `'^Current=silent-dotfiles-(anime-sea|moon-wreck|berserk|rei)$'`
4. In `phase_loginactivate`, change `for name in core anime-sea moon-wreck berserk` to
   `for name in core anime-sea moon-wreck berserk rei`, and add directly after the
   `missing preset config or artwork` block (still inside `if test $name != core`):

```fish
            if test $name = rei; and not test -r $folder/backgrounds/asset.mp4
                log_error "missing animated background: $folder"
                return 1
            end
```

**Modify:** `tests/fish/test_login.fish:22`. In the printed fixture build, change
`for name in ("core","anime-sea","moon-wreck","berserk"):` to
`for name in ("core","anime-sea","moon-wreck","berserk","rei"):`, and append to that same printf
argument list (before `>$fixture/...`) one more element:
`'(stage/"silent-dotfiles-rei"/"backgrounds"/"asset.mp4").write_bytes(b"fixture")'`

Run `cd /mnt/FILES/Projects/dotfiles && fish --no-config tests/fish/test_login.fish | tail -2`
→ expected last line `DOTFILES_LOGIN_OK`.

#### Task A2.6: Docs, then the gate

1. `docs/LOGIN-AND-LOCK.md`:
   - In the `list` paragraph, change "the three IDs" to "the four IDs".
   - Add after the preview-only paragraph:

     `` `rei` is the SilentSDDM Rei animation, upscaled for 3440×1440 with `apps/screen-themes/upscale.py` (Real-ESRGAN `realesr-animevideov3`, see the script's docstring); it keeps upstream `rei.conf` and only swaps its backgrounds. ``
2. Run **G** → `GATE_EXIT=0`. In `$TMPDIR/gate.log`: `# pass 37`, Python `Ran 181 tests` (176 + 4 upscale + 1 `test_rei_is_allowlisted`), `OK (skipped=1)`.
3. Run `git -C /mnt/FILES/Projects/dotfiles diff --check` → no output.

#### Task A2.7: Install and switch (user, sudo)

1. `cd /mnt/FILES/Projects/dotfiles && ./bootstrap.fish --profile desktop --only login`
   - It asks for your sudo password and installs five theme folders. No services are touched.
   - Expected last line: `login theme assets installed; no display-manager services changed`.
2. `dotfiles-screen-theme preview rei`
   - A sharp, full-width Rei in a test-mode window. Close it when done.
3. `dotfiles-screen-theme apply rei`
   - It asks for your password (pkexec). Expected: `Theme selected: rei. ...`.
   - The real login screen changes at your **next** login. Nothing restarts now.

**Checkpoint A (user):**
```
git -C /mnt/FILES/Projects/dotfiles add apps/screen-themes/upscale.py apps/screen-themes/assets apps/screen-themes/catalog.json apps/screen-themes/build.py apps/screen-themes/app.py scripts/login-theme-select scripts/bootstrap/phases/login.fish tests/fish/test_login.fish tests/python/test_upscale_background.py tests/python/test_screen_themes.py docs/LOGIN-AND-LOCK.md
```
Then `git -C /mnt/FILES/Projects/dotfiles commit -m "Add sharp ultrawide Rei login preset"`.

Note: `apps/screen-themes/` and `tests/python/test_screen_themes.py` are still untracked from the
earlier login work. The `add` above therefore also adds those older files. That is intended:
they are the same feature.

---

## Part B — `tramontina-sf-intelipost` and the Bruno collection

Nothing to build: `apis-collection/Intelipost` is already the authoritative, sanitized collection,
and Bruno already opens it. The work is to remove the stale copy and close the key exposure.

### Task B1: Rotate the Intelipost staging API key (user)

1. In the Intelipost portal, revoke the staging key that was committed in `7aa1d9a`, and create
   a new one.
2. In Bruno, open collection **Intelipost** → environment **Staging** → paste the new key into
   `apiKey`. It is already `secret: true`, so Bruno stores it encrypted and it never reaches git.
3. If Salesforce uses the same key (Named Credential / External Credential for Intelipost), update
   it there too. Not checked: the org is not inspected in this plan.

### Task B2: Remove the stale collection from branch `Intelipost-API` (user commit)

1. `git -C /mnt/FILES/Projects/tramontina-sf-intelipost rm -r -q bruno`
2. Remove the line `!/bruno` from `/mnt/FILES/Projects/tramontina-sf-intelipost/.gitignore`
   (the agent may make this one-line edit during execution).
3. Check: `git -C /mnt/FILES/Projects/tramontina-sf-intelipost status --short`
   - Expected: 7 `D  bruno/Intelipost/...` lines, ` M .gitignore`, and your 6 untouched Apex
     `M` lines.
4. `git -C /mnt/FILES/Projects/tramontina-sf-intelipost commit -m "Move Intelipost Bruno collection to apis-collection" -- bruno .gitignore`
   - Commit only these paths. The Apex changes stay uncommitted.
5. `git -C /mnt/FILES/Projects/tramontina-sf-intelipost push`

Verification (agent, read-only):
- `git -C /mnt/FILES/Projects/tramontina-sf ls-tree -r --name-only origin/Intelipost-API -- bruno`
  → no output (after a `git fetch`).
- `grep -n '^    path:' ~/.config/bruno/default-workspace/workspace.yml` → still the two
  `apis-collection` paths.

### Task B3: Keep the worktree until the Apex work lands

- Do **not** delete `/mnt/FILES/Projects/tramontina-sf-intelipost` now: it holds 6 uncommitted
  Apex files.
- After `Intelipost-API` is merged and the folder is clean
  (`git -C /mnt/FILES/Projects/tramontina-sf-intelipost status --short` prints nothing), remove it with:
  `git -C /mnt/FILES/Projects/tramontina-sf worktree remove ../tramontina-sf-intelipost`
  - This deletes only the worktree folder. The branch stays in `tramontina-sf`.

Rule going forward: API collections and their environments (Intelipost, Marketing Cloud, any new
integration) live only in `/mnt/FILES/Projects/apis-collection/<Integration>/`. Integration *code*
(Apex, LWC, metadata) stays in the Salesforce repo.

---

## Part C — sf-neovim-dx as its own repo, loaded live by the dotfiles

Result:
- The plugin lives only in `/mnt/FILES/Projects/sf-neovim-dx` (pushed to GitHub).
- The dotfiles hold no copy, only `salesforce_sf.lua` pointing at it.
- Saving a plugin file reloads the plugin in running Neovim once Salesforce work is idle.
- On a new machine, `./bootstrap.fish --with projects` clones it next to the dotfiles.

### Task C1: Move the checkout out of the dotfiles

1. Close Neovim sessions that have Salesforce files open: they hold the old path.
2. `mv /mnt/FILES/Projects/dotfiles/plugins/sf-neovim-dx /mnt/FILES/Projects/sf-neovim-dx`
3. `rmdir /mnt/FILES/Projects/dotfiles/plugins`
4. `rm /mnt/FILES/Projects/dotfiles/.gitmodules`
   - It is untracked and only registers this never-added submodule.
5. Check: `git -C /mnt/FILES/Projects/sf-neovim-dx status -sb | head -1` → `## No commits yet on main`.

Why `mv` and not `git clone`: the GitHub repo is empty, so a clone would contain nothing. Moving
keeps the existing local repo, which becomes the clone once Task C7 pushes it.

### Task C2: Plugin — watcher only, no self-update — RED

**Create:** `/mnt/FILES/Projects/sf-neovim-dx/tests/test_watch.lua`

```lua
local mirror = require 'sf_neovim_dx.mirror'
assert(mirror.check == nil, 'the plugin never fetches its own updates')

local dir = vim.fn.tempname()
vim.fn.mkdir(dir .. '/lua', 'p')
local stop, extra = mirror.attach(dir, { reload_when_idle = function() end }, function() end)
assert(type(stop) == 'function' and extra == nil, 'attach returns only its stop function')
stop()

vim.env.SF_NEOVIM_DX_WATCH = '0'
assert(mirror.attach(dir, {}, function() end) == nil, 'SF_NEOVIM_DX_WATCH=0 disables the watcher')
vim.env.SF_NEOVIM_DX_WATCH = nil
vim.fn.delete(dir, 'rf')
```

Run **PS**. Expected RED: `test_watch.lua: ... the plugin never fetches its own updates`.

### Task C3: Plugin — GREEN

1. `rm /mnt/FILES/Projects/sf-neovim-dx/scripts/update-mirror.py /mnt/FILES/Projects/sf-neovim-dx/tests/test_mirror.py`
2. Replace `/mnt/FILES/Projects/sf-neovim-dx/lua/sf_neovim_dx/mirror.lua` with:

```lua
---Reload the plugin when its Lua files change on disk, without interrupting active Salesforce work.
---Set SF_NEOVIM_DX_WATCH=0 to disable.
local M = {}

---@param dir string the plugin checkout
---@param lifecycle table runs a callback once no command or comparison is active
---@param reload fun() reloads the plugin (e.g. `:Lazy reload sf-neovim-dx`)
---@return fun()|nil stop
function M.attach(dir, lifecycle, reload)
  if vim.env.SF_NEOVIM_DX_WATCH == '0' then return end
  local api, uv = vim.api, vim.uv
  dir = assert(uv.fs_realpath(dir))
  local group = api.nvim_create_augroup('SfNeovimDxWatch', { clear = true })
  local timer = assert(uv.new_timer())
  local function snapshot()
    local result = {}
    for _, path in ipairs(vim.fn.glob(dir .. '/lua/**/*.lua', false, true)) do
      local stat = uv.fs_stat(path)
      if stat then result[path] = { stat.mtime.sec, stat.mtime.nsec, stat.size, stat.ino } end
    end
    return result
  end
  local previous = snapshot()
  local stopped = false
  local function stop()
    if stopped then return end
    stopped = true
    timer:stop()
    timer:close()
    api.nvim_del_augroup_by_id(group)
  end
  local function request()
    lifecycle:reload_when_idle(function()
      if stopped then return end
      for path in pairs(snapshot()) do
        local chunk, err = loadfile(path)
        if not chunk then
          vim.notify('[SF] Plugin reload skipped: ' .. err, vim.log.levels.WARN)
          return
        end
      end
      stop()
      reload()
    end)
  end
  local function check()
    if stopped then return end
    local current = snapshot()
    if not vim.deep_equal(previous, current) then
      previous = current
      request()
    end
  end
  timer:start(900, 900, vim.schedule_wrap(check))
  timer:unref()
  api.nvim_create_autocmd('BufWritePost', {
    group = group,
    callback = function(ev)
      local path = uv.fs_realpath(ev.file)
      if path and vim.startswith(path, dir .. '/lua/') then check() end
    end,
  })
  api.nvim_create_autocmd('VimLeavePre', { group = group, once = true, callback = stop })
  return stop
end

return M
```

3. `/mnt/FILES/Projects/sf-neovim-dx/README.md`, last paragraph: delete exactly the text
   `` and `python3 tests/test_mirror.py` ``, then append this sentence to the end of that paragraph:
   `` Editing the checkout reloads the plugin in running Neovim once Salesforce work is idle; set `SF_NEOVIM_DX_WATCH=0` to disable. ``
4. Check nothing still references the removed code:
   `grep -rnE "update-mirror|test_mirror|DOTFILES_MIRROR|check_upstream|sf_neovim_dx_update_scheduled" /mnt/FILES/Projects/sf-neovim-dx`
   → no output.

Run **PS** → `SF_NEOVIM_DX_TESTS_OK 12 files` (the 11 existing `.lua` test files plus `test_watch.lua`).

### Task C4: Dotfiles lazy spec points at the sibling repo

**Modify:** `nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua`

1. Replace lines 1–7 (from `local config =` through the `end` of the `if not mirror ...` block) with:

```lua
local config = vim.uv.fs_realpath(vim.fn.stdpath 'config' .. '/init.lua')
local dotfiles = config and vim.fs.dirname(vim.fs.dirname(vim.fs.dirname(vim.fs.dirname(config))))
-- sf-neovim-dx is its own repository, cloned next to the dotfiles (bootstrap `projects` phase).
local plugin_dir = vim.env.SF_NEOVIM_DX_DIR or (dotfiles and vim.fs.dirname(dotfiles) .. '/sf-neovim-dx')
if not plugin_dir or not vim.uv.fs_stat(plugin_dir .. '/lua/sf_neovim_dx/init.lua') then
  return {} -- not cloned on this machine: ./bootstrap.fish --profile desktop --only projects
end
```

2. Change `dir = mirror,` to `dir = plugin_dir,`.
3. Replace the line `sf.check_upstream, sf.stop_mirror = require('sf_neovim_dx.mirror').attach(mirror, sf.lifecycle, function() vim.cmd 'Lazy reload sf-neovim-dx' end)` with:

```lua
        sf.stop_watch = require('sf_neovim_dx.mirror').attach(plugin_dir, sf.lifecycle, function() vim.cmd 'Lazy reload sf-neovim-dx' end)
```

4. Check: `grep -n 'mirror\b\|DOTFILES_PLUGINS' nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua`
   → only the `require('sf_neovim_dx.mirror')` module name.

### Task C5: Dotfiles tests and gate wiring

1. `tests/run_all.sh`:
   - Line 9 becomes these two lines:

```bash
test -f "${SF_NEOVIM_DX_DIR:-../sf-neovim-dx}/lua/sf_neovim_dx/init.lua" || { echo 'sf-neovim-dx is not cloned next to the dotfiles: ./bootstrap.fish --profile desktop --only projects' >&2; exit 1; }
export SF_NEOVIM_DX_DIR="$(realpath "${SF_NEOVIM_DX_DIR:-../sf-neovim-dx}")" SF_NEOVIM_DX_WATCH=0 CODEDIFF_WATCHER_NO_AUTO_INSTALL=1
```

   - Line 28: `(cd plugins/sf-neovim-dx && ...` becomes `(cd "$SF_NEOVIM_DX_DIR" && ...`
     (the rest of the line is unchanged).
   - Delete line 30 (`/usr/bin/python3 plugins/sf-neovim-dx/tests/test_mirror.py`).
   - Replace lines 33–36 with:

```bash
cp -r "$SF_NEOVIM_DX_DIR" "$t/sf-neovim-dx"
SF_NEOVIM_DX_DIR="$t/sf-neovim-dx" SF_NEOVIM_DX_WATCH=1 \
  nvim --headless -i NONE -c 'doautocmd VimEnter' -c 'luafile tests/nvim/reload_sf_neovim_dx.lua' 2>&1 | tee "$t/reload.log"
```

2. `tests/nvim/reload_sf_neovim_dx.lua`:
   - Line 1 comment: `-- Run only against an isolated copy of the plugin checkout. Never edits the live plugin.`
   - Replace lines 5–6 with:

```lua
  local root = assert(vim.env.SF_NEOVIM_DX_DIR)
  local file = root .. '/lua/sf_neovim_dx/init.lua'
```

3. `tests/nvim/test_sf_neovim_dx.lua`:
   - Line 1 comment: `-- sf-neovim-dx loads from its own checkout and opens org-vs-local diffs in CodeDiff.`
   - Replace lines 5–6 with:

```lua
local checkout = vim.env.SF_NEOVIM_DX_DIR
assert(plugin and plugin.dir == checkout, 'sf_neovim_dx not loaded from its checkout: ' .. vim.inspect(plugin and plugin.dir))
```

4. `scripts/bootstrap/phases/dotfiles.fish`: delete the whole `function sync_sf_neovim_dx_mirror ... end`
   block, and the line `sync_sf_neovim_dx_mirror; or return 1` in `phase_stow`.
5. `scripts/projects.txt`: add after the `dotfiles|...` line:

```text
# Neovim Salesforce plugin; the dotfiles load it from here (nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua).
sf-neovim-dx|rafaelsm993/sf-neovim-dx||
```

6. `tests/test_bootstrap.fish`: replace the whole function `test_stow_prepares_salesforce_plugin_mirror` with:

```fish
function test_projects_clones_sf_neovim_dx_next_to_dotfiles
    set -l out (_boot --dry-run --profile desktop --only projects)
    if not string match -q -- '*gh repo clone rafaelsm993/sf-neovim-dx */Projects/sf-neovim-dx' $out
        assert_contains 'sf-neovim-dx already cloned' $out; or return 1
    end
    for profile in desktop wsl
        set -l stow (_boot --dry-run --profile $profile --only stow)
        if string match -q -- '*Plugin mirror*' $stow
            echo '    stow still manages the old in-repo plugin mirror'
            return 1
        end
    end
end
```

7. `README.md`, lines 73–79 (the paragraph under `## Salesforce in Neovim`): replace with:

```markdown
The Salesforce mappings live in [sf-neovim-dx](https://github.com/rafaelsm993/sf-neovim-dx),
its own repository, cloned next to this one by the opt-in `projects` phase
(`../sf-neovim-dx`; override with `SF_NEOVIM_DX_DIR`). Neovim loads that working tree directly:
saving a plugin file reloads it once Salesforce work and diff tabs are idle. `<leader>F=` compares
your live buffer, or everything listed in the current `package.xml`, against the org.
```

8. Stale-reference check:
   `grep -rnE "plugins/sf-neovim-dx|DOTFILES_PLUGINS|DOTFILES_MIRROR|sync_sf_neovim_dx_mirror|test_mirror" /mnt/FILES/Projects/dotfiles --exclude-dir=.git --exclude-dir=.hermes`
   → no output.

Run **F** (StyLua):
- `cd /mnt/FILES/Projects/dotfiles && ~/.local/share/nvim/mason/bin/stylua --config-path nvim/.config/nvim/.stylua.toml nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua tests/nvim/test_sf_neovim_dx.lua tests/nvim/reload_sf_neovim_dx.lua /mnt/FILES/Projects/sf-neovim-dx/lua /mnt/FILES/Projects/sf-neovim-dx/tests`
- Then the same command with `--check` → no output.

Run **G** → `GATE_EXIT=0`. In `$TMPDIR/gate.log`:
- `SF_NEOVIM_DX_TESTS_OK 12 files`
- `DOTFILES_NVIM_TESTS_OK`
- `SF_NEOVIM_DX_RELOAD_OK`
- `# pass 37`: the replaced bootstrap test keeps the count.

### Task C6: Live check in a real Neovim

1. Open a fresh Neovim in an sfdx project. `:lua print(require('lazy.core.config').plugins['sf-neovim-dx'].dir)`
   → `/mnt/FILES/Projects/sf-neovim-dx`.
2. In another terminal, add a blank line to `/mnt/FILES/Projects/sf-neovim-dx/lua/sf_neovim_dx/init.lua`
   and save it.
3. Within about 2 seconds `:Lazy` shows `sf-neovim-dx` reloaded, and `<leader>Fo` still opens the org picker.
4. Remove the blank line again.

### Task C7: Publish (user)

One command per step, from any directory:

1. `gh auth login`
2. `gh auth setup-git`
3. `git -C /mnt/FILES/Projects/sf-neovim-dx add -A`
4. `git -C /mnt/FILES/Projects/sf-neovim-dx commit -m "Initial release"`
5. `git -C /mnt/FILES/Projects/sf-neovim-dx remote add origin https://github.com/rafaelsm993/sf-neovim-dx.git`
6. `git -C /mnt/FILES/Projects/sf-neovim-dx push -u origin main`
7. Commit the dotfiles side (only these paths):
   `git -C /mnt/FILES/Projects/dotfiles add nvim/.config/nvim/lua/custom/plugins/salesforce_sf.lua tests/run_all.sh tests/nvim/test_sf_neovim_dx.lua tests/nvim/reload_sf_neovim_dx.lua scripts/bootstrap/phases/dotfiles.fish scripts/projects.txt tests/test_bootstrap.fish README.md`
   then `git -C /mnt/FILES/Projects/dotfiles commit -m "Load sf-neovim-dx from its own repository"`

Verification (agent, read-only):
- `git ls-remote https://github.com/rafaelsm993/sf-neovim-dx.git` → one `refs/heads/main` line.
- `git -C /mnt/FILES/Projects/sf-neovim-dx status -sb | head -1` → `## main...origin/main`.
- `git -C /mnt/FILES/Projects/dotfiles ls-files plugins .gitmodules` → no output.

---

## Test ledger

| After | Dotfiles Python | Fish bootstrap | Plugin suite | Other markers |
| --- | --- | --- | --- | --- |
| Baseline (measured 2026-12-20) | 176 | 37 | 11 files + `test_mirror.py` | NVIM, RELOAD OK |
| A1 | 180 | 37 | unchanged | unchanged |
| A2 | 181 | 37 | unchanged | `DOTFILES_LOGIN_OK` |
| C | 181 | 37 (1 test replaced) | 12 files, no Python | NVIM, RELOAD OK |

## Risks, tradeoffs, open questions

- **Q1 — cover-screen blur (decide before A2.7):** upstream `rei.conf` blurs the first screen
  (the clock cover, `[LockScreen] blur = 32`). The login screen behind it is sharp. If the
  "blurry" you saw was the cover screen, the upscale alone won't change it. Default in this plan:
  **keep upstream** (blur 32). The alternative is to add `parser['LockScreen']['blur'] = '0'` to
  `retarget` plus one test assertion.
- **Repo size:** the clip adds roughly 10–30 MB to a public repo whose `.git` is 20 MB today, and every
  re-encode adds that again. The alternative is Git LFS, or regenerating on install (needs a GPU and
  a 47 MB download on every machine). Default: commit once.
- **Licence/public repo:** the Rei clip comes from SilentSDDM (GPL-3.0), which already
  redistributes it. Committing a derived version keeps that licence. The source attribution is in
  the `upscale.py` docstring and `docs/LOGIN-AND-LOCK.md`.
- **Upscale quality is unproven until A1.6.** Real-ESRGAN can over-smooth texture or add ringing.
  That is why A2 waits for the user's go.
- **Decode cost:** 3440×1440 h264 at 25 fps is decoded by the greeter (Qt Multimedia/FFmpeg). Light
  for this CPU, but the greeter video path is only seen at a real login.
- **B — git history still contains the key.** Removing the folder doesn't erase commit `7aa1d9a`.
  Rotation (B1) is the real fix. Rewriting `Intelipost-API` history is possible but disruptive for a
  pushed branch. Not planned unless you ask.
- **C — fresh machines:** the Salesforce mappings appear only after the opt-in `projects` phase
  clones the plugin. Without it, `salesforce_sf.lua` returns `{}` and Neovim starts normally. The
  gate now fails with a clear message instead of passing without the plugin.
- **C — the 2026-12-18 OOP plan** must be regenerated as v2 (new paths, no Waves 0–1) before it is
  executed.
