# Handoff: 4K TV on HDMI (CachyOS / Hyprland 0.57.2 Lua / Noctalia 5.8.0)

Status as of 2026-12-27. Nothing committed. The only repo change is
config/desktop/hypr/.config/hypr/hyprland.lua; everything else is host
state outside the repo (listed below).

## Current behaviour (verified with the TV connected)

- DP-3 "AOC U34G4C" : 3440x1440@180, position 0x0, scale 1.
- HDMI-A-1 "Beyond TV" (on RX 9070, card1 / 0000:03:00.0): 3840x2160@60,
  full RGB, extended (not mirrored) at 3440x0, scale 1.
- Workspaces 1-5 on DP-3, 6-10 on HDMI-A-1. Defaults: 1 and 6.
  Hyprland falls back to DP-3 for 6-10 when the TV is absent (not tested).
- Noctalia bar, wallpaper and dock appear on both outputs (no Noctalia
  config change; it draws on every wl_output by default).
- Audio can go to the TV over HDMI (card profile output:hdmi-stereo-extra3).
- At handoff time the TV was disconnected/off: hyprctl shows only DP-3,
  and the default sink is the Corsair headset.

## Root causes found

1. Corrupt EDID at hotplug: kernel logs "EDID checksum invalid", the sysfs
   edid is 0 bytes, and the TV falls back to 640x480. The DDC line is noisy
   (I2C EIO errors), especially with the TV's enhanced HDMI input mode on.
2. The TV's stock EDID (enhanced HDMI off) caps TMDS at 340 MHz, so
   4K@60 is only offered as 4:2:0. With the TV's "enhanced HDMI / HDMI 2.0"
   input setting ON, the EDID advertises 600 MHz plus SCDC, and 4K@60 RGB
   works.
3. A runtime debugfs edid_override refreshes the mode list but not
   amdgpu's HDMI 2.0 sink caps: 4K@60 gave "No Signal" until a reboot
   loaded the EDID at boot. The cable was NOT the problem; 4K@60 works on
   the same cheap cable after the reboot.
4. hl.monitor mode = "3840x2160@60" was silently not applied (the output
   stayed on its previous mode). An explicit CEA modeline works.
5. Mirroring (the earlier setup) means a game only sees the source
   resolution. Extended mode is needed for a native 4K game on the TV.
6. Proton/Wine games pick their fullscreen resolution from the X11 primary
   output (DP-3 by default). GTA IV rendered 3440x1440 inside the 4K TV
   with black around it.

## Host changes (outside the repo, done by the user with sudo)

- /usr/lib/firmware/edid/beyond-tv.bin
  EDID dumped over /dev/i2c-9 (addr 0x50) with the TV in enhanced HDMI
  mode, rebuilt by 2-byte-chunk majority voting.
  sha256 2a871c9062652fb882e713011f88831ceacc9db28469b32232a7fed6a05f7000.
  Both block checksums are valid. DTD1 = 3840x2160@60 (594 MHz). The HF-VSDB
  reports max TMDS 600 MHz with SCDC.
  There is no other durable copy (the scratch copies get pruned). Consider
  saving it into the repo.
- /etc/default/limine: drm.edid_firmware=HDMI-A-1:edid/beyond-tv.bin is
  prepended to KERNEL_CMDLINE[default], then `sudo limine-update`.
  Verified in /proc/cmdline.
- TV menu: enhanced HDMI / HDMI 2.0 input mode ON (required for 60Hz; the
  EDID above was dumped in this mode). Overscan should be off
  ("Just Scan"/"Screen Fit").

## Repo change: config/desktop/hypr/.config/hypr/hyprland.lua (lines ~12-42)

- The DP-3 block is unchanged in spirit: 3440x1440@180 at 0x0.
- HDMI-A-1 block:
  mode = "modeline 594.00 3840 4016 4104 4400 2160 2168 2178 2250 +hsync +vsync"
  with position "3440x0" and scale "1". The comment records the known-good
  fallback "modeline 241.50 2560 2608 2640 2720 1440 1443 1448 1481 +hsync -vsync"
  (2560x1440@60).
- A loop of hl.workspace_rule for 1-10: monitor DP-3 for <=5, HDMI-A-1
  otherwise, with default for 1 and 6.
- Removed: the earlier mirror setup (mirror="DP-3"), and the
  tvConnected()/applyMonitors() logic plus hl.on("monitor.added/removed")
  that dropped DP-3 to 2560x1440@120 while mirroring.
- Checks: `luac -p` OK, `hyprctl reload` OK, `hyprctl configerrors` empty,
  `hyprctl workspacerules -j` matches.

## Live-only / non-persistent tweaks (gone after reboot or never saved)

- `xrandr --output HDMI-A-1 --primary` was set for GTA IV. It is NOT
  persistent, and it was already gone at handoff (xrandr lists only DP-3).
  Pending user decision:
    a) Per-game: Steam launch option for GTA IV (appid 12210)
       `gamescope -W 3840 -H 2160 -f -- %command%`
    b) Global: set the TV as X11 primary at login (a Hyprland exec/hook on
       monitor.added). This affects every XWayland app.
- The debugfs force_yuv_pixel_format=4 (4:2:0) was set while testing and
  cleared by reboot. It is not needed.
- The default audio sink is chosen by WirePlumber (it remembers the last
  choice). It is not in the dotfiles. Switch with `wpctl set-default <id>`
  or the Noctalia sound menu. The TV card profile is
  `pactl set-card-profile alsa_card.pci-0000_03_00.1 output:hdmi-stereo-extra3`;
  the monitor's is ...extra2.

## Gotchas for whoever continues

- After any hotplug/EDID trouble, test 4K@60 only after a REBOOT, not
  right after a debugfs override.
- If a session starts with the TV mirrored and it is switched to extended
  later, Noctalia gets no wl_output for it (no bar). Fix:
  hyprctl eval 'hl.monitor({ output = "HDMI-A-1", disabled = true })'; hyprctl reload
- hl.dsp.workspace.move({workspace=..., monitor=...}) moved the focused
  WINDOW rather than the workspace. Diff `hyprctl clients -j` before and
  after dispatches.
- amdgpu on 7.3 kernels exposes debugfs force_yuv_pixel_format
  (4 = 4:2:0), not force_yuv420_output.
- Debugfs and /boot need sudo, which the agent does not have. Hand those
  commands to the user.

## Untested / open

- TV unplug and replug behaviour: whether workspaces 6-10 fall back to
  DP-3 and back, and whether the bar reappears on replug.
- First login with the TV connected under the current extended config
  (expected: the bar is on the TV with no manual toggle).
- GTA IV at native 4K after relaunching with the TV as primary (the user
  had not confirmed this yet). Make the chosen option (a/b above) durable.
- Optional: TV scale 1.5 for couch readability. Games still render at 4K.
- Optional: 5.1/7.1 HDMI audio profile (the TV ELD lists 6 SADs).
- The commit is up to the user.
