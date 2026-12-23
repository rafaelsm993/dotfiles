-- sf-neovim-dx loads from its own checkout and opens org-vs-local diffs in CodeDiff.
vim.env.CODEDIFF_WATCHER_NO_AUTO_INSTALL = '1'
local api = vim.api
local plugin = require('lazy.core.config').plugins['sf-neovim-dx']
local checkout = vim.env.SF_NEOVIM_DX_DIR
assert(plugin and plugin.dir == checkout, 'sf_neovim_dx not loaded from its checkout: ' .. vim.inspect(plugin and plugin.dir))
assert(vim.fn.exists ':SFDiffCancel' == 2, 'sf_neovim_dx setup did not run')

local Cli = require 'sf_neovim_dx.cli'
local Project = require 'sf_neovim_dx.project'
local Session = require 'sf_neovim_dx.diff.session'
local View = require 'sf_neovim_dx.diff.view'

local root = vim.fn.tempname() .. ' project'
local function write(rel, lines)
  vim.fn.mkdir(vim.fs.dirname(root .. '/' .. rel), 'p')
  vim.fn.writefile(lines, root .. '/' .. rel)
end
write('sfdx-project.json', { '{"packageDirectories":[{"path":"pkg"}],"sourceApiVersion":"64.0"}' })
write('pkg/main/default/classes/Demo.cls', { 'saved' })
local project = Project.find(root)

local path = root .. '/pkg/main/default/classes/Demo.cls'
vim.cmd('edit ' .. vim.fn.fnameescape(path))
local buf = api.nvim_get_current_buf()
api.nvim_buf_set_lines(buf, 0, -1, false, { 'unsaved', 'two', 'three' })
local tick = api.nvim_buf_get_changedtick(buf)
local session = Session.new {
  buf = buf,
  project = project,
  org = 'test',
  cli = Cli.new { bin = checkout .. '/tests/fixtures/sf-cli.py' },
  view = View.new { clock = function() return '12:00' end },
  notify = function() end,
}
session:start()
assert(vim.wait(4000, function() return session.tab or session.error end), 'CodeDiff did not open')
assert(session.tab, session.error)
assert(vim.wait(1200, function() return vim.bo[session.left].readonly and not vim.bo[session.left].modifiable end), 'org side not read-only')
assert(vim.fn.bufwinid(buf) ~= -1, 'local buffer not in the diff')
assert(vim.wo[vim.fn.bufwinid(buf)].winbar:find('LOCAL · classes/Demo.cls', 1, true))
assert(vim.wo[vim.fn.bufwinid(session.left)].winbar:find('ORG · test · retrieved 12:00', 1, true))
assert(api.nvim_buf_get_changedtick(buf) == tick and vim.bo[buf].modified, 'local buffer untouched')
assert(vim.fn.readfile(path)[1] == 'saved', 'local file untouched')
assert(not vim.bo[session.left].buflisted, 'org copy must not appear as a buffer tab in the workspace')

