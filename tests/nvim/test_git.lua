-- F5: behaviour contract of the Git diff shortcuts (<leader>gd/gD/gh/gH/gx),
-- driven through the real mappings against a scratch repository.
--
-- Part 1 is plugin-agnostic: whatever backs the shortcuts must satisfy it.
-- Part 2 runs the CodeDiff equivalents against the SAME specs. It records why
-- the shortcuts still use Diffview: CodeDiff history never lists merge commits
-- (`gap` below). See docs/git-diff.md before changing either part.
local api = vim.api
local saved_env = vim.env.CODEDIFF_WATCHER_NO_AUTO_INSTALL
vim.env.CODEDIFF_WATCHER_NO_AUTO_INSTALL = '1' -- tests never download the native watcher
local known = {}
for _, b in ipairs(api.nvim_list_bufs()) do known[b] = true end

-- Scratch repository ---------------------------------------------------------
local root = vim.uv.fs_realpath(vim.fs.dirname(vim.fn.tempname())) .. '/git-contract-' .. vim.uv.hrtime()
vim.fn.mkdir(root .. '/sub', 'p')
local git_env = { GIT_AUTHOR_NAME = 't', GIT_AUTHOR_EMAIL = 't@t', GIT_COMMITTER_NAME = 't', GIT_COMMITTER_EMAIL = 't@t',
  GIT_CONFIG_GLOBAL = '/dev/null', GIT_CONFIG_SYSTEM = '/dev/null' }
local function git(...)
  local r = vim.system({ 'git', ... }, { cwd = root, text = true, env = git_env }):wait()
  return r.code, (r.stdout or '') .. (r.stderr or '')
end
local function g(...)
  local code, out = git(...)
  assert(code == 0, 'git ' .. table.concat({ ... }, ' ') .. ': ' .. out)
end
local function write(path, lines) assert(vim.fn.writefile(lines, root .. '/' .. path) == 0) end
g('init', '-q', '-b', 'main')
write('a.txt', { 'one', 'two', 'three' }); write('sub/b.txt', { 'b1' })
g('add', '-A'); g('commit', '-qm', 'c1 base')
g('checkout', '-qb', 'feature')
write('a.txt', { 'one', 'two-feature', 'three' }); write('sub/b.txt', { 'b1', 'b2' })
g('commit', '-qam', 'c3 feature')
g('checkout', '-q', 'main')
write('a.txt', { 'one', 'TWO', 'three' }); g('commit', '-qam', 'c2 a upper')
write('c.txt', { 'c' }); g('add', '-A'); g('commit', '-qm', 'c4 main c')
local code, out = git('merge', '-q', 'feature')
assert(code ~= 0 and out:find('CONFLICT', 1, true), 'fixture needs a conflicting merge: ' .. out)
write('a.txt', { 'one', 'TWO-resolved', 'three' }); g('add', 'a.txt'); g('commit', '-qm', 'c5 merge feature')
write('a.txt', { 'one', 'TWO-resolved', 'three', 'four' }); g('commit', '-qam', 'c6 a four')
-- dirty tree: a.txt staged + unstaged, c.txt staged, new.txt untracked
write('a.txt', { 'one', 'TWO-resolved', 'three', 'four', 'staged' }); g('add', 'a.txt')
write('a.txt', { 'one', 'TWO-resolved', 'three', 'four', 'staged', 'unstaged' })
write('c.txt', { 'c', 'staged' }); g('add', 'c.txt')
write('new.txt', { 'untracked' })

vim.cmd('edit ' .. vim.fn.fnameescape(root .. '/a.txt'))
local buf, home = api.nvim_get_current_buf(), api.nvim_get_current_tabpage()

