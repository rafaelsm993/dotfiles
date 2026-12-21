-- Auto-close and auto-rename HTML-style tags (<script> -> </script>) via treesitter.
-- Works in html, svelte, vue, jsx/tsx, xml, markdown...
---@module 'lazy'
---@type LazySpec
return {
  'windwp/nvim-ts-autotag',
  event = { 'BufReadPre', 'BufNewFile' },
  opts = {
    opts = {
      enable_close = true, -- <div>  -> <div></div>
      enable_rename = true, -- editing <div> also renames </div>
      enable_close_on_slash = true, -- typing </ completes the closing tag
    },
  },
}
