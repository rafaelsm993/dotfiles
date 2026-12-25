local wezterm = require 'wezterm'
local act = wezterm.action

-- ── Shared paths and saved settings ────────────────────────────────────────
-- Theme policy (integrations/theme/README.md): follow the Noctalia shell while
-- it is running, otherwise Tokyo Night. CTRL+SHIFT+P is a login-scoped
-- override; the keymap sheet owns the saved preference in settings.json.
local runtime = os.getenv 'XDG_RUNTIME_DIR'
local config_home = os.getenv 'XDG_CONFIG_HOME' or wezterm.home_dir .. '/.config'
local mode_path = runtime and runtime .. '/dotfiles-terminal-theme'
local palette_path = runtime and runtime .. '/dotfiles-palette.json'
local ack_path = runtime and runtime .. '/dotfiles-theme-ack'
local export_path = config_home .. '/hypr/noctalia.lua'
local settings_path = config_home .. '/dotfiles/settings.json'
-- $TMPDIR (default /tmp) is tmpfs: the last opacity survives logout and new
-- windows, and resets at reboot. Windows has TEMP and USERNAME instead.
local opacity_path = (os.getenv 'TMPDIR' or os.getenv 'TEMP' or '/tmp') .. '/dotfiles-wezterm-opacity-'
  .. (os.getenv 'USER' or os.getenv 'USERNAME' or 'user')

local function read(path)
  local file = path and io.open(path, 'r')
  if not file then return end
  local text = file:read '*a'
  file:close()
  return text
end

local function write(path, text)
  local file = path and io.open(path .. '.new', 'w')
  if not file then return end
  file:write(text)
  file:close()
  return os.rename(path .. '.new', path)
end

local function saved()
  local text = read(settings_path) or ''
  local ok, data = pcall(wezterm.json_parse, text)
  return ok and type(data) == 'table' and data or {}, text
end

-- ── Transparency ───────────────────────────────────────────────────────────
-- CTRL+SHIFT+O toggles 85% / opaque, CTRL+SHIFT+PageDown/PageUp step by 5%.
-- The last change applies to every window and is kept until reboot; the
-- keymap sheet's saved opacity is the starting point after that.
-- Neovim inherits automatically via `Normal bg = none`.
local OPACITY_ON = 0.85
local OPACITY_OFF = 1.0
local OPACITY_MIN = 0.50
local OPACITY_STEP = 0.05

local function valid_opacity(value)
  value = tonumber(value)
  return value and value >= OPACITY_MIN and value <= OPACITY_OFF and value or nil
end

local function current_opacity()
  return valid_opacity(read(opacity_path)) or valid_opacity(saved().opacity) or OPACITY_ON
end

local function set_opacity(window, opacity)
  if opacity == current_opacity() or not write(opacity_path, opacity .. '\n') then return end
  -- Older configs kept a per-window override; it would hide the shared value.
  local overrides = window:get_config_overrides() or {}
  if overrides.window_background_opacity then
    overrides.window_background_opacity = nil
    window:set_config_overrides(overrides)
  end
  wezterm.reload_configuration()
end

wezterm.on('toggle-transparency', function(window)
  set_opacity(window, current_opacity() >= OPACITY_OFF and OPACITY_ON or OPACITY_OFF)
end)

local function step_opacity(window, delta)
  local next_opacity = math.floor((current_opacity() + delta) * 100 + 0.5) / 100
  set_opacity(window, math.max(OPACITY_MIN, math.min(OPACITY_OFF, next_opacity)))
end

wezterm.on('increase-transparency', function(window) step_opacity(window, -OPACITY_STEP) end)
wezterm.on('decrease-transparency', function(window) step_opacity(window, OPACITY_STEP) end)

-- ── Palette ────────────────────────────────────────────────────────────────
local function channel(hex, i)
  return tonumber(hex:sub(i, i + 1), 16)
end

