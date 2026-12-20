import QtQuick
import Quickshell
import Quickshell.Wayland

// Animated Rei session lock. Started by dotfiles-lock (apps/screen-themes/lock.py).
ShellRoot {
    id: root
    readonly property bool preview: Quickshell.env("DOTFILES_LOCK_PREVIEW") === "1"

    LockContext {
        id: lockContext
        onUnlocked: {
            if (root.preview) {
                console.info("DOTFILES_LOCK_PREVIEW_UNLOCKED");
            } else {
                // Unlock before exiting, or the compositor keeps a dead lock screen.
                lock.locked = false;
            }
            Qt.quit();
        }
    }

    WlSessionLock {
        id: lock
        locked: !root.preview
        onSecureChanged: {
            if (secure) console.info("DOTFILES_LOCK_SECURE");
        }

        WlSessionLockSurface {
            color: "black"
            LockSurface {
                anchors.fill: parent
                context: lockContext
            }
        }
    }

    LazyLoader {
        active: root.preview
        FloatingWindow {
            implicitWidth: 1720
            implicitHeight: 720
            color: "black"
            LockSurface {
                anchors.fill: parent
                context: lockContext
            }
        }
    }

    Timer {
        running: root.preview && Quickshell.env("DOTFILES_LOCK_SMOKE") === "1"
        interval: 2000
        onTriggered: {
            console.info("DOTFILES_LOCK_SMOKE_OK");
            Qt.quit();
        }
    }
}
