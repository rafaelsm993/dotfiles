-- Yazi inside Neovim must not detect WezTerm/Herdr (Neovim's terminal cannot
-- draw inline images) nor the Wayland session (ueberzugpp cannot place its
-- window on Hyprland's Lua config), so it previews images with chafa.
local outer = {
	TERM_PROGRAM = "herdr",
	TERM_PROGRAM_VERSION = "0.9.5",
	WEZTERM_EXECUTABLE = "/usr/bin/wezterm-gui",
	WEZTERM_EXECUTABLE_DIR = "/usr/bin",
	XDG_SESSION_TYPE = "wayland",
	WAYLAND_DISPLAY = "wayland-1",
	DISPLAY = ":0",
}
for name, value in pairs(outer) do
	vim.env[name] = value
end
vim.env.WEZTERM_UNIX_SOCKET = "/run/user/1000/wezterm/sock"

require("lazy").load({ plugins = { "yazi.nvim" } })
local seen
local jobstart = vim.fn.jobstart
vim.fn.jobstart = function(cmd, o)
	if type(cmd) == "table" and vim.tbl_contains(cmd, "--chooser-file") then
		seen = {}
		for name in pairs(outer) do
			seen[name] = vim.env[name] or false
		end
		seen.socket = vim.env.WEZTERM_UNIX_SOCKET
		error("stop before spawning yazi")
	end
	return jobstart(cmd, o)
end
pcall(require("yazi").yazi)
vim.fn.jobstart = jobstart
for _, win in ipairs(vim.api.nvim_list_wins()) do
	if vim.api.nvim_win_get_config(win).relative ~= "" then
		vim.api.nvim_win_close(win, true)
	end
end

assert(seen, "yazi was not started")
for name in pairs(outer) do
	assert(seen[name] == false, name .. " leaked into yazi")
	assert(vim.env[name] == outer[name], name .. " not restored in Neovim")
end
assert(seen.socket == "/run/user/1000/wezterm/sock", "unrelated variables must stay")
vim.v.errmsg = ""