local function luminance(hex)
  local function linear(i)
    local n = channel(hex, i) / 255
    return n <= 0.04045 and n / 12.92 or ((n + 0.055) / 1.055) ^ 2.4
  end
  return 0.2126 * linear(2) + 0.7152 * linear(4) + 0.0722 * linear(6)
end

local function contrast_text(bg)
  return luminance(bg) > 0.179 and '#000000' or '#ffffff'
end

local function mix(from, to, fraction)
  local function blend(i)
    local a = channel(from, i)
    return math.floor(a + (channel(to, i) - a) * fraction + 0.5)
  end
  return ('#%02x%02x%02x'):format(blend(2), blend(4), blend(6))
end

local function readable_accent(fg, bg)
  local b = luminance(bg)
  local target = contrast_text(bg)
  for step = 0, 19 do
    local color = mix(fg, target, step / 20)
    local a = luminance(color)
    if (math.max(a, b) + 0.05) / (math.min(a, b) + 0.05) >= 4.5 then return color end
  end
  return target
end

-- Read Noctalia's Hyprland export as data. Never run it, and never enable the
-- WezTerm template hook (it overwrites color_scheme in this config).
local function noctalia_palette(export)
  local p = {}
  for role, hex in export:gmatch('local ([%w_]+) = "rgb%((%x%x%x%x%x%x)%)"') do p[role] = '#' .. hex:lower() end
  if not (p.surface and p.on_surface and p.primary and p.secondary and p.error) then return end
  p.on_secondary = p.on_secondary or contrast_text(p.secondary)
  return p
end

local function noctalia_colors(p)
  local colors = wezterm.color.get_builtin_schemes()['Tokyo Night']
  colors.background, colors.foreground = p.surface, p.on_surface
  colors.cursor_bg, colors.cursor_border, colors.cursor_fg = p.primary, p.primary, contrast_text(p.primary)
  colors.selection_bg, colors.selection_fg = p.secondary, contrast_text(p.secondary)
  colors.split = p.primary
  local secondary = readable_accent(p.secondary, p.surface)
  for _, ansi in ipairs { colors.ansi, colors.brights } do
    ansi[1], ansi[2], ansi[5], ansi[6], ansi[8] = p.surface, p.error, p.primary, secondary, p.on_surface
  end
  -- Fish uses ANSI bright black for its inline autosuggestion.
  colors.brights[1] = readable_accent(mix(p.surface, p.on_surface, 0.45), p.surface)
  local inactive = { bg_color = p.surface, fg_color = contrast_text(p.surface) }
  colors.tab_bar = {
    background = p.surface,
    active_tab = { bg_color = p.primary, fg_color = contrast_text(p.primary), intensity = 'Bold' },
    inactive_tab = inactive,
    inactive_tab_hover = { bg_color = p.secondary, fg_color = contrast_text(p.secondary) },
    new_tab = inactive,
    new_tab_hover = { bg_color = p.secondary, fg_color = contrast_text(p.secondary) },
  }
  return colors
end

local TOKYO = { surface = '#1a1b26', on_surface = '#c0caf5', primary = '#7aa2f7', secondary = '#bb9af7', on_secondary = '#1a1b26', error = '#f7768e' }

local function requested()
  local override = read(mode_path)
  if override then return override:find '^tokyo' and 'tokyo' or 'auto' end
  return saved().theme == 'tokyo' and 'tokyo' or 'auto'
end

-- The kernel lists a bound socket only while its process is alive, so a stale
-- socket file or an old export never counts as a running shell.
local function shell_live()
  local sockets = runtime and read '/proc/net/unix'
  return sockets ~= nil and sockets:find(runtime .. '/noctalia-wayland-', 1, true) ~= nil
end

