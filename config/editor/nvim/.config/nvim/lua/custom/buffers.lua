-- Closing a buffer tab must never close a window or tab page. Plain :bdelete
-- closes every window showing the buffer, so closing the last buffer of the
-- workspace killed the whole tab page and stranded an open CodeDiff tab.
local api = vim.api

local M = {}

local function windows(buf)
  local here, elsewhere = {}, false
  local tab = api.nvim_get_current_tabpage()
  for _, win in ipairs(vim.fn.win_findbuf(buf)) do
    if api.nvim_win_get_tabpage(win) == tab then
      here[#here + 1] = win
    else
      elsewhere = true
    end
  end
  return here, elsewhere
end

---<leader>bx / bufferline close: delete the buffer but keep the layout. A buffer
---still shown in another tab (the local side of a CodeDiff) only leaves this tab.
function M.close(buf)
  buf = (buf == nil or buf == 0) and api.nvim_get_current_buf() or buf
  local bufremove = require 'mini.bufremove'
  local here, elsewhere = windows(buf)
  if not elsewhere then return bufremove.delete(buf, false) end
  for _, win in ipairs(here) do
    bufremove.unshow_in_window(win)
  end
  if not vim.bo[buf].modified then vim.bo[buf].buflisted = false end
end

return M
