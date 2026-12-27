# Where sf (oclif) keeps its config: %LOCALAPPDATA%\sf on Windows, ~/.config/sf elsewhere.
function _sf_config_dir
    if test "$PROFILE" = windows
        echo (_winpath_u $LOCALAPPDATA)/sf
    else
        echo $HOME/.config/sf
    end
end

# One `sf plugins install`. Plugins with native modules (the modeler) build
# them with node-gyp, which downloads node headers into ~/.cache/node-gyp. A cut
# download leaves a version dir without common.gypi that node-gyp never
# refetches, so drop incomplete dirs before the next try.
function sf_plugin_install --argument-names plugin
    sf plugins install $plugin; and return 0
    for d in (path filter -d $HOME/.cache/node-gyp/*)
        test -f $d/include/node/common.gypi; or rm -rf $d
    end
    return 1
end

function phase_sfplugins
    log_info "Phase: Salesforce CLI plugins"

    if not have sf
        log_error "sf not found - run the mise phase first (@salesforce/cli is a mise npm: tool)"
        return 1
    end

    set -l wanted (selected_read_list $REPO_ROOT/scripts/sf-plugins.txt)
    set -l allow (_sf_config_dir)/unsignedPluginAllowList.json
    set -l current '[]'
    test -f $allow; and set current (cat $allow | string collect)
    set -l merged (echo $current | jq -c --args '. + $ARGS.positional | unique' $wanted)
    if test "$merged" != "$(echo $current | jq -c 'unique')"
        run mkdir -p (dirname $allow)
        if test $DOTFILES_DRY_RUN -eq 0
            echo $merged >$allow
        end
        log_ok "allowlisted: $wanted"
    end

    set -l installed (sf plugins --json 2>/dev/null | jq -r '.[].name')
    set -l failures 0
    for p in $wanted
        if contains $p $installed
            log_skip "$p already installed"
        else if not run retry 3 sf_plugin_install $p
            log_error "sf plugin $p failed to install"
            set failures (math $failures + 1)
        end
    end
    test $failures -eq 0
end
