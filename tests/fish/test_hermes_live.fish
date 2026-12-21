# Interactive `hermes`/`trismegistus` go through hermes-live; scripts do not.
set -l t (mktemp -d)
mkdir $t/bin
for name in hermes hermes-live
    printf '#!/bin/sh\necho %s "$@"\n' $name >$t/bin/$name
    chmod +x $t/bin/$name
end
set -gx PATH $t/bin /usr/bin /bin
source $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/functions/hermes.fish
source $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/functions/trismegistus.fish
function fail -a why
    echo "FAIL hermes-live: $why"
    rm -rf $t
    exit 1
end
if status is-interactive
    test "$(hermes --continue)" = 'hermes-live --continue'; or fail 'interactive hermes'
    test "$(trismegistus)" = 'hermes-live -p trismegistus'; or fail 'trismegistus profile'
    rm $t/bin/hermes-live
    test "$(hermes x)" = 'hermes x'; or fail 'falls back without hermes-live'
else
    test "$(hermes config get display.skin)" = 'hermes config get display.skin'; or fail 'scripts use the plain launcher'
end
rm -rf $t
echo DOTFILES_HERMES_LIVE_OK
