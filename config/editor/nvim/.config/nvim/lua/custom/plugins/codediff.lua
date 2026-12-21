return {
  'esmuellert/codediff.nvim',
  cmd = 'CodeDiff',
  build = ':CodeDiff install', -- fetch the diff library with the plugin, not on first use
  opts = { keymaps = { view = { quit = 'q' } } },
}