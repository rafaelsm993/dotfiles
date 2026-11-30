#!/usr/bin/env fish
# Change the volume of the focused window's audio streams only.
# Usage: focused-volume.fish up|down|mute [step%]   (bound to Super + knob)
#
# A stream belongs to the window when its PID (or its PipeWire client's PID) is the
# window's process or a descendant of it, which covers browsers/Electron playing
# from child processes. Streams with no usable PID (e.g. Spotify) fall back to
# an exact match of the app name against the window class.

set -l action $argv[1]
set -l step 5
set -q argv[2]; and set step $argv[2]

# One popup that updates in place: Noctalia ignores the x-canonical-private-synchronous
# hint, so remember the notification ID and replace it on the next step.
function notify
    set -l idfile $XDG_RUNTIME_DIR/focused-volume.notify-id
    set -l replace
    test -s $idfile; and set replace -r (cat $idfile)
    notify-send -a Volume -t 1500 -p $replace $argv >$idfile
end

set -l win (hyprctl activewindow -j)
set -l wpid (echo $win | jq -r '.pid // empty')
set -l class (echo $win | jq -r '.class // empty' | string lower)
test -n "$wpid"; or exit 0

# Window PID plus all descendants
set -l pids $wpid
set -l queue $wpid
set -l tree (ps -e -o pid=,ppid=)
while set -q queue[1]
    set -l parent $queue[1]
    set -e queue[1]
    for line in $tree
        set -l f (string split -n ' ' -- (string trim -- $line))
        if test "$f[2]" = "$parent"
            set -a pids $f[1]
            set -a queue $f[1]
        end
    end
end

set -l pid_json (printf '"%s",' $pids | string trim -r -c ,)
set -l clients (pactl -f json list clients | jq -c '[.[] | {key: (.index|tostring), value: .properties["application.process.id"]}] | from_entries')
set -l streams (pactl -f json list sink-inputs | jq -r --argjson clients "$clients" --arg class "$class" "
    [$pid_json] as \$pids
    | .[]
    | .properties as \$p
    | (\$p[\"application.process.id\"] // \$clients[\$p[\"client.id\"]]) as \$pid
    | ([\$p[\"application.name\"], \$p[\"node.name\"], \$p[\"application.process.binary\"]]
        | map(select(. != null and . != \"\") | ascii_downcase)) as \$names
    | select((\$pid != null and (\$pids | index(\$pid)))
        or (\$class != \"\" and (\$names | index(\$class))))
    | .index")

if not set -q streams[1]
    notify "No audio from $class"
    exit 0
end

for idx in $streams
    switch $action
        case up
            # Cap at 100%: find the current level, then raise by the step
            set -l cur (pactl -f json list sink-inputs | jq -r ".[] | select(.index==$idx) | [.volume[].value_percent][0] | rtrimstr(\"%\")")
            set -l new (math "min($cur + $step, 100)")
            pactl set-sink-input-volume $idx $new%
        case down
            pactl set-sink-input-volume $idx -$step%
        case mute
            pactl set-sink-input-mute $idx toggle
    end
end

set -l info (pactl -f json list sink-inputs | jq -r ".[] | select(.index==$streams[1]) | \"\([.volume[].value_percent][0] | rtrimstr(\"%\")) \(.mute)\"")
set -l level (string split ' ' -- $info)
set -l label "$class: $level[1]%"
test "$level[2]" = true; and set label "$class: muted"
notify -h int:value:$level[1] $label