-- View inspection (works for any diff plugin: a panel plus two diff panes) ----
local function view()
  local v = { panes = {} }
  for _, w in ipairs(api.nvim_tabpage_list_wins(0)) do
    local b = api.nvim_win_get_buf(w)
    local ft = vim.bo[b].filetype
    if ft:find('^Diffview') or ft:find('^codediff') then
      v.backend, v.panel = ft, table.concat(api.nvim_buf_get_lines(b, 0, -1, false), '\n')
    else
      v.panes[#v.panes + 1] = { buf = b, col = api.nvim_win_get_position(w)[2], lines = api.nvim_buf_get_lines(b, 0, -1, false) }
    end
  end
  table.sort(v.panes, function(x, y) return x.col < y.col end)
  return v
end
local function unmet(v, spec, skip)
  if api.nvim_get_current_tabpage() == home then return 'no diff tab opened' end
  if not v.panel or #v.panes ~= 2 then return 'expected a panel and two diff panes' end
  for _, text in ipairs(spec.panel) do
    if not vim.tbl_contains(skip or {}, text) and not v.panel:find(text, 1, true) then return 'panel lacks "' .. text .. '"' end
  end
  for _, text in ipairs(spec.absent or {}) do
    if v.panel:find(text, 1, true) then return 'panel must not list "' .. text .. '"' end
  end
  if not vim.deep_equal(v.panes[1].lines, spec.left) then return 'left pane differs' end
  if not vim.deep_equal(v.panes[2].lines, spec.right) then return 'right pane differs' end
  if spec.editable and not (v.panes[2].buf == buf and vim.bo[buf].modifiable) then return 'right pane is not the editable file buffer' end
  if not spec.editable and (vim.bo[v.panes[1].buf].modifiable or vim.bo[v.panes[2].buf].modifiable) then return 'revision panes are editable' end
end
local function expect(label, action, spec, skip)
  action()
  local v, why
  vim.wait(8000, function() v = view(); why = unmet(v, spec, skip); return why == nil end, 50)
  assert(not why, label .. ': ' .. tostring(why) .. '\n' .. vim.inspect(v))
  return v
end
local function press(keys) return function() api.nvim_feedkeys(vim.keycode(keys), 'mx', false) end end
local function closed(label)
  assert(vim.wait(2000, function() return #api.nvim_list_tabpages() == 1 end, 20), label .. ': diff tab still open')
  assert(api.nvim_get_current_tabpage() == home and api.nvim_get_current_buf() == buf, label .. ': did not return to the file')
  assert(vim.fn.maparg('q', 'n') == '', label .. ': q stays mapped after close')
  assert(vim.bo[buf].modifiable and vim.deep_equal(api.nvim_buf_get_lines(buf, 0, -1, false), vim.fn.readfile(root .. '/a.txt')), label .. ': file buffer changed')
end

-- The contract ---------------------------------------------------------------
local worktree = { 'one', 'TWO-resolved', 'three', 'four', 'staged', 'unstaged' }
local merge = 'c5 merge feature' -- hand-resolved conflict: its content exists in no other commit
local cases = {
  { key = '<leader>gd', desc = '[G]it: diff working tree', codediff = 'CodeDiff', spec = { editable = true,
      panel = { 'a.txt', 'new.txt', 'c.txt' }, left = { 'one', 'TWO-resolved', 'three', 'four', 'staged' }, right = worktree } },
  { key = '<leader>gD', desc = '[G]it: diff vs last commit', codediff = 'CodeDiff HEAD~1', spec = { editable = true,
      panel = { 'a.txt', 'c.txt' }, left = { 'one', 'TWO-resolved', 'three' }, right = worktree } },
  { key = '<leader>gh', desc = '[G]it: file history', codediff = 'CodeDiff history HEAD %', gap = { merge }, spec = {
      panel = { 'c6 a four', merge, 'c3 feature', 'c2 a upper', 'c1 base' }, absent = { 'c4 main c' },
      left = { 'one', 'TWO-resolved', 'three' }, right = { 'one', 'TWO-resolved', 'three', 'four' } } },
  { key = '<leader>gH', desc = '[G]it: repo history', codediff = 'CodeDiff history HEAD', gap = { merge }, spec = {
      panel = { 'c6 a four', merge, 'c4 main c', 'c3 feature', 'c2 a upper', 'c1 base' },
      left = { 'one', 'TWO-resolved', 'three' }, right = { 'one', 'TWO-resolved', 'three', 'four' } } },
  -- no shortcut: the branch/merge-base diff is typed as a command
  { current = 'DiffviewOpen main~2...feature', codediff = 'CodeDiff main~2...feature', spec = {
      panel = { 'a.txt', 'b.txt' }, left = { 'one', 'two', 'three' }, right = { 'one', 'two-feature', 'three' } } },
}
local close = { key = '<leader>gx', desc = '[G]it: close diff view' }

-- Part 1: the shortcuts as configured ----------------------------------------
assert(vim.fn.maparg(vim.keycode(close.key), 'n', false, true).desc == close.desc, close.key .. ' description')
press(close.key)()
closed(close.key .. ' outside a diff view')
for _, case in ipairs(cases) do
  if case.key then
    assert(vim.fn.maparg(vim.keycode(case.key), 'n', false, true).desc == case.desc, case.key .. ' description')
    expect(case.key, press(case.key), case.spec)
  elseif vim.fn.exists(':' .. case.current:match('^%S+')) == 2 then
    expect(case.current, function() vim.cmd(case.current) end, case.spec)
  end
  if api.nvim_get_current_tabpage() ~= home then
    press(close.key)()
    closed((case.key or case.current) .. ' then ' .. close.key)
  end
end

-- Part 2: CodeDiff equivalents against the same specs ------------------------
require('lazy').load { plugins = { 'codediff.nvim' } }
local codediff = require('codediff')
local closes = {}
local group = api.nvim_create_augroup('dotfiles-test-git', {})
api.nvim_create_autocmd('User', { group = group, pattern = 'CodeDiffClose', callback = function(ev) closes[#closes + 1] = ev.data.tabpage end })
-- what <leader>gx would have to be: `:CodeDiff` toggles, so it must only run inside a diff view
local function codediff_close()
  if codediff.get_session() then vim.cmd('CodeDiff') end
end
codediff_close()
closed('CodeDiff close outside a diff view')
for _, case in ipairs(cases) do
  local v = expect(case.codediff, function() vim.cmd(case.codediff) end, case.spec, case.gap)
  local session = codediff.get_session()
  assert(session and session.tabpage == api.nvim_get_current_tabpage(), case.codediff .. ': no CodeDiff session')
  for _, text in ipairs(case.gap or {}) do
    if v.panel:find(text, 1, true) then
      print('F5: "' .. case.codediff .. '" now lists "' .. text .. '"; the history gap in docs/git-diff.md may be closed')
    end
  end
  codediff_close()
  closed(case.codediff .. ' then close')
  assert(closes[#closes] == session.tabpage and not codediff.get_session(session.tabpage), case.codediff .. ': session not cleaned up')
end
-- `q` closes too, but only as a buffer-local map that disappears with the view
for _, how in ipairs({ 'q', 'tabclose' }) do
  local tab = expect('CodeDiff', function() vim.cmd('CodeDiff') end, cases[1].spec) and api.nvim_get_current_tabpage()
  assert(vim.fn.maparg('q', 'n', false, true).buffer == 1, 'q must be buffer-local inside CodeDiff')
  for _, map in ipairs(api.nvim_get_keymap('n')) do assert(map.lhs ~= 'q', 'CodeDiff mapped q globally') end
  if how == 'q' then press('q')() else vim.cmd('tabclose') end
  assert(vim.wait(2000, function() return not codediff.get_session(tab) end, 20), 'CodeDiff session survives ' .. how)
  closed('CodeDiff then ' .. how)
end
api.nvim_del_augroup_by_id(group)

-- Cleanup --------------------------------------------------------------------
vim.cmd('silent! tabonly')
known[buf] = nil -- `:edit` reused the initial empty buffer
for _, b in ipairs(api.nvim_list_bufs()) do
  if not known[b] and api.nvim_buf_is_valid(b) then api.nvim_buf_delete(b, { force = true }) end
end
vim.fn.delete(root, 'rf')
vim.env.CODEDIFF_WATCHER_NO_AUTO_INSTALL = saved_env
assert(vim.v.errmsg == '', vim.v.errmsg)
