local w = require 'wezterm'
local events = {}
package.loaded.wezterm = setmetatable({on=function(name, fn) events[name]=fn end,
  background_child_process=function() end, reload_configuration=function() end}, {__index=w})
local conf = dofile(os.getenv('XDG_CONFIG_HOME')..'/wezterm/wezterm.lua')
local ok, err = pcall(function()
local window={overrides={}}
function window:get_config_overrides() return self.overrides end
function window:set_config_overrides(o) self.overrides=o end
function window:window_id() return 1 end
function window:leader_is_active() return false end
function window:active_key_table() return nil end
function window:set_left_status() end
function window:toast_notification() end
local pane={get_foreground_process_info=function() end}
local function fire(name) events[name](window,pane) end
-- Opacity is shared by every window and kept until reboot: it lives in a file
-- under $TMPDIR (tmpfs), and new windows / config reloads start from it.
local reloads=0
package.loaded.wezterm.reload_configuration=function() reloads=reloads+1 end
local config_file=os.getenv('XDG_CONFIG_HOME')..'/wezterm/wezterm.lua'
local function opacity() return dofile(config_file).window_background_opacity end
assert(opacity()==0.85, 'default')
fire('increase-transparency'); assert(opacity()==0.8 and reloads==1, 'step not kept')
for i=1,12 do fire('increase-transparency') end
assert(opacity()==0.5)
for i=1,12 do fire('decrease-transparency') end
assert(opacity()==1)
fire('toggle-transparency'); assert(opacity()==0.85)
fire('toggle-transparency'); assert(opacity()==1)
window.overrides.window_background_opacity=0.6 -- left by an older config
fire('increase-transparency'); assert(opacity()==0.95 and window.overrides.window_background_opacity==nil)
local stray=io.open(os.getenv('TMPDIR')..'/dotfiles-wezterm-opacity-'..os.getenv('USER'),'w'); stray:write('7\n'); stray:close()
assert(opacity()==0.85, 'invalid session value must be ignored')
os.remove(os.getenv('TMPDIR')..'/dotfiles-wezterm-opacity-'..os.getenv('USER'))
assert(#conf.mouse_bindings==2)
local path=os.getenv('DOTFILES_TEST_ROOT')..'/tests/wezterm/test_theme.lua'
local f=io.open(path); if f then f:close(); dofile(path)(fire,window,conf) end
end)
io.stderr:write(ok and 'DOTFILES_WEZTERM_TESTS_OK\n' or ('WEZTERM TEST FAILED: ' .. tostring(err) .. '\n'))
return conf