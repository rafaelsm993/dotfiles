# MangoHud presets (installed 0.8.4)

Native MangoHud configuration, not a cycling script:

- **Right Ctrl + F11:** show/hide. Startup remains hidden.
- **Right Ctrl + F9:** Minimal → Balanced → Full → Minimal.
- **Right Ctrl + F10:** move overlay; **Right Ctrl + F8:** reset FPS statistics.
- **Right Ctrl + F4:** reload configuration. Existing F1/F2/F3 bindings remain
  unchanged; no FPS limits, logging output directory, automatic logging or upload
  permission are enabled by these profiles.

Example: press Right Ctrl + F11 to see Minimal; press Right Ctrl + F9 to select
Balanced, then Right Ctrl + F11 to show it again. **In MangoHud 0.8.4 cycling
reparses the global configuration, so `no_display` hides the newly selected
preset too.** This preserves hidden startup without scripts or extra shortcuts.
Reloading also hides the HUD. An already-running game needs its existing reload
shortcut or a restart to pick up changed files; no game was manipulated to test.

## Profiles

1. **Minimal:** one short horizontal current-FPS row (API name + FPS).
2. **Balanced:** current FPS, average and 1% low, frametime and graph, CPU/GPU
   usage and temperatures, RAM and VRAM.
3. **Full:** current/average/1%/0.1% FPS, detailed frame timing and throttling,
   frame count and elapsed time, per-core CPU load/clocks/type, CPU/GPU
   power/efficiency, GPU clocks/fan/voltage/thermal sensors and power limit,
   RAM/VRAM/swap/process memory, process I/O and network throughput, available
   battery sensors, GPU/driver/API/Wine/session/presentation/resolution details,
   GameMode/vkBasalt and gamescope state, clock and MangoHud version.

Full explicitly lists read-only telemetry rather than using `full` (which
blanket-enables unrelated settings), `inherit`, external commands, FCAT, forced
VSync/filtering or a limiter. No permission changes or privileged setup are made.
Hardware/backend-dependent fields are not promises: desktop battery is absent;
this host's CPU power reader reports `Failed to initialize CPU power data`
(and CPU efficiency consequently cannot be trusted). Some GPU sensors, RAM
thermal sensors and process VRAM depend on driver support. These fields may be
zero or absent. gamescope FSR/HDR/refresh-rate fields need gamescope/mangoapp;
`fsr` is the compositor upscaler status, not an in-game frame-generation detector.
The full profile fits the tested 1386-pixel-high glxgears client; on shorter
screens its long per-core list can exceed the screen.

## Frame-generation limit

The installed MangoHud 0.8.4 exposes **one hooked-presentation FPS counter**.
There is no supported option for simultaneous base/rendered FPS and generated
FPS, a generated-only counter, a frame-generation multiplier, or a reliable
DLSS/FSR/LSFG activation indicator. Nothing is fabricated or multiplied here.
The ordinary `fps` value can include generated frames when those frames pass
through MangoHud's hook, but can also show only base frames, depending on the
frame-generation implementation and Vulkan-layer order. It must not be labelled
universally as either base FPS or final displayed FPS.

Verified against `/usr/share/doc/mangohud/{MangoHud.conf,presets.conf}.example`,
the installed library parser (real glxgears runs, no unknown-option errors), and
v0.8.4 source:

- [preset loading and config precedence](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/overlay_params.cpp)
- [native cycle/reparse](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/keybinds.cpp)
- [supported option list](https://github.com/flightlessmango/MangoHud/blob/v0.8.4/src/overlay_params.h)
- [separate generated-frame counters request](https://github.com/flightlessmango/MangoHud/issues/1732)
- [LSFG layer-order limitations](https://lsfg-vk.dev/docs/troubleshooting/performance-overlays/)

Global options override preset options. Keep shared appearance/keys/hidden
startup in `.config/MangoHud/MangoHud.conf`; edit the three telemetry sections in
`.config/MangoHud/presets.conf`. New files are linked with GNU Stow to `/home/user`.
The acceptance tests are `tests/python/test_mangohud_presets.py` in the repo root.
