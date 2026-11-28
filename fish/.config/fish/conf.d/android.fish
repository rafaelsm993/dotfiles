# Android SDK for Tauri Android builds (tauri-app docs/BUILD_AND_RUN_ANDROID.md).
# Only when the SDK exists: Android Studio installs it to ~/Android/Sdk on first run.
# No JAVA_HOME here: conf.d/java.fish and mise set it (tauri-app pins temurin-17).
if test -d $HOME/Android/Sdk
    set -gx ANDROID_HOME $HOME/Android/Sdk
    set -gx ANDROID_SDK_ROOT $ANDROID_HOME
    set -gx ANDROID_AVD_HOME $HOME/.android/avd
    fish_add_path -g $ANDROID_HOME/platform-tools $ANDROID_HOME/emulator $ANDROID_HOME/cmdline-tools/latest/bin
end