-- Back in the workspace: <leader>bx closes buffers without closing the workspace tab or the diff.
local diff_tab = session.tab
vim.cmd 'normal! g\t' -- Ctrl-Tab / g<Tab>: last tab
assert(api.nvim_get_current_tabpage() ~= diff_tab, 'back in the workspace')
local workspace = api.nvim_get_current_tabpage()
local other = vim.fn.tempname() .. '.txt'
vim.fn.writefile({ 'other' }, other)
vim.cmd.edit(vim.fn.fnameescape(other))
local other_buf = api.nvim_get_current_buf()
api.nvim_feedkeys(vim.keycode '<Space>bx', 'mx', false)
assert(not api.nvim_buf_is_valid(other_buf) or not vim.bo[other_buf].buflisted, '<leader>bx closed the buffer')
assert(#api.nvim_list_tabpages() == 2 and api.nvim_tabpage_is_valid(workspace), '<leader>bx must not close the workspace tab')
assert(not session.closed, 'closing a workspace buffer must not close the diff')
assert(api.nvim_win_get_buf(0) == buf, 'workspace window shows the previous buffer')
api.nvim_feedkeys(vim.keycode '<Space>bx', 'mx', false) -- the compared file: hidden here, kept in the diff
assert(api.nvim_buf_is_valid(buf) and #vim.fn.win_findbuf(buf) == 1, 'compared buffer stays in the diff')
assert(api.nvim_tabpage_is_valid(workspace) and not session.closed, 'workspace and diff both survive')
vim.cmd 'normal! g\t'
assert(api.nvim_get_current_tabpage() == diff_tab, 'Ctrl-Tab still alternates to the diff')

-- gf in the comparison: to the workspace tab, on the compared file at the same line; the diff stays.
local function diff_win(tab, wanted)
  for _, win in ipairs(api.nvim_tabpage_list_wins(tab)) do
    if wanted(api.nvim_win_get_buf(win)) then return win end
  end
end
api.nvim_set_current_win((assert(diff_win(diff_tab, function(b) return b == buf end), 'local pane')))
api.nvim_win_set_cursor(0, { 3, 0 })
assert(vim.wait(1000, function() return vim.fn.maparg('gf', 'n') ~= '' end), 'gf not mapped in the diff') -- CodeDiff resumes its keys after TabEnter
api.nvim_feedkeys('gf', 'mx', false)
assert(api.nvim_get_current_tabpage() == workspace, 'gf goes to the workspace tab')
assert(api.nvim_get_current_buf() == buf and api.nvim_win_get_cursor(0)[1] == 3, 'on the local file and line')
assert(vim.bo[buf].buflisted and api.nvim_tabpage_is_valid(diff_tab) and not session.closed, 'diff stays open')
vim.cmd 'normal! g\t'
api.nvim_set_current_win((assert(diff_win(diff_tab, function(b) return b == session.left end), 'org pane')))
api.nvim_win_set_cursor(0, { 1, 0 })
assert(vim.wait(1000, function() return vim.fn.maparg('gf', 'n') ~= '' end), 'gf not mapped in the diff') -- CodeDiff resumes its keys after TabEnter
api.nvim_feedkeys('gf', 'mx', false)
assert(api.nvim_get_current_tabpage() == workspace and api.nvim_get_current_buf() == buf, 'gf from the org side opens the LOCAL file')
assert(api.nvim_win_get_cursor(0)[1] == 1, 'matching line from the org side')
assert(not vim.bo[session.left].buflisted and #vim.fn.win_findbuf(session.left) == 1, 'org copy never enters the workspace')
api.nvim_set_current_tabpage(diff_tab)
vim.fn.delete(other)
vim.cmd 'tabclose'
assert(vim.wait(1000, function() return session.closed end), 'session not closed with its tab')
vim.cmd('bwipeout! ' .. buf)
-- Open the manifest in the same real CodeDiff integration (fake org process).
write(
  'manifest/package.xml',
  { '<Package xmlns="http://soap.sforce.com/2006/04/metadata"><types><members>*</members><name>ApexClass</name></types><version>64.0</version></Package>' }
)
write('pkg/main/default/classes/Demo.cls-meta.xml', { '<ApexClass/>' })
vim.cmd.edit(vim.fn.fnameescape(root .. '/manifest/package.xml'))
local manifest = Session.new {
  buf = api.nvim_get_current_buf(),
  project = project,
  org = 'test',
  cli = Cli.new { bin = checkout .. '/tests/fixtures/sf-cli.py' },
  view = View.new(),
}
manifest:start()
assert(vim.wait(8000, function() return manifest.tab or manifest.error end), 'manifest CodeDiff did not open')
assert(manifest.tab and manifest.mode == 'manifest', manifest.error)
assert(vim.fn.isdirectory(manifest.remote_dir) == 1)
assert(vim.fn.isdirectory(manifest.local_dir) == 1)
local cd = require 'codediff.api'
assert(
  vim.wait(4000, function() return cd.select_file('classes/Demo.cls', { tabpage = manifest.tab }) end),
  'manifest explorer did not expose the changed file'
)
assert(
  vim.wait(2000, function()
    local names = {}
    for _, win in ipairs(api.nvim_tabpage_list_wins(manifest.tab)) do
      local b = api.nvim_win_get_buf(win)
      local name = api.nvim_buf_get_name(b)
      if name:match '/classes/Demo%.cls$' then
        names[#names + 1] = name
        assert(vim.bo[b].readonly and not vim.bo[b].modifiable, 'manifest snapshots must be read-only')
      end
    end
    return #names == 2
  end),
  'manifest did not render two snapshots'
)
local manifest_origin = vim.api.nvim_list_tabpages()[1]
for _, win in ipairs(api.nvim_tabpage_list_wins(manifest.tab)) do
  if vim.startswith(api.nvim_buf_get_name(api.nvim_win_get_buf(win)), manifest.local_dir .. '/') then api.nvim_set_current_win(win) end
end
assert(vim.wait(1000, function() return vim.fn.maparg('gf', 'n') ~= '' end), 'gf not mapped in the diff') -- CodeDiff resumes its keys after TabEnter
api.nvim_feedkeys('gf', 'mx', false)
assert(api.nvim_get_current_tabpage() == manifest_origin, 'manifest gf goes to the workspace')
assert(vim.uv.fs_realpath(api.nvim_buf_get_name(0)) == vim.uv.fs_realpath(path), 'manifest gf opens the real file, not the snapshot: ' .. api.nvim_buf_get_name(0))
assert(vim.bo.modifiable and not vim.bo.readonly, 'real file is editable')
api.nvim_set_current_tabpage(manifest.tab)
vim.cmd 'tabclose'
assert(vim.wait(1500, function() return manifest.closed end))
assert(vim.fn.isdirectory(manifest.tmpdir) == 0)
vim.cmd('bwipeout! ' .. manifest.buf)
vim.fn.delete(root, 'rf')

-- <leader>Fo list in the real Telescope dropdown: d (normal) removes the org under the cursor.
require('lazy').load { plugins = { 'telescope.nvim' } }
local org_picker = require 'sf_neovim_dx.ui.org_picker'
local removed, selected
local orgs = { { username = 'a@x', alias = 'PREPROD' }, { username = 'b@x', alias = 'mainDev' } }
local picker_opts = {
  prompt = 'Select Salesforce Org',
  format_item = function(o) return o.alias end,
  on_select = function(o) selected = o end,
  on_remove = function(o) removed = o end,
}
org_picker.pick(orgs, picker_opts)
local function results_ready() return vim.bo.filetype == 'TelescopePrompt' and require('telescope.actions.state').get_selected_entry() ~= nil end
assert(vim.wait(2000, results_ready), 'telescope opened with results')
api.nvim_feedkeys(vim.keycode '<C-n><Esc>', 'mx', false)
assert(vim.wait(1000, function() return vim.fn.mode() == 'n' end), 'normal mode in the picker')
api.nvim_feedkeys('d', 'mx', false)
assert(vim.wait(1000, function() return removed ~= nil end) and removed.alias == 'mainDev', 'd removed the org under the cursor: ' .. vim.inspect(removed))
assert(vim.bo.filetype ~= 'TelescopePrompt' and selected == nil, 'picker closed, nothing selected')
org_picker.pick(orgs, picker_opts)
assert(vim.wait(2000, results_ready))
api.nvim_feedkeys(vim.keycode '<Esc>', 'mx', false)
assert(vim.wait(1000, function() return vim.fn.mode() == 'n' end))
local under_cursor = require('telescope.actions.state').get_selected_entry().value
api.nvim_feedkeys(vim.keycode '<CR>', 'mx', false)
assert(vim.wait(1000, function() return selected ~= nil end) and selected == under_cursor, 'Enter still selects the org under the cursor')
