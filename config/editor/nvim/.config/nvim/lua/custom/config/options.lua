vim.o.number = true

vim.o.mouse = 'a'

vim.o.showmode = false

vim.schedule(function() vim.o.clipboard = 'unnamedplus' end)

if vim.fn.has 'win32' == 1 and vim.o.shell:lower():match 'bash' then
  vim.o.shellcmdflag = '-c'
  vim.o.shellquote = ''
  vim.o.shellxquote = ''
end

if vim.fn.has 'win32' == 1 then vim.opt.guifont = 'JetBrainsMono NF:h12' end

vim.o.breakindent = true

vim.o.undofile = true

vim.o.ignorecase = true
vim.o.smartcase = true

vim.o.signcolumn = 'yes'

vim.o.updatetime = 250

vim.o.timeoutlen = 300

vim.o.splitright = true
vim.o.splitbelow = true

vim.o.list = true
vim.opt.listchars = { tab = '» ', trail = '·', nbsp = '␣' }

vim.o.tabstop = 4
vim.o.shiftwidth = 4

vim.o.inccommand = 'split'

vim.o.cursorline = true

vim.o.scrolloff = 10
vim.o.diffopt = 'internal,filler,closeoff,context:3,linematch:60,algorithm:histogram'

vim.o.confirm = true

vim.opt.foldtext = ''
vim.opt.fillchars:append { fold = ' ' }
vim.diagnostic.config {
  update_in_insert = false,
  severity_sort = true,
  float = { border = 'rounded', source = 'if_many' },
  underline = { severity = { min = vim.diagnostic.severity.WARN } },

  virtual_text = true, -- Text shows up at the end of the line
  virtual_lines = false, -- Text shows up underneath the line, with virtual lines

  -- Same behaviour as the deprecated `jump.float = true`: show the float after ]d / [d.
  jump = {
    on_jump = function(diagnostic, bufnr)
      if diagnostic then vim.diagnostic.open_float { bufnr = bufnr, scope = 'cursor', focus = false } end
    end,
  },
}