-- Returns the Noctalia palette, or nil for Tokyo Night. While a live shell is
-- rewriting its export, keep the last good palette for a few refreshes.
local last_good, misses, export_seen = nil, 0, ''
local function effective()
  export_seen = read(export_path) or ''
  if requested() == 'tokyo' or not shell_live() then
    last_good = nil
    return
  end
  local p = noctalia_palette(export_seen)
  if p then
    last_good, misses = p, 0
    return p
  end
  misses = misses + 1
  if misses > 3 then last_good = nil end
  return last_good
end

local function describe(p)
  local c = p or TOKYO
  return ('{"mode":"%s","surface":"%s","on_surface":"%s","primary":"%s","secondary":"%s","on_secondary":"%s","error":"%s"}\n'):format(
    p and 'noctalia' or 'tokyo', c.surface, c.on_surface, c.primary, c.secondary, c.on_secondary, c.error)
end

local window_state, published, propagated = {}, nil, nil
local status_color = TOKYO.primary
local function update_palette(window, pane)
  local p = effective()
  local state = describe(p)
  status_color = p and readable_accent(p.primary, p.surface) or TOKYO.primary
  if published ~= state then
    published = state
    write(palette_path, state)
  end
  -- Hermes and Yazi follow through one helper, reconciled on launch and on
  -- every palette or export change.
  if palette_path and propagated ~= state .. export_seen and wezterm.target_triple:find 'linux' then
    propagated = state .. export_seen
    local sync = config_home .. '/wezterm/theme-sync.py'
    if read(sync) then wezterm.background_child_process { '/usr/bin/python3', '-B', sync, palette_path } end
  end
  local id = window:window_id()
  if window_state[id] == state then return end
  window_state[id] = state
  local overrides = window:get_config_overrides() or {}
  if not p and not overrides.colors then return end
  overrides.colors = p and noctalia_colors(p) or nil
  window:set_config_overrides(overrides)
  -- Herdr's terminal theme re-queries colors on SIGWINCH. Don't signal the server
  -- or unrelated processes; only refresh an attached foreground Herdr client.
  local proc = pane:get_foreground_process_info()
  if proc and proc.executable and proc.executable:match('/herdr$') and proc.pid then
    wezterm.time.call_after(0.15, function()
      wezterm.background_child_process { 'kill', '-WINCH', tostring(proc.pid) }
    end)
  end
end

wezterm.on('toggle-noctalia', function(window, pane)
  if not mode_path then return end
  local auto = requested() == 'tokyo'
  if not write(mode_path, auto and 'auto\n' or 'tokyo\n') then return end
  update_palette(window, pane)
  if auto and not last_good then
    window:toast_notification('Theme', 'Noctalia shell is not running: staying on Tokyo Night.', nil, 3500)
  end
end)

-- Apply settings saved by the keymap sheet without restarting: reload the
-- config for new bindings; a newly saved opacity replaces the session one.
-- Then acknowledge the exact bytes applied.
local function apply_settings(window)
  local data, text = saved()
  local key = 'dotfiles_settings_' .. window:window_id()
  local seen = wezterm.GLOBAL[key]
  if seen == text then return end
  wezterm.GLOBAL[key] = text
  local opacity = tostring(data.opacity)
  if seen ~= nil then
    if wezterm.GLOBAL[key .. '_opacity'] ~= opacity then os.remove(opacity_path) end
    wezterm.reload_configuration()
  end
  wezterm.GLOBAL[key .. '_opacity'] = opacity
  write(ack_path, text)
end

-- ── Status bar: show LEADER / key-table mode ───────────────────────────────
wezterm.on('update-status', function(window, pane)
  apply_settings(window)
  update_palette(window, pane)
  local stat = ''
  if window:leader_is_active() then
    stat = ' LDR '
  elseif window:active_key_table() then
    stat = ' ' .. window:active_key_table():upper() .. ' '
  end
  window:set_left_status(wezterm.format {
    { Attribute = { Intensity = 'Bold' } },
    { Foreground = { Color = status_color } },
    { Text = stat },
  })
end)

