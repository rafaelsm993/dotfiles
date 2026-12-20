-- Effective-palette transitions: automatic Noctalia, Tokyo Night fallback.
return function(fire, window, conf)
  local wezterm = package.loaded.wezterm
  local run, home = os.getenv 'XDG_RUNTIME_DIR', os.getenv 'XDG_CONFIG_HOME'
  local sockets, export = run .. '/sockets-fixture', home .. '/hypr/noctalia.lua'
  local mode, settings = run .. '/dotfiles-terminal-theme', home .. '/dotfiles/settings.json'
  local function write(path, text)
    if not text then os.remove(path) return end
    local f = assert(io.open(path, 'w')); f:write(text); f:close()
  end
  local function slurp(path) local f = io.open(path); if not f then return end local t = f:read '*a'; f:close(); return t end
  local open = io.open
  io.open = function(path, ...) return open(path == '/proc/net/unix' and sockets or path, ...) end
  local syncs = 0
  wezterm.background_child_process = function(args) if args[1] == '/usr/bin/python3' then syncs = syncs + 1 end end
  local function palette(surface, fg)
    return ('local surface = "rgb(%s)"\nlocal on_surface = "rgb(%s)"\nlocal primary = "rgb(777777)"\n'
      .. 'local secondary = "rgb(445566)"\nlocal on_secondary = "rgb(ffffff)"\nlocal error = "rgb(ff5566)"\n'):format(surface, fg)
  end
  local function live(on) write(sockets, on and ('0: 2 0 00010000 0001 01 1 ' .. run .. '/noctalia-wayland-1.sock\n') or '\n') end
  local function tick() fire 'update-status' end
  local function bg() return window.overrides.colors and window.overrides.colors.background end
  local function effective() return wezterm.json_parse(slurp(run .. '/dotfiles-palette.json')) end
  os.execute('mkdir -p "' .. home .. '/dotfiles"')
  write(mode); write(settings)

  -- 1. No shell: a stale but valid export must not be used.
  live(false); write(export, palette('111122', 'eeeeee')); tick()
  assert(bg() == nil, 'stale export used without a live shell')
  assert(effective().mode == 'tokyo' and effective().surface == '#1a1b26')
  assert(syncs == 1, 'Hermes not reconciled on launch')

  -- 2. Shell appears: automatic, no shortcut needed. Opacity is untouched.
  window.overrides.window_background_opacity = 0.6
  live(true); tick()
  assert(bg() == '#111122', 'Noctalia not automatic')
  assert(effective().mode == 'noctalia' and effective().on_surface == '#eeeeee')
  assert(window.overrides.window_background_opacity == 0.6 and syncs == 2)
  local active = window.overrides.colors.tab_bar.active_tab
  assert(active.bg_color == '#777777' and active.fg_color == '#000000')

  -- 3. Dark -> light follows without a toggle.
  write(export, palette('eeeeee', '171717')); tick()
  assert(bg() == '#eeeeee' and syncs == 3)

  -- 4. Partial rewrite: keep the last good colours briefly, then fall back.
  write(export, 'local surface = "rgb(12'); tick()
  assert(bg() == '#eeeeee', 'transient rewrite dropped the palette')
  for _ = 1, 4 do tick() end
  assert(bg() == nil and effective().mode == 'tokyo', 'no bounded fallback')
  write(export, palette('111122', 'eeeeee')); tick()
  assert(bg() == '#111122', 'no recovery')

  -- 5. Shell exits, export stays behind.
  live(false); tick()
  assert(bg() == nil and effective().mode == 'tokyo', 'stale palette after shell exit')
  live(true); tick(); assert(bg() == '#111122')

  -- 6. Ctrl+Shift+P is a temporary override in both directions.
  fire 'toggle-noctalia'
  assert(slurp(mode) == 'tokyo\n' and bg() == nil)
  fire 'toggle-noctalia'
  assert(slurp(mode) == 'auto\n' and bg() == '#111122')
  write(mode, 'noctalia\n'); tick(); assert(bg() == '#111122', 'legacy mode value')

  -- 7. Saved preference; the login override wins while it exists.
  write(mode); write(settings, '{"theme":"tokyo","bindings":{}}'); tick()
  assert(bg() == nil, 'saved Tokyo Night ignored')
  assert(slurp(run .. '/dotfiles-theme-ack') == '{"theme":"tokyo","bindings":{}}')
  write(mode, 'auto\n'); tick(); assert(bg() == '#111122')

  -- 8. Saved opacity and rebinding are read at config load.
  write(settings, '{"theme":"auto","opacity":0.7,"bindings":{"toggle-noctalia":"CTRL+ALT+T","bad":"x"}}')
  local again = dofile(home .. '/wezterm/wezterm.lua')
  assert(again.window_background_opacity == 0.7)
  local found = {}
  for _, k in ipairs(again.keys) do found[k.mods .. ' ' .. k.key] = true end
  assert(found['CTRL|ALT t'] and not found['CTRL|SHIFT p'] and found['CTRL|SHIFT o'], 'rebinding')
  write(settings, '{"theme":"auto","bindings":{"toggle-noctalia":"nonsense"}}')
  again = dofile(home .. '/wezterm/wezterm.lua')
  found = {}
  for _, k in ipairs(again.keys) do found[k.mods .. ' ' .. k.key] = true end
  assert(found['CTRL|SHIFT p'] and again.window_background_opacity == 0.85, 'invalid settings must keep defaults')
  write(settings); write(mode)
  io.open = open
end
