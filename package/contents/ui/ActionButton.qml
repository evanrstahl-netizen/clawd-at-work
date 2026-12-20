// The popup's button: 6 px corners, a 1 px border, a 13 px label, 32 px tall, the same everywhere (the header, a session's
// row, the Services rows and the confirmation bar). `primary` (and `checked`) fill it with the accent colour. Keyboard focus
// draws a 2 px accent ring 2 px outside it. It is a real Controls button, so Tab, Space and Enter work. A disabled one is
// half transparent. The values come from code/theme.mjs.
import QtQuick
import QtQuick.Controls as QQC2
import "../code/theme.mjs" as Theme

QQC2.Button {
    id: control

    property bool primary: false

    implicitHeight: Theme.sizes.control
    implicitWidth: Math.max(64, label.implicitWidth + 28)
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    opacity: enabled ? 1.0 : 0.5

    readonly property bool filled: control.primary || control.checked

    background: Rectangle {
        radius: Theme.radii.control
        color: control.filled ? (control.down ? Theme.colors.accentPressed : Theme.colors.accent)
             : control.down ? Theme.colors.controlPressed
             : control.hovered ? Theme.colors.controlHover : Theme.colors.control
        border.width: 1
        border.color: control.filled ? Theme.colors.accent : Theme.colors.cardBorder

        Rectangle {
            anchors.fill: parent
            anchors.margins: -Theme.sizes.focusRing
            radius: Theme.radii.control + Theme.sizes.focusRing
            color: "transparent"
            border.width: Theme.sizes.focusRing
            border.color: Theme.colors.accent
            visible: control.visualFocus
        }
    }

    contentItem: Text {
        id: label
        textFormat: Text.PlainText
        text: control.text
        color: control.filled ? Theme.colors.onAccent : Theme.colors.text
        font.pixelSize: Theme.fonts.secondary
        font.weight: control.filled ? Font.DemiBold : Font.Normal
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
}