-- ── Config ─────────────────────────────────────────────────────────────────
local config = wezterm.config_builder()

config.automatically_reload_config = true
config.enable_tab_bar = true
config.use_fancy_tab_bar = false
config.tab_bar_at_bottom = true
config.window_close_confirmation = 'NeverPrompt'
config.window_decorations = 'RESIZE'
config.font = wezterm.font 'JetBrains Mono'
config.font_size = 14
config.line_height = 1.2
config.cursor_blink_rate = 0
config.hide_tab_bar_if_only_one_tab = true
config.window_padding = { left = 0, right = 0, top = 0, bottom = 0 }
config.window_background_opacity = current_opacity()
config.color_scheme = 'Tokyo Night'
local default_colors = wezterm.color.get_builtin_schemes()[config.color_scheme]
default_colors.brights[1] = readable_accent(default_colors.brights[1], default_colors.background)
config.colors = { brights = default_colors.brights }
config.max_fps = 180
config.prefer_egl = true
config.enable_wayland = false;

-- Native Windows: fish from MSYS2 driving Windows tools, with the Windows PATH and
-- the Windows home as $HOME (docs/WINDOWS-NATIVE.md).
if wezterm.target_triple:find('windows') then
  config.default_prog = { 'C:/msys64/usr/bin/fish.exe', '-l' }
  config.set_environment_variables = {
    MSYS2_PATH_TYPE = 'inherit', MSYS = 'winsymlinks:nativestrict', CHERE_INVOKING = '1',
  }
end

-- DEBUG: press CTRL+SHIFT+L in wezterm to open the overlay
-- config.debug_key_events = true

-- Disable defaults to prevent silent conflicts with the custom layout below
config.disable_default_key_bindings = true
-- Copy terminal selections on release. Shift bypasses an application's mouse
-- reporting (e.g. a TUI), so the terminal can select transcript text itself.
config.mouse_bindings = {
  { event = { Up = { streak = 1, button = 'Left' } }, mods = 'NONE',
    action = act.CompleteSelection 'ClipboardAndPrimarySelection' },
  { event = { Up = { streak = 1, button = 'Left' } }, mods = 'SHIFT',
    action = act.CompleteSelection 'ClipboardAndPrimarySelection' },
}

-- Herdr is the multiplexer: WezTerm must not claim CTRL+Space or any
-- leader chord, or Herdr never sees the prefix. Only direct CTRL+SHIFT
-- chords remain here.
config.keys = {
  { key = 'c', mods = 'CTRL|SHIFT', action = act.CopyTo 'Clipboard' },
  { key = 'v', mods = 'CTRL|SHIFT', action = act.PasteFrom 'Clipboard' },
  { key = 'l', mods = 'CTRL|SHIFT', action = act.ShowDebugOverlay },
}

-- Rebindable from the keymap sheet (settings.json "bindings"); an invalid or
-- missing override keeps the default chord.
local function chord(text)
  local mods, key = (type(text) == 'string' and text or ''):match '^([A-Z+]+)%+(%w+)$'
  if not mods then return end
  for mod in mods:gmatch '[^+]+' do
    if not ({ CTRL = true, ALT = true, SHIFT = true, SUPER = true })[mod] then return end
  end
  return #key == 1 and key:lower() or key, (mods:gsub('%+', '|'))
end

local bindings = saved().bindings
for _, default in ipairs {
  { 'toggle-transparency', 'CTRL+SHIFT+O' },
  { 'increase-transparency', 'CTRL+SHIFT+PageDown' },
  { 'decrease-transparency', 'CTRL+SHIFT+PageUp' },
  { 'toggle-noctalia', 'CTRL+SHIFT+P' },
} do
  local key, mods = chord(type(bindings) == 'table' and bindings[default[1]])
  if not key then key, mods = chord(default[2]) end
  table.insert(config.keys, { key = key, mods = mods, action = act.EmitEvent(default[1]) })
end

return config