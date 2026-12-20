# Hermes ships its own completion (`hermes completion fish`). Generating it takes
# about a second, so keep a copy and refresh it weekly or when it is missing.
set -l cache (set -q XDG_CACHE_HOME; and echo $XDG_CACHE_HOME; or echo ~/.cache)/fish/hermes-completion.fish
if not test -s $cache; or test (math (date +%s) - (path mtime -- $cache)) -gt 604800
    mkdir -p (path dirname -- $cache)
    if command -q hermes; and hermes completion fish >$cache.new 2>/dev/null; and test -s $cache.new
        mv -f $cache.new $cache
    else
        rm -f $cache.new
    end
end
test -s $cache; and source $cache
