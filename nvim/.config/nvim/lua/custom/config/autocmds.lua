do
  local ns = vim.api.nvim_create_namespace 'fold_vtext'
  local pending = {}

  local function refresh_fold_vtext(buf)
    if not vim.api.nvim_buf_is_valid(buf) then return end
    vim.api.nvim_buf_clear_namespace(buf, ns, 0, -1)
    local n = vim.api.nvim_buf_line_count(buf)
    local row = 0
    while row < n do
      local fc = vim.fn.foldclosed(row + 1)
      if fc == row + 1 then
        local fe = vim.fn.foldclosedend(row + 1)
        if fe > row + 1 then
          local last = vim.trim(vim.fn.getline(fe))
          vim.api.nvim_buf_set_extmark(buf, ns, row, 0, {
            virt_text = { { ' … ' .. last, 'Comment' } },
            virt_text_pos = 'eol',
            priority = 100,
          })
        end
        row = fe > row and fe or row + 1
      else
        row = row + 1
      end
    end
  end

  vim.api.nvim_create_autocmd({ 'BufEnter', 'CursorMoved' }, {
    group = vim.api.nvim_create_augroup('fold-vtext', { clear = true }),
    callback = function(args)
      if pending[args.buf] then return end
      pending[args.buf] = true
      vim.schedule(function()
        pending[args.buf] = nil
        refresh_fold_vtext(args.buf)
      end)
    end,
  })
end
vim.api.nvim_create_autocmd('TextYankPost', {
  desc = 'Highlight when yanking (copying) text',
  group = vim.api.nvim_create_augroup('kickstart-highlight-yank', { clear = true }),
  callback = function() vim.hl.on_yank() end,
})
vim.api.nvim_create_autocmd('ColorScheme', {
  pattern = '*',
  callback = function()
    vim.api.nvim_set_hl(0, 'IblIndent', { fg = '#2a2f45', nocombine = true })
    vim.api.nvim_set_hl(0, 'MiniIndentscopeSymbol', { fg = '#565f89', nocombine = true })
    vim.api.nvim_set_hl(0, 'Folded', { bg = 'none', fg = '#565f89', italic = true })
  end,
})
vim.cmd 'highlight Normal ctermbg=none guibg=none'
