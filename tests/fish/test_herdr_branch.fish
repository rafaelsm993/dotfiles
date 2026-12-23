# A git switch inside a Herdr pane refreshes the sidebar branch (once per change).
set -g t (mktemp -d)
printf '#!/bin/sh\necho "$@" >>%s/calls\n' $t >$t/dotfiles-herdr-work
chmod +x $t/dotfiles-herdr-work
set -gx PATH $t $PATH
set -gx HERDR_PANE_ID wF:p2
function calls -a want  # the hook is disowned: poll for its output
    for i in (seq 30)
        test -f $t/calls; and test (count (cat $t/calls)) -ge $want; and break
        sleep 0.05
    end
    sleep 0.1
    test -f $t/calls; and count (cat $t/calls); or echo 0
end
function fail -a why
    echo "FAIL herdr-branch: $why"; rm -rf $t; exit 1
end
source $DOTFILES_TEST_ROOT/config/shell/fish/.config/fish/conf.d/herdr-branch.fish
cd $t; command git init -q -b one; command git -c user.name=t -c user.email=t@t commit -q --allow-empty -m i
emit fish_prompt
emit fish_prompt
test (calls 1) -eq 1; or fail 'reported again without a change'
test (cat $t/calls)[1] = 'branch --pane wF:p2'; or fail "wrong call: "(cat $t/calls)[1]
command git switch -q -c two
emit fish_prompt
test (calls 2) -eq 2; or fail 'git switch not reported'
set -e HERDR_PANE_ID
command git switch -q one
emit fish_prompt
test (calls 3) -eq 2; or fail 'reported outside Herdr'
cd /; rm -rf $t
echo DOTFILES_HERDR_BRANCH_OK