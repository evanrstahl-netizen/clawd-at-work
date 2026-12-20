// The panel's icon: Clawd in the pose of the most urgent state, at the largest whole pixel size that fits the
// panel's height, with an amber badge counting the sessions that wait for you. Only a working or waiting Clawd
// animates here (and not in quiet mode); every other pose is drawn settled.
import QtQuick
import QtQuick.Layouts
import "../code/format.mjs" as Format
import "../code/theme.mjs" as Theme

Item {
    id: compact

    property var backend: null
    property bool expanded: false

    signal activated()

    readonly property string urgent: backend ? backend.mostUrgent : ""
    readonly property int waitingCount: backend ? backend.waitingCount : 0
    readonly property bool quiet: backend ? backend.quiet : false
    // The sprite is 24 x 16 cells; whole pixel sizes only, so it stays crisp.
    readonly property int spriteScale: Math.max(1, Math.floor(height / 16))

    Layout.minimumWidth: sprite.width + 12
    Layout.preferredWidth: sprite.width + 12
    Layout.minimumHeight: 16

    Rectangle {
        anchors.fill: parent
        anchors.margins: 1
        radius: Theme.radii.control
        color: Theme.colors.rowSelected
        opacity: compact.expanded ? 1 : (mouse.containsMouse ? 0.7 : 0)
    }

    ClawdSprite {
        id: sprite
        anchors.centerIn: parent
        pose: Format.poseOfState(compact.urgent)
        px: compact.spriteScale
        scarf: ""
        running: !compact.quiet && (compact.urgent === "working" || compact.urgent === "waiting")
    }

    Rectangle {
        visible: compact.waitingCount > 0
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.topMargin: 2
        anchors.rightMargin: 2
        height: 16
        width: Math.max(16, badgeText.implicitWidth + 8)
        radius: 8
        color: Theme.colors.waiting
        Text {
            id: badgeText
            textFormat: Text.PlainText
            anchors.centerIn: parent
            text: compact.waitingCount
            color: Theme.colors.tag
            font.pixelSize: Theme.fonts.label
            font.weight: Font.Bold
        }
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        onClicked: compact.activated()
        Accessible.role: Accessible.Button
        Accessible.name: "Clawd panel: " + (Format.summary(compact.backend ? compact.backend.sessions : []) || "no sessions")
    }
}
