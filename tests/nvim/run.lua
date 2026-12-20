local function check()
  local api = vim.api
  vim.wait(80, function() return vim.o.clipboard:find('unnamedplus', 1, true) ~= nil end)
  assert(vim.o.clipboard:find('unnamedplus', 1, true))
  assert(vim.fn.maparg(' F=', 'n') ~= '' and vim.fn.maparg(' -', 'n') ~= '', 'SF/Yazi shortcuts')
  local rows = {}
  for _,mode in ipairs({'n','i','x','t'}) do
    for _,m in ipairs(api.nvim_get_keymap(mode)) do
      if m.desc and (m.lhs:sub(1,1)==' ' or m.lhs:match('^<C%-')) then
        rows[#rows+1]={mode=mode,key=m.lhs,description=m.desc}
      end
    end
  end
  table.sort(rows,function(a,b) return a.mode..a.key < b.mode..b.key end)
  local file = vim.env.DOTFILES_TEST_ROOT..'/tests/fixtures/keymaps-baseline.json'
  if vim.env.CAPTURE_KEYS then
    vim.fn.writefile({vim.json.encode(rows)},vim.env.CAPTURE_KEYS)
  else
    for _,m in ipairs(vim.json.decode(table.concat(vim.fn.readfile(file)))) do
      assert(vim.fn.maparg(m.key,m.mode)~='', 'missing '..m.mode..':'..m.key)
    end
  end
  for _,path in ipairs(vim.fn.glob(vim.env.DOTFILES_TEST_ROOT..'/tests/nvim/test_*.lua',false,true)) do dofile(path) end
  assert(vim.v.errmsg=='', vim.v.errmsg)
end
local ok,err=xpcall(check,debug.traceback)
if not ok then io.stderr:write(err..'\n'); vim.cmd('cquit') end
print('DOTFILES_NVIM_TESTS_OK')
vim.cmd('qa!')
