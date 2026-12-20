// The panel icon (CompactClawd) in each state it can show, and the two that move (working, waiting) recorded.
// The backend is a plain object with the four properties CompactClawd reads, as Backend.qml would set them.
import QtQuick
import QtQuick.Window
import "../pkg/contents/ui"
import "config.js" as Cfg

Window {
    id: win
    visible: true
    width: 430
    height: 180
    color: "#ffffff"

    readonly property int panelHeight: 44      // Plasma's default panel thickness; the icon is 44 px tall

    // [most urgent state, sessions waiting for you]
    readonly property var states: [["", 0], ["ready", 0], ["working", 0], ["waiting", 2], ["done", 0], ["error", 0]]

    Rectangle {
        id: strip
        x: 0
        y: 0
        width: 430
        height: 64
        color: "#232629"
        Row {
            x: 10
            y: 10
            spacing: 10
            Repeater {
                model: win.states
                delegate: CompactClawd {
                    id: icon
                    required property var modelData
                    width: 60
                    height: win.panelHeight
                    backend: ({ mostUrgent: icon.modelData[0], waitingCount: icon.modelData[1], quiet: false, sessions: [] })
                }
            }
        }
    }

    // the animated pair: a second strip, grabbed over and over
    Rectangle {
        id: pair
        x: 0
        y: 100
        width: 150
        height: 64
        color: "#232629"
        Row {
            x: 10
            y: 10
            spacing: 10
            CompactClawd {
                width: 60
                height: win.panelHeight
                backend: ({ mostUrgent: "working", waitingCount: 0, quiet: false, sessions: [] })
            }
            CompactClawd {
                width: 60
                height: win.panelHeight
                backend: ({ mostUrgent: "waiting", waitingCount: 1, quiet: false, sessions: [] })
            }
        }
    }

    Capture {
        id: cap
        steps: [
            { ms: 1500, run: function (done) { cap.save(strip, "panel-raw.png", done); } },
            { ms: 100, run: function (done) { cap.record(pair, "panelanim", 2000, null, done); } }
        ]
        Component.onCompleted: start()
    }
}
