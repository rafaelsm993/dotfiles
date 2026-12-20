-- Neovim follows the effective palette WezTerm publishes; Tokyo Night otherwise.
local path = vim.env.XDG_RUNTIME_DIR .. '/dotfiles-palette.json'
local function publish(p)
  if not p then return vim.fn.delete(path) end
  vim.fn.writefile({ type(p) == 'string' and p or vim.json.encode(p) }, path)
end
local function hl(name) return vim.api.nvim_get_hl(0, { name = name, link = false }) end
local function fg(name) return ('#%06x'):format(hl(name).fg) end
local function shows(color, why) assert(vim.wait(3000, function() return fg 'Normal' == color end, 40), why .. ': ' .. fg 'Normal') end
local function lum(n)
  local function lin(v) v = v / 255 return v <= 0.04045 and v / 12.92 or ((v + 0.055) / 1.055) ^ 2.4 end
  return 0.2126 * lin(math.floor(n / 65536)) + 0.7152 * lin(math.floor(n / 256) % 256) + 0.0722 * lin(n % 256)
end
local function ratio(a, b) a, b = lum(a), lum(b) return (math.max(a, b) + 0.05) / (math.min(a, b) + 0.05) end
local function palette(surface, text, accent)
  return { mode = 'noctalia', surface = surface, on_surface = text, primary = accent or '#777777',
    secondary = accent or '#445566', on_secondary = '#ffffff', error = '#ff5566' }
end

-- No published palette (WSL, another terminal): Tokyo Night, transparent.
assert(vim.g.colors_name == 'tokyonight-night', vim.g.colors_name)
assert(fg 'Normal' == '#c0caf5' and hl('Normal').bg == nil)

-- Automatic: no shortcut needed. Dark, light and same-colour accents stay readable.
for _, p in ipairs { palette('#111122', '#eeeeee'), palette('#eeeeee', '#171717'), palette('#777777', '#000000', '#777777') } do
  publish(p)
  shows(p.on_surface, 'Noctalia not automatic')
  assert(hl('Normal').bg == nil, 'palette change removed transparency')
  local surface = tonumber(p.surface:sub(2), 16)
  for _, name in ipairs { 'Comment', 'LineNr', 'CursorLineNr' } do
    assert(ratio(hl(name).fg, surface) >= 4.5, name .. ' unreadable on ' .. p.surface)
    assert(ratio(hl(name).fg, hl('CursorLine').bg) >= 4.5, name .. ' unreadable on the cursor line')
  end
end
publish(palette('#111122', '#eeeeee')); shows('#eeeeee', 'dark'); assert(vim.o.background == 'dark')
publish(palette('#eeeeee', '#171717')); shows('#171717', 'light'); assert(vim.o.background == 'light')

-- A half-written file keeps the current colours.
publish '{"mode":"noctalia","surface":"#12'
vim.wait(900)
assert(fg 'Normal' == '#171717', 'transient write dropped the palette')

-- <leader>un is a local override in both directions.
local toggle = vim.fn.maparg(' un', 'n', false, true).callback
publish(palette('#111122', '#eeeeee')); shows('#eeeeee', 'recovery')
toggle(); assert(fg 'Normal' == '#c0caf5', 'local Tokyo Night override')
vim.wait(900); assert(fg 'Normal' == '#c0caf5', 'override undone by the follower')
toggle(); assert(fg 'Normal' == '#eeeeee', 'local override not reversible')

-- Shell gone: WezTerm publishes Tokyo Night, or the file disappears.
publish { mode = 'tokyo', surface = '#1a1b26', on_surface = '#c0caf5', primary = '#7aa2f7', secondary = '#bb9af7', error = '#f7768e' }
shows('#c0caf5', 'published Tokyo Night')
publish(palette('#111122', '#eeeeee')); shows('#eeeeee', 'resume')
publish(nil); shows('#c0caf5', 'no palette file')
assert(vim.o.background == 'dark' and hl('Normal').bg == nil)
