// Clawd's seven poses, drawn settled by ClawdSprite, with the state each one stands for.
import QtQuick
import QtQuick.Window
import "../pkg/contents/ui"
import "config.js" as Cfg

Window {
    id: win
    visible: true
    width: 7 * 124 + 24
    height: 150
    color: "transparent"

    readonly property var poses: [
        ["ready", "Ready"], ["working", "Working"], ["waiting", "Needs you"], ["briefing", "With subagents"],
        ["done", "Finished"], ["error", "Error"], ["sleeping", "Idle"]
    ]

    Item {
        id: sheet
        anchors.fill: parent
        Rectangle {
            anchors.fill: parent
            radius: 10
            color: "#202326"
            border.width: 1
            border.color: "#3a3f44"
        }
        Row {
            x: 12
            y: 16
            spacing: 0
            Repeater {
                model: win.poses
                delegate: Item {
                    id: cell
                    required property var modelData
                    width: 124
                    height: 120
                    ClawdSprite {
                        x: 14
                        y: 0
                        pose: cell.modelData[0]
                        px: 4
                        scarf: "#ffe08a"
                        running: false
                    }
                    Text {
                        y: 78
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        textFormat: Text.PlainText
                        text: cell.modelData[0]
                        color: "#fcfcfc"
                        font.pixelSize: 14
                        font.weight: Font.DemiBold
                    }
                    Text {
                        y: 98
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        textFormat: Text.PlainText
                        text: cell.modelData[1]
                        color: "#a1a9b1"
                        font.pixelSize: 12
                    }
                }
            }
        }
    }

    Capture {
        id: cap
        steps: [
            { ms: 1200, run: function (done) { cap.save(sheet, "poses.png", done); } }
        ]
        Component.onCompleted: start()
    }
}
