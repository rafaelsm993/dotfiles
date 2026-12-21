# OBS instant replay

| Key | Action |
| --- | --- |
| Shift+Alt+F1 | Start recording; press again to stop. A small `● REC 01:23` pill shows top-right while recording. |
| Shift+Alt+F2 | Save the last 20 s as `~/Videos/Instant Replay <date>.mp4`. No scene switch. |

Recordings are saved as `~/Videos/Recording <date>.mp4`.

## How it works

OBS cannot grab global hotkeys on Wayland, so both keys are Hyprland binds (`config/desktop/hypr/.config/hypr/hyprland.lua`)
that run `obs-replay`, a dependency-free obs-websocket 5 client (`config/apps/obs/.local/bin/obs-replay`). It reads the
port and password from OBS's own `plugin_config/obs-websocket/config.json`.

- At login Hyprland starts OBS in the tray with the replay buffer on, and `obs-rec-overlay` (GTK4 layer-shell).
  OBS must be running: if it is not, the keys only show an "OBS is not running" notification. F2 can only save
  footage OBS has already buffered.
- `obs-replay setup` creates a **Gameplay** scene holding only a *Game Capture* (obs-vkcapture) source and makes it
  the program scene, so clips contain just the game. Your old `Scene` is left untouched.
- `apps/obs/configure.py` (bootstrap phase `obs`, run with OBS closed) sets the replay buffer (20 s, 512 MB cap),
  file names, Advanced output mode with FFmpeg VAAPI H.264 on the GPU with most VRAM (CBR 20 Mbps, 2 s keyframes),
  and enables the websocket (keeps an existing password, file mode 600). The phase also adds ufw rules so only
  this PC can reach port 4455.

## Game capture

Games must load the capture layer: Steam → game → Properties → Launch Options

- `obs-gamecapture %command%`
- with gamescope (CS2 4:3): `gamescope -w 1280 -h 960 -W 3440 -H 1440 -r 180 -f -S fit -- obs-gamecapture %command%`

## Troubleshooting

- Run `obs-replay record|replay|setup` in a terminal: it prints the same message as the notification.
- "websocket is disabled": close OBS, run `./bootstrap.fish --profile desktop --only obs`.
- "Game Capture plugin missing": `./bootstrap.fish --profile desktop --only flatpak`.
- Black Game Capture: the game was not started through `obs-gamecapture`.
- No REC pill: `pacman -Q gtk4-layer-shell`, then run `obs-rec-overlay` in a terminal for the error.
