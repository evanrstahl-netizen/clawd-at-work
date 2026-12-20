// The popup of the mock: Popup.qml's header, a picture of the mock office (rendered by Mock.qml, nearest-neighbour), the session list with
// MockRow's subagent lines, and the real Services section. The popup is as wide as the office plus 32 px of margins.
import QtQuick
import QtQuick.Window
import QtQuick.Layouts
import "../pkg/contents/code/format.mjs" as Format
import "../pkg/contents/code/theme.mjs" as Theme
import "../pkg/contents/ui"
import "config.js" as Cfg

Window {
    id: win
    visible: true
    readonly property var pd: Cfg.popup
    readonly property int sceneW: pd.sceneW
    readonly property int sceneH: pd.sceneH
    width: sceneW + 2 * Theme.gaps.card
    height: column.implicitHeight + 2 * Theme.gaps.card
    color: "transparent"

    Item {
        id: card
        objectName: "card"
        width: win.width
        height: win.height

        Rectangle {
            anchors.fill: parent
            radius: Theme.radii.card
            color: Theme.colors.card
            border.width: 1
            border.color: Theme.colors.cardBorder
        }

        ColumnLayout {
            id: column
            x: Theme.gaps.card
            y: Theme.gaps.card
            width: win.sceneW
            spacing: Theme.gaps.large

            ColumnLayout {
                Layout.fillWidth: true
                spacing: Theme.gaps.medium / 2
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Theme.gaps.large
                    Text {
                        Layout.fillWidth: true
                        text: "Claude Code"
                        color: Theme.colors.text
                        font.pixelSize: Theme.fonts.title
                        font.weight: Font.DemiBold
                        textFormat: Text.PlainText
                    }
                    ActionButton { text: "New session ▾" }
                    ActionButton { text: "Keep open" }
                    ActionButton { text: "Quiet" }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Theme.gaps.large
                    Text {
                        Layout.fillWidth: true
                        text: win.pd.summary
                        color: Theme.colors.textSecondary
                        font.pixelSize: Theme.fonts.secondary
                        textFormat: Text.PlainText
                    }
                    Row {
                        spacing: 6
                        Text { text: "GPU"; color: Theme.colors.textMuted; font.pixelSize: Theme.fonts.caption; font.weight: Font.DemiBold; textFormat: Text.PlainText }
                        Text { text: "412 W · 18.2 GB · 64 °C"; color: Theme.colors.text; font.family: "monospace"; font.pixelSize: Theme.fonts.caption; textFormat: Text.PlainText }
                    }
                }
            }

            // the office: the picture of the mock scene, with the widget's 8 px corners painted over in the card colour
            Item {
                id: office
                Layout.preferredWidth: win.sceneW
                Layout.preferredHeight: win.sceneH
                clip: true
                Image {
                    anchors.fill: parent
                    source: "../scenes/" + win.pd.scene
                    smooth: false
                    cache: false
                    sourceSize: Qt.size(win.sceneW, win.sceneH)
                }
                Canvas {
                    anchors.fill: parent
                    z: 10
                    antialiasing: true
                    onPaint: {
                        const ctx = getContext("2d");
                        const r = Theme.radii.panel;
                        ctx.clearRect(0, 0, width, height);
                        ctx.fillStyle = Theme.colors.card;
                        function corner(tx, ty, sx, sy) {
                            ctx.save();
                            ctx.translate(tx, ty);
                            ctx.scale(sx, sy);
                            ctx.beginPath();
                            ctx.moveTo(0, 0);
                            ctx.lineTo(r, 0);
                            ctx.arc(r, r, r, -Math.PI / 2, Math.PI, true);
                            ctx.closePath();
                            ctx.fill();
                            ctx.restore();
                        }
                        corner(0, 0, 1, 1);
                        corner(width, 0, -1, 1);
                        corner(0, height, 1, -1);
                        corner(width, height, -1, -1);
                    }
                }
            }

            Column {
                Layout.fillWidth: true
                spacing: Theme.gaps.small
                Repeater {
                    model: win.pd.sessions
                    delegate: MockRow {
                        required property var modelData
                        d: modelData
                        width: win.sceneW
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: Theme.colors.cardBorder
            }

            Services {
                Layout.fillWidth: true
                model: svc
            }
        }
    }

    ListModel {
        id: svc
        ListElement { sid: "render"; svcName: "Render server"; svcStatus: "Running · 3 jobs"; svcDot: "#27ae60"; openLabel: "Open"; toggleLabel: "Stop"; toggleAction: "stop" }
        ListElement { sid: "model"; svcName: "Model server"; svcStatus: "Stopped"; svcDot: "#a1a9b1"; openLabel: ""; toggleLabel: "Start"; toggleAction: "start" }
        ListElement { sid: "docs"; svcName: "Docs preview"; svcStatus: "Running · 2 pages changed"; svcDot: "#27ae60"; openLabel: "Open"; toggleLabel: ""; toggleAction: "" }
    }

    Timer {
        interval: 2500
        running: true
        onTriggered: {
            card.grabToImage(function (result) {
                if (!result.saveToFile(Cfg.out + "/" + Cfg.name + ".png")) console.warn("capture: could not save");
                console.log("GEOM popup " + card.width + " " + card.height);
                Qt.quit();
            });
        }
    }
}
