#!/usr/bin/env fish
# Tiny test runner: sources tests/test_*.fish, runs every test_* function.
# A test passes when its function returns 0. Usage: fish tests/run.fish

set -g REPO_ROOT (realpath (dirname (status filename))/..)
source $REPO_ROOT/scripts/lib.fish

function assert_eq --argument-names expected actual
    if test "$expected" = "$actual"
        return 0
    end
    echo "    expected: '$expected'"
    echo "    actual:   '$actual'"
    return 1
end

function assert_contains --argument-names needle
    if string match -q -- "*$needle*" $argv[2..-1]
        return 0
    end
    echo "    output does not contain: '$needle'"
    return 1
end

for file in $REPO_ROOT/tests/test_*.fish
    source $file
end

set -l pass 0
set -l fail 0
for fn in (functions --names | string match 'test_*')
    if $fn
        set pass (math $pass + 1)
        echo "  ok $fn"
    else
        set fail (math $fail + 1)
        echo "FAIL $fn"
    end
end
echo "# pass $pass, fail $fail"
test $fail -eq 0
