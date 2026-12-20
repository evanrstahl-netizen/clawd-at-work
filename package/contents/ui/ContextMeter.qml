// The context meter of a session row: "62% ctx" in the muted colour (the waiting colour above 80 %, the error colour above 95 %: the
// thresholds are the theme's) over a thin bar that is as full as the context is. With no window known there is only the size
// ("124k ctx"); with no context known (nothing answered yet, or just after a compaction) the column is empty, and still there. Hovering it shows
// the numbers: `Context 124k of 200k (62%) · 1.8M tokens this session · model …`, and an estimate when the user has a price table.
// The texts, the colour and the fill are code/usage.mjs's; this file only binds them.
//
// `entry` is the session's entry of the usage document (code/usage.mjs: entryOf), null when nothing is known. Every text is plain: the
// model name in the tooltip comes from a transcript.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import "../code/usage.mjs" as Usage
import "../code/theme.mjs" as Theme

Item {
    id: meter

    property var entry: null
    // whether the column is there at all (usage is on): then it is there in every row, empty where the context is not known, so that
    // the detail does not move when a context comes or goes
    property bool reserved: true

    readonly property string label: Usage.contextText(entry)
    readonly property var fill: Usage.meterFill(entry)      // 0 to 1, null with no window
    readonly property color tint: Usage.meterColor(entry)
    readonly property string tipText: Usage.tooltip(entry)

    visible: reserved
    implicitWidth: Theme.sizes.colContext
    // the same height with a bar and without one, so the text does not move when the window becomes known
    implicitHeight: text.implicitHeight + Theme.gaps.small + Theme.sizes.meter

    Accessible.role: Accessible.StaticText
    Accessible.name: tipText

    Text {
        id: text
        objectName: "contextText"
        textFormat: Text.PlainText
        width: parent.width
        horizontalAlignment: Text.AlignRight
        text: meter.label
        elide: Text.ElideRight
        color: meter.tint
        font.pixelSize: Theme.fonts.caption
    }

    Rectangle {
        id: track
        objectName: "contextTrack"
        y: text.implicitHeight + Theme.gaps.small
        width: parent.width
        height: Theme.sizes.meter
        radius: Theme.sizes.meter / 2
        color: Theme.colors.cardBorder
        visible: meter.fill !== null

        Rectangle {
            objectName: "contextFill"
            width: Math.round(track.width * (meter.fill === null ? 0 : meter.fill))
            height: parent.height
            radius: parent.radius
            color: meter.tint
        }
    }

    // a pointer handler and not a MouseArea: the row under the meter keeps its hover colour and its clicks
    HoverHandler {
        id: hover
    }

    QQC2.ToolTip {
        id: tip
        objectName: "contextTip"
        visible: hover.hovered && meter.tipText.length > 0
        delay: Theme.delays.tooltip
        text: meter.tipText
        contentItem: Text {
            objectName: "contextTipText"
            textFormat: Text.PlainText
            text: tip.text
            font: tip.font
            color: tip.palette.toolTipText
            wrapMode: Text.Wrap
        }
    }
}
