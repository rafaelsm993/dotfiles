# Android SDK for Tauri Android builds (tauri-app docs/BUILD_AND_RUN_ANDROID.md).
# Only when the SDK exists: Android Studio installs it on first run, to ~/Android/Sdk on Linux and
# %LOCALAPPDATA%\Android\Sdk on Windows.
# No JAVA_HOME here: conf.d/java.fish and mise set it (tauri-app pins temurin-17).
set -l sdk $HOME/Android/Sdk
set -q LOCALAPPDATA; and type -q cygpath; and set sdk (cygpath -u $LOCALAPPDATA)/Android/Sdk
if test -d $sdk
    # Gradle and the Tauri CLI are native Windows programs there: give them C:/... (cygpath -m).
    if type -q cygpath
        set -gx ANDROID_HOME (cygpath -m $sdk)
    else
        set -gx ANDROID_HOME $sdk
    end
    set -gx ANDROID_SDK_ROOT $ANDROID_HOME
    set -gx ANDROID_AVD_HOME $HOME/.android/avd
    fish_add_path -g $sdk/platform-tools $sdk/emulator $sdk/cmdline-tools/latest/bin
end
