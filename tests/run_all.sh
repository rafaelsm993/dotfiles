#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DOTFILES_TEST_ROOT=$PWD PYTHONDONTWRITEBYTECODE=1
t=$(mktemp -d "${TMPDIR:-/tmp}/dotfiles-test.XXXXXXXX")
trap 'rm -rf -- "$t"' EXIT
export XDG_DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
export TMPDIR=$t/tmp HOME=$t/home XDG_CONFIG_HOME=$t/conf XDG_STATE_HOME=$t/state XDG_RUNTIME_DIR=$t/run XDG_CACHE_HOME=$t/cache
test -f "${SF_NEOVIM_DX_DIR:-../sf-neovim-dx}/lua/sf_neovim_dx/init.lua" || { echo 'sf-neovim-dx is not cloned next to the dotfiles: ./bootstrap.fish --profile desktop --only projects' >&2; exit 1; }
export SF_NEOVIM_DX_DIR="$(realpath "${SF_NEOVIM_DX_DIR:-../sf-neovim-dx}")" SF_NEOVIM_DX_WATCH=0 CODEDIFF_WATCHER_NO_AUTO_INSTALL=1
unset HERMES_HOME WAYLAND_DISPLAY DISPLAY
mkdir -p "$TMPDIR" "$HOME" "$t/bin" "$t/run" "$t/conf/hypr"
chmod 700 "$t/run"
printf '%s\n' '#!/bin/sh' 'exit 1' > "$t/bin/mountpoint"
printf '%s\n' '#!/bin/sh' '[ "$1" = --version ] && echo fixture' > "$t/bin/hermes"
chmod +x "$t/bin/"*
export PATH="$t/bin:$PATH"
for pkg in editor/nvim terminal/wezterm terminal/herdr; do cp -r "config/$pkg/.config/${pkg#*/}" "$t/conf/"; done
for f in bootstrap.fish scripts/bootstrap/*.fish scripts/bootstrap/phases/*.fish; do if test -f "$f"; then fish -n "$f"; fi; done
fish tests/run.fish
fish --no-config tests/fish/test_fastfetch.fish | grep -q DOTFILES_FASTFETCH_OK
fish --no-config tests/fish/test_desktop_prune.fish | grep -q DOTFILES_DESKTOP_PRUNE_OK
fish --no-config tests/fish/test_login.fish | grep -q DOTFILES_LOGIN_OK
fish --no-config tests/fish/test_msys_temp.fish | grep -q DOTFILES_MSYS_TEMP_OK
fish --no-config -i tests/fish/test_herdr_branch.fish | grep -q DOTFILES_HERDR_BRANCH_OK
fish --no-config -i tests/fish/test_hermes_live.fish | grep -q DOTFILES_HERMES_LIVE_OK
fish --no-config tests/fish/test_hermes_live.fish | grep -q DOTFILES_HERMES_LIVE_OK
if command -v oh-my-posh >/dev/null; then fish --no-config -i tests/fish/test_prompt.fish | grep -q DOTFILES_PROMPT_OK; fi
if test -d tests/python; then /usr/bin/python3 -m unittest discover -s tests/python; fi
(cd "$SF_NEOVIM_DX_DIR" && nvim --headless -u NONE -i NONE -c 'set rtp^=.' -c 'luafile tests/run.lua') 2>&1 | tee "$t/sf-neovim-dx.log"
grep -q SF_NEOVIM_DX_TESTS_OK "$t/sf-neovim-dx.log"
nvim --headless -i NONE -c 'doautocmd VimEnter' -c 'luafile tests/nvim/run.lua' 2>&1 | tee "$t/nvim.log"
grep -q DOTFILES_NVIM_TESTS_OK "$t/nvim.log"
cp -r "$SF_NEOVIM_DX_DIR" "$t/sf-neovim-dx"
SF_NEOVIM_DX_DIR="$t/sf-neovim-dx" SF_NEOVIM_DX_WATCH=1 \
  nvim --headless -i NONE -c 'doautocmd VimEnter' -c 'luafile tests/nvim/reload_sf_neovim_dx.lua' 2>&1 | tee "$t/reload.log"
grep -q SF_NEOVIM_DX_RELOAD_OK "$t/reload.log"
wezterm --config-file "$PWD/tests/wezterm/run.lua" show-keys > "$t/keys" 2> "$t/wez.log" || true
grep -q DOTFILES_WEZTERM_TESTS_OK "$t/wez.log" || { cat "$t/wez.log"; exit 1; }
grep -q toggle-noctalia "$t/keys"
herdr config check
git diff --check
