// One mock office scene: a variant's room (SVG), the window sky, labels, floor rings, and real ClawdSprite figures.
//
// Everything comes from config.js (`scene`, written by run_mocks.py): the SVG background, where the windows are (the sky of
// skyparts.js is painted over each), the labels, flat decorations (rects), and the figures. The figures are the widget's own
// ClawdSprite, drawn with whole pixels, with the widget's name tag style; the spike adds a session chip (letter in the
// session's accent colour) to the tag and a floor ring in the same accent. Nothing here walks or animates.
import QtQuick
import QtQuick.Window
import "../pkg/contents/code/office.mjs" as OfficeLogic
import "../pkg/contents/code/skyparts.js" as SkyParts
import "../pkg/contents/code/theme.mjs" as Theme
import "../pkg/contents/ui"
import "config.js" as Cfg

Window {
    id: win
    visible: true
    width: Cfg.scene.w
    height: Cfg.scene.h
    color: "#1b1e21"

    readonly property var scene: Cfg.scene
    readonly property var skyNow: OfficeLogic.sky(new Date(2026, 11, 19, 12, 30))

    Item {
        id: stage
        objectName: "stage"
        width: win.scene.w
        height: win.scene.h
        clip: true

        Image {
            x: 0
            y: 0
            width: win.scene.w
            height: win.scene.h
            source: "../images/" + win.scene.svg
            sourceSize: Qt.size(win.scene.w, win.scene.h)
            smooth: false
            cache: false
            asynchronous: false
        }

        // the window skies: SkyParts is drawn for the shipped window at (0, 0); each mock window is that, moved by whole cells
        Repeater {
            model: win.scene.windows
            delegate: Item {
                id: sky
                required property var modelData
                x: modelData.dx * 4
                y: modelData.dy * 4
                Repeater {
                    model: SkyParts.parts
                    delegate: Rectangle {
                        required property var modelData
                        function value(v) {
                            return (typeof v === "string" && v.charAt(0) !== "#") ? win.skyNow[v] : v;
                        }
                        x: value(modelData.x) * SkyParts.UNIT
                        y: value(modelData.y) * SkyParts.UNIT
                        width: value(modelData.w) * SkyParts.UNIT
                        height: value(modelData.h) * SkyParts.UNIT
                        color: value(modelData.fill)
                        opacity: modelData.opacity === undefined ? 1 : value(modelData.opacity)
                        antialiasing: false
                    }
                }
                Repeater {
                    model: SkyParts.mullions
                    delegate: Rectangle {
                        required property var modelData
                        x: modelData.x * SkyParts.UNIT
                        y: modelData.y * SkyParts.UNIT
                        width: modelData.w * SkyParts.UNIT
                        height: modelData.h * SkyParts.UNIT
                        color: modelData.fill
                        antialiasing: false
                    }
                }
            }
        }

        // flat decorations on the floor: rects in px {x, y, w, h, color, opacity}
        Repeater {
            model: win.scene.deco
            delegate: Rectangle {
                required property var modelData
                x: modelData.x
                y: modelData.y
                width: modelData.w
                height: modelData.h
                color: modelData.color
                opacity: modelData.opacity === undefined ? 1 : modelData.opacity
                antialiasing: false
            }
        }

        // labels: the station labels of the widget (11 px, with the 1 px shadow)
        Repeater {
            model: win.scene.labels
            delegate: Item {
                id: lab
                required property var modelData
                x: modelData.x
                y: modelData.y
                z: 100000
                Text {
                    x: 0
                    y: 1
                    textFormat: Text.PlainText
                    text: lab.modelData.text
                    color: Theme.colors.stationLabelShadow
                    font.pixelSize: lab.modelData.size || Theme.fonts.label
                    font.weight: lab.modelData.bold ? Font.DemiBold : Font.Normal
                    lineHeight: 13
                    lineHeightMode: Text.FixedHeight
                }
                Text {
                    textFormat: Text.PlainText
                    text: lab.modelData.text
                    color: lab.modelData.color || Theme.colors.stationLabel
                    font.pixelSize: lab.modelData.size || Theme.fonts.label
                    font.weight: lab.modelData.bold ? Font.DemiBold : Font.Normal
                    lineHeight: 13
                    lineHeightMode: Text.FixedHeight
                }
            }
        }

        // the Clawds
        Repeater {
            model: win.scene.figures
            delegate: Item {
                id: fig
                required property var modelData
                readonly property int spx: modelData.px
                readonly property int spriteW: 24 * spx
                readonly property int spriteH: 16 * spx
                x: modelData.x
                y: modelData.y
                z: Math.round(modelData.y + spriteH) + (modelData.zbias || 0)
                width: spriteW
                height: spriteH + 16

                // floor ring in the session's accent: three rows of whole sprite pixels around the feet
                Item {
                    id: ring
                    visible: modelData.ring !== undefined && modelData.ring !== ""
                    readonly property int cw: fig.modelData.kind === "lead" ? 20 : 16
                    readonly property int c0: 12 - cw / 2
                    Rectangle { x: (ring.c0 + 2) * fig.spx; y: 13 * fig.spx; width: (ring.cw - 4) * fig.spx; height: fig.spx; color: fig.modelData.ring || "#000"; opacity: 0.55 }
                    Rectangle { x: ring.c0 * fig.spx; y: 14 * fig.spx; width: 2 * fig.spx; height: fig.spx; color: fig.modelData.ring || "#000" }
                    Rectangle { x: (ring.c0 + ring.cw - 2) * fig.spx; y: 14 * fig.spx; width: 2 * fig.spx; height: fig.spx; color: fig.modelData.ring || "#000" }
                    Rectangle { x: (ring.c0 + 2) * fig.spx; y: 15 * fig.spx; width: (ring.cw - 4) * fig.spx; height: fig.spx; color: fig.modelData.ring || "#000" }
                }

                Rectangle {
                    x: 5 * fig.spx
                    y: fig.spriteH - fig.spx
                    width: 14 * fig.spx
                    height: fig.spx
                    color: Qt.rgba(0, 0, 0, 0.35)
                    visible: !ring.visible
                }

                ClawdSprite {
                    x: 0
                    y: 0
                    pose: fig.modelData.pose
                    px: fig.spx
                    scarf: fig.modelData.scarf
                    running: false
                }

                // a flag on a pole by the shoulder (the "pennant" cue: it survives without a tag): 1 px wide pole, 3x2 cell flag
                Item {
                    visible: fig.modelData.pennant === true
                    Rectangle { x: 20 * fig.spx; y: 6 * fig.spx; width: fig.spx; height: 9 * fig.spx; color: "#8a939d" }
                    Rectangle { x: 21 * fig.spx; y: 6 * fig.spx; width: 3 * fig.spx; height: 3 * fig.spx; color: fig.modelData.ring || "#fff" }
                }

                // the name tag: [chip][text], as the widget's tag with a session chip at its left
                Rectangle {
                    id: tag
                    visible: (fig.modelData.tagMode || "full") !== "none"
                    readonly property bool chipOnly: (fig.modelData.tagMode || "full") === "chip"
                    readonly property bool hasChip: fig.modelData.chip !== undefined && fig.modelData.chip !== ""
                    readonly property int chipW: hasChip ? 12 : 0
                    readonly property int maxW: fig.modelData.kind === "lead" ? Math.min(108, fig.spriteW + 16) : 120
                    height: 14
                    width: chipOnly ? chipW + 4 : Math.min(maxW, chipW + tagText.implicitWidth + 10 + (hasChip ? 1 : 0))
                    radius: 4
                    x: Math.round((fig.spriteW - width) / 2)
                    y: fig.spriteH + 2
                    color: fig.modelData.hover ? "#1d3a52" : "#121417"
                    border.width: fig.modelData.hover ? 1 : 0
                    border.color: "#3daee9"
                    Rectangle {
                        visible: tag.hasChip
                        x: 1
                        y: 1
                        width: 12
                        height: 12
                        radius: 3
                        color: fig.modelData.ring || "#fff"
                        Text {
                            anchors.centerIn: parent
                            text: fig.modelData.chip || ""
                            color: "#121417"
                            font.pixelSize: 9
                            font.weight: Font.Bold
                            textFormat: Text.PlainText
                        }
                    }
                    Text {
                        id: tagText
                        visible: !tag.chipOnly
                        x: tag.chipW + 5 + (tag.hasChip ? 1 : 0)
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, tag.maxW - tag.chipW - 10)
                        text: fig.modelData.tag || ""
                        elide: Text.ElideRight
                        color: "#fcfcfc"
                        font.pixelSize: 11
                        textFormat: Text.PlainText
                        lineHeight: 14
                        lineHeightMode: Text.FixedHeight
                    }
                }
            }
        }
    }

    Timer {
        interval: Cfg.scene.wait || 2500
        running: true
        onTriggered: {
            stage.grabToImage(function (result) {
                if (!result.saveToFile(Cfg.out + "/" + Cfg.name + ".png")) console.warn("capture: could not save");
                Qt.quit();
            });
        }
    }
}
