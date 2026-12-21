# Make mise-managed commands available even with a local config.fish.
if command -q mise
    mise activate fish --shims | source
end
