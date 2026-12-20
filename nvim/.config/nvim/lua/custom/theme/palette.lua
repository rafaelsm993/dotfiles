-- The effective palette is decided once, by WezTerm, and published as JSON
-- (see integrations/theme/README.md). Returns the Noctalia roles, false for
-- Tokyo Night, or nil when the file is unreadable right now.
local roles = { 'surface', 'on_surface', 'primary', 'secondary', 'on_secondary', 'error' }

return function()
  local dir = vim.env.XDG_RUNTIME_DIR
  local file = dir and io.open(dir .. '/dotfiles-palette.json', 'r')
  if not file then return false end
  local text = file:read '*a'
  file:close()
  local ok, palette = pcall(vim.json.decode, text)
  if not ok or type(palette) ~= 'table' then return nil end
  if palette.mode ~= 'noctalia' then return false end
  for _, role in ipairs(roles) do
    if type(palette[role]) ~= 'string' or not palette[role]:match '^#%x%x%x%x%x%x$' then return nil end
  end
  return palette
end
