# Oh My Posh follows dotfiles-prompt.env live; Tokyo Night without it.
set -l t (mktemp -d)
set -gx XDG_RUNTIME_DIR $t
# Started from a themed shell, the live colours are already exported.
for var in (set --names | string match 'DOTFILES_PROMPT_*')
    set -e $var
end
source $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/conf.d/dotfiles-prompt.fish
oh-my-posh init fish --config $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/tokyo.omp.json | source
function check -a rgb why
    emit fish_prompt
    fish_prompt | string match -rq "38;2;$rgb"; or begin
        echo "FAIL prompt: $why"; rm -rf $t; exit 1
    end
end
check '122;162;247' 'Tokyo Night default'
printf 'frame=#ff0000\n' >$t/dotfiles-prompt.env
check '255;0;0' 'palette not followed'
printf 'frame=#0000ff\n' >$t/dotfiles-prompt.env
check '0;0;255' 'second change in the same second'
rm $t/dotfiles-prompt.env
check '122;162;247' 'no fallback after the file is gone'
rm -rf $t
echo DOTFILES_PROMPT_OK
