// The question under the Services rows when a button needs a second click: clawd-service answered with exit 4 and a
// line, and Services.mjs turned that into `text` ("Render server has 3 jobs queued. Stop it anyway?") and the label of the
// button that goes ahead ("Stop" or "Start"). Confirming makes the widget run the same command again with --force.
//
// Cancel is the highlighted button and takes the keyboard focus when the bar appears, so a stray Enter or Space
// declines; Escape declines too. The amber edge is the colour of "needs you".
import QtQuick
import QtQuick.Layouts
import "../code/theme.mjs" as Theme

Rectangle {
    id: bar

    property string text: ""
    property string confirmText: "Stop"
    property bool busy: false           // a command is running: no second click until it ends

    signal confirmed()
    signal cancelled()

    implicitHeight: Theme.sizes.control + 2 * Theme.gaps.medium
    radius: Theme.radii.control
    color: Theme.colors.warningFill
    border.width: 1
    border.color: Theme.colors.waiting

    Accessible.role: Accessible.AlertMessage
    Accessible.name: bar.text

    Keys.onEscapePressed: bar.cancelled()

    onVisibleChanged: {
        if (visible) cancelButton.forceActiveFocus();
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Theme.gaps.large
        anchors.rightMargin: Theme.gaps.medium
        anchors.topMargin: Theme.gaps.medium
        anchors.bottomMargin: Theme.gaps.medium
        spacing: Theme.gaps.medium

        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            text: bar.text
            elide: Text.ElideRight
            color: Theme.colors.text
            font.pixelSize: Theme.fonts.body
        }
        ActionButton {
            id: confirmButton
            objectName: "confirmButton"
            text: bar.confirmText
            enabled: !bar.busy
            Accessible.description: "Go ahead: " + bar.text
            onClicked: bar.confirmed()
        }
        ActionButton {
            id: cancelButton
            objectName: "cancelButton"
            text: "Cancel"
            primary: true
            onClicked: bar.cancelled()
        }
    }
}
