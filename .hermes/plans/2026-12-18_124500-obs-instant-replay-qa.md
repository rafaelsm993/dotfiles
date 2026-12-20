# OBS instant replay — Q&A decisions

Answers for `2026-12-18_120352-obs-instant-replay.md`, recorded 2026-12-18. Planning only; nothing implemented.
**The original plan needs revision before execution** (see "Required plan changes"); do not execute Tasks 2, 4 and 5
as written.

## Decisions

- **Q1. Shift+Alt+F1:** toggles. The first press starts recording and the next press stops it. Unchanged from the plan.
- **Q2. Shift+Alt+F2:** **save only.** No scene switch and no on-screen playback. The clip is saved quietly with a
  name that is easy to tell apart from full recordings.
- **Q2b (new requirement):** show **a small on-screen overlay while a recording is running**.
- **Q3. Network:** block TCP 4455 for every machine except this PC.
- **Q4. Encoder:** use the RX 9070 hardware encoder (VAAPI). Bootstrap sets it and pins it.
- **Q5. Extras:** none this round: no audio split, shader, transition or widget.

## Required plan changes

- **Task 2 — replay becomes save-only.**
  - Remove playback, the scene switch, media polling and the `Instant Replay` scene.
  - `replay()` behaves as follows:
    - If the buffer is inactive, it starts the buffer and notifies.
    - Otherwise it saves, waits for the new path and notifies `Instant replay saved: <file>`.
  - Keep a `Gameplay` scene with only the Game Capture source, so replays and recordings show just the game.
  - Tests drop the playback assertions and assert that `SetCurrentProgramScene` is never called during `replay`.
- **File names (Task 3).** Set these in the profile:
  - `[SimpleOutput]`/`[AdvOut]` replay prefix: `RecRBPrefix=Instant Replay`.
  - `[Output] FilenameFormatting=Recording %CCYY-%MM-%DD %hh-%mm-%ss`.
  - OBS prefixes replay names with the replay prefix and builds them from the same format. Before pinning the expected
    names in tests, check the exact composition with one real save; replays may come out as
    `Instant Replay Recording <date>`. If they do, use `FilenameFormatting=%CCYY-%MM-%DD %hh-%mm-%ss` with
    `RecRBPrefix=Instant Replay` and a recording suffix or folder instead.
  - Fallback if the names cannot be told apart cleanly: separate folders, `~/Videos/OBS/Recordings` and
    `~/Videos/OBS/Instant Replays`. Advanced mode has separate paths for these.
- **Recording overlay (new task).**
  - **Requirement:** a small "● REC" pill with an elapsed timer, top-right of the focused monitor. It shows only while
    OBS is recording and must not take keyboard or mouse input.
  - **Not captured:** the overlay never appears in the recording, because the Game Capture source records only the game
    surface. Verify this on a real recording.
  - **Trigger:** `obs-replay record` starts the indicator when `ToggleRecord` reports active and stops it when inactive.
    A watcher polls `GetRecordStatus` every second, so the indicator also clears if recording stops from inside OBS.
  - **Candidate A — Noctalia (preferred):** Noctalia is already the shell, adds no dependency and follows the theme.
    Before choosing it, prove that a Noctalia plugin or desktop widget can show and hide on demand. `osd-show` is only
    transient, so it cannot be used alone.
  - **Candidate B — standalone fallback:** a GTK4 layer-shell overlay window. It needs `gtk4-layer-shell` (not
    installed; `python-gobject` is). Add it to `scripts/packages-desktop.txt` if this route is chosen.
  - **Tests:** the indicator lifecycle uses the fake OBS (start → shown, stop → hidden, external stop → hidden within
    2 s). A real check over fullscreen CS2/gamescope needs screenshots.
- **Firewall (Task 4).** `ufw` is active (firewalld/nftables inactive).
  - **Rules:** `sudo ufw allow from 127.0.0.1 to any port 4455 proto tcp` and `sudo ufw deny 4455/tcp`. Add the deny
    after the allow, so the localhost rule is matched first.
  - **Bootstrap:** add both to the `obs` phase as idempotent, sudo-guarded `run` steps, checking `ufw status` first.
  - **Tests:** a fish dry-run test asserts both `would run` lines.
  - **Verify:** `sudo ufw status | grep 4455` shows ALLOW from 127.0.0.1 and DENY otherwise.
  - **Loopback caveat:** Arch's ufw already allows the loopback interface (`-i lo`), so the deny mainly stops LAN
    clients. That is the goal.
- **VAAPI encoder (Task 3 + new acceptance step).**
  - Switch the profile to `[Output] Mode=Advanced` and use the VAAPI H.264 encoder for recordings and the replay buffer
    (replays use the recording encoder in Advanced mode).
  - Pin the keys from a real save rather than guessing:
    1. Close OBS and back up the profile.
    2. In OBS: Settings → Output → Output Mode **Advanced** → Recording → Encoder **FFmpeg VAAPI H.264**. Then set
       Rate Control CQP, QP ~20 and keyframe interval 2 s.
    3. Close OBS and read back `basic.ini` `[AdvOut] RecEncoder=…` and `recordEncoder.json`.
  - Copy those exact values into `configure.py`, with tests asserting them.
  - Also set `[AdvOut] RecFilePath`, `RecRB=true`, `RecRBTime=20` and `RecRBSize=512` (512 MB cap).
  - Keep `Mode=Simple` untouched if the VAAPI encoder ID is missing from `GetVideoEncoderList`-equivalent output on that
    machine; for example, the bootstrap should not break on a non-AMD PC. Warn instead.
  - **Acceptance:** CS2 frame rate with the buffer active is within a few percent of baseline (MangoHud), and the
    `ffprobe` codec reads `h264`.
- **Keymaps / Task 5:** update the F2 description to `-- OBS: save instant replay (last 20 s)`.
- **Docs:** drop the Instant Replay scene description; document the file naming, the REC overlay and the firewall rule.

## Verified facts used above

- `ufw` is active; firewalld, nftables and iptables services are inactive.
- `python-gobject` 3.58.2 is installed; `gtk4-layer-shell` is not.
- Noctalia offers `osd-show` (transient), `plugin`/`plugins` and desktop widgets. None of these has been proven yet to
  give a persistent toggleable indicator.
- The GPU is an RX 9070 (Navi 48) at `renderD128`, plus the iGPU at `renderD129`. `vainfo` encode profiles were not
  listed in this check, so confirm `VAEntrypointEncSlice` for H.264 during execution.
