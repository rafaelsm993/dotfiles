import QtQuick
import QtQuick.Effects
import QtQuick.Layouts
import QtMultimedia
import Quickshell

Item {
    id: root
    required property LockContext context

    readonly property string theme: Quickshell.env("DOTFILES_LOCK_THEME") || "/usr/share/sddm/themes/silent-dotfiles-rei"
    readonly property string core: "/usr/share/sddm/themes/silent-dotfiles-core"
    readonly property color accent: "#C3C6FB"
    readonly property bool login: context.loginVisible

    focus: true
    onLoginChanged: login ? password.forceActiveFocus() : root.forceActiveFocus()

    // Cover screen: any printable key opens the login panel and starts the password.
    Keys.onPressed: event => {
        if (root.login) return;
        root.context.loginVisible = true;
        if (event.text.length > 0 && event.key !== Qt.Key_Escape && event.key !== Qt.Key_Return && event.key !== Qt.Key_Enter)
            root.context.currentText += event.text;
        event.accepted = true;
    }

    FontLoader { id: black; source: "file://" + root.core + "/fonts/redhat/RedHatDisplay-Black.otf" }
    FontLoader { source: "file://" + root.core + "/fonts/redhat/RedHatDisplay-Bold.otf" }
    FontLoader { source: "file://" + root.core + "/fonts/redhat/RedHatDisplay-SemiBold.otf" }
    FontLoader { source: "file://" + root.core + "/fonts/redhat/RedHatDisplay-Regular.otf" }
    readonly property string family: black.name

    Item {
        id: scene
        anchors.fill: parent
        property real blur: root.login ? 0.0 : 1.0
        Behavior on blur { NumberAnimation { duration: 150 } }

        // A visible layer keeps video frames flowing; a hidden MultiEffect source freezes them.
        layer.enabled: true
        layer.effect: MultiEffect {
            blurEnabled: true
            blurMax: 32
            blur: scene.blur
        }

        Image {
            anchors.fill: parent
            source: "file://" + root.theme + "/backgrounds/asset.png"
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }
        Video {
            anchors.fill: parent
            source: "file://" + root.theme + "/backgrounds/asset.mp4"
            fillMode: VideoOutput.PreserveAspectCrop
            loops: MediaPlayer.Infinite
            autoPlay: true
        }
    }

    MouseArea {
        anchors.fill: parent
        enabled: !root.login
        onClicked: root.context.loginVisible = true
    }

    ColumnLayout {
        id: cover
        anchors.left: parent.left
        anchors.leftMargin: root.height / 10
        anchors.verticalCenter: parent.verticalCenter
        spacing: -15
        opacity: root.login ? 0 : 1
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 150 } }

        Text {
            id: clock
            Layout.alignment: Qt.AlignHCenter
            font.family: root.family
            font.pixelSize: 120
            font.weight: Font.Black
            color: root.accent
        }
        Text {
            id: date
            Layout.alignment: Qt.AlignHCenter
            font.family: root.family
            font.pixelSize: 25
            font.weight: Font.DemiBold
            color: root.accent
        }
        Timer {
            interval: 1000
            running: true
            repeat: true
            triggeredOnStart: true
            onTriggered: {
                const now = new Date();
                clock.text = now.toLocaleString(Qt.locale("en_US"), "hh:mm");
                date.text = now.toLocaleString(Qt.locale("en_US"), "dddd, MMMM dd, yyyy");
            }
        }
    }

    ColumnLayout {
        anchors.left: parent.left
        anchors.leftMargin: 50
        anchors.verticalCenter: parent.verticalCenter
        spacing: 10
        opacity: root.login ? 1 : 0
        scale: root.login ? 1 : 0.5
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 150 } }
        Behavior on scale { NumberAnimation { duration: 150 } }

        Rectangle {
            Layout.preferredWidth: 120
            Layout.preferredHeight: 120
            radius: 30
            color: "transparent"
            border.width: 3
            border.color: root.accent

            Image {
                id: face
                anchors.fill: parent
                anchors.margins: 3
                source: "file:///var/lib/AccountsService/icons/" + Quickshell.env("USER")
                fillMode: Image.PreserveAspectCrop
                visible: false
                onStatusChanged: {
                    if (status === Image.Error) source = "file://" + root.core + "/icons/user-default.svg";
                }
            }
            Rectangle {
                id: faceMask
                anchors.fill: face
                radius: 27
                visible: false
                layer.enabled: true
            }
            MultiEffect {
                anchors.fill: face
                source: face
                maskEnabled: true
                maskSource: faceMask
            }
        }

        Text {
            text: Quickshell.env("USER")
            font.family: root.family
            font.pixelSize: 16
            font.weight: Font.Bold
            color: root.accent
        }

        RowLayout {
            spacing: 5

            Rectangle {
                Layout.preferredWidth: 200
                Layout.preferredHeight: 30
                radius: 10
                color: "transparent"
                border.width: 2
                border.color: root.accent

                Image {
                    id: keyIcon
                    anchors.left: parent.left
                    anchors.leftMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    width: 16
                    height: 16
                    sourceSize: Qt.size(16, 16)
                    source: "file://" + root.core + "/icons/password.svg"
                    visible: false
                }
                MultiEffect {
                    anchors.fill: keyIcon
                    source: keyIcon
                    colorization: 1
                    colorizationColor: root.accent
                }
                TextInput {
                    id: password
                    anchors.left: keyIcon.right
                    anchors.leftMargin: 6
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    clip: true
                    font.family: root.family
                    font.pixelSize: 12
                    color: root.accent
                    echoMode: TextInput.Password
                    passwordCharacter: "●"
                    inputMethodHints: Qt.ImhSensitiveData
                    enabled: !root.context.unlockInProgress
                    onTextChanged: root.context.currentText = text
                    onAccepted: root.context.tryUnlock()
                    Keys.onEscapePressed: {
                        root.context.currentText = "";
                        root.context.loginVisible = false;
                    }
                    Connections {
                        target: root.context
                        function onCurrentTextChanged() {
                            if (password.text !== root.context.currentText) password.text = root.context.currentText;
                        }
                    }
                }
            }

            Rectangle {
                visible: root.context.currentText !== ""
                Layout.preferredWidth: 30
                Layout.preferredHeight: 30
                radius: 10
                border.width: 2
                border.color: root.accent
                color: button.containsMouse ? root.accent : "transparent"

                Image {
                    id: arrow
                    anchors.centerIn: parent
                    width: 18
                    height: 18
                    sourceSize: Qt.size(18, 18)
                    source: "file://" + root.core + "/icons/arrow-right.svg"
                    visible: false
                }
                MultiEffect {
                    anchors.fill: arrow
                    source: arrow
                    colorization: 1
                    colorizationColor: button.containsMouse ? "#000000" : root.accent
                }
                MouseArea {
                    id: button
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: root.context.tryUnlock()
                }
            }
        }

        Text {
            text: root.context.unlockInProgress ? "Unlocking…" : (root.context.showFailure ? "Incorrect password" : "")
            font.family: root.family
            font.pixelSize: 11
            color: "#FFFFFF"
        }
    }
}
