// The timeline of one session, in its opened row: a thin strip of coloured segments, one for each stretch of one state, as wide
// as the stretch lasted (on whole pixels, none narrower than Theme.sizes.timelineMin, so a short wait is still seen), and under
// it one line of text: `Working 12 m · waiting 1 m · finished 4 m ago`. Hovering a segment names it: `Working 14:02–14:14 ·
// Edit · index.md`. The widths, the texts and the colours are code/history.mjs's; this file only binds them. Nothing moves.
//
// `entry` is the session's entry of the history document (null when none was recorded) and `now` the document's clock, which
// the open segment runs to. The height is the same whatever is shown, so opening a row never changes it when the answer comes.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import "../code/history.mjs" as Hist
import "../code/theme.mjs" as Theme

Item {
    id: timeline

    property var entry: null
    property double now: 0
    property bool failed: false          // the last history poll failed

    readonly property var segments: Hist.cleanSegments(entry ? entry.segments : [], now)
    readonly property var strip: Hist.layoutStrip(segments, track.width, Theme.sizes.timelineMin)
    readonly property string caption: entry ? Hist.timelineText(entry, now)
        : failed ? "The history could not be read"
        : "No history recorded for this session yet"
    readonly property string windowText: Hist.windowLabel(entry)
    // what the pointer is over: the segment's text, "" when it is over none
    readonly property string tipText: {
        const seg = hover.containsMouse ? Hist.segmentAt(timeline.strip, Math.floor(hover.mouseX)) : null;
        return seg ? Hist.segmentTip(seg) : "";
    }

    readonly property int lineHeight: Theme.fonts.caption + Theme.gaps.medium / 2
    implicitHeight: Theme.sizes.timeline + Theme.gaps.medium / 2 + lineHeight

    Accessible.role: Accessible.StaticText
    Accessible.name: "History: " + caption

    // the strip, on its dark track
    Item {
        id: track
        objectName: "timelineTrack"
        width: parent.width
        height: Theme.sizes.timeline

        Rectangle {
            anchors.fill: parent
            color: Theme.colors.scene
            antialiasing: false
        }

        Repeater {
            model: timeline.strip

            delegate: Rectangle {
                id: piece
                required property var modelData
                objectName: "timelineSegment"
                x: modelData.x
                width: modelData.w
                height: Theme.sizes.timeline
                color: Hist.segmentColor(modelData.state)
                antialiasing: false
            }
        }

        MouseArea {
            id: hover
            objectName: "timelineHover"
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.NoButton

            // The text of a segment comes from a hook payload: shown as it is, never as rich text (the attached ToolTip cannot
            // set textFormat, so this is a ToolTip of its own with a plain Text inside, as in the office).
            QQC2.ToolTip {
                id: tip
                objectName: "timelineTip"
                visible: timeline.tipText.length > 0
                delay: Theme.delays.segment
                x: Math.min(Math.max(hover.mouseX - width / 2, 0), hover.width - width)
                y: -height - Theme.gaps.medium / 2
                text: timeline.tipText
                contentItem: Text {
                    objectName: "timelineTipText"
                    textFormat: Text.PlainText
                    text: tip.text
                    font: tip.font
                    color: tip.palette.toolTipText
                    wrapMode: Text.Wrap
                }
            }
        }
    }

    // the line under it, and what the strip covers when that is not the whole life of the session
    Item {
        y: Theme.sizes.timeline + Theme.gaps.medium / 2
        width: parent.width
        height: timeline.lineHeight

        Text {
            id: captionText
            objectName: "timelineCaption"
            textFormat: Text.PlainText
            anchors.left: parent.left
            anchors.right: windowLabel.visible ? windowLabel.left : parent.right
            anchors.rightMargin: windowLabel.visible ? Theme.gaps.medium : 0
            anchors.verticalCenter: parent.verticalCenter
            text: timeline.caption
            elide: Text.ElideRight
            color: timeline.entry ? Theme.colors.textSecondary : Theme.colors.textMuted
            font.pixelSize: Theme.fonts.caption
        }
        Text {
            id: windowLabel
            objectName: "timelineWindow"
            textFormat: Text.PlainText
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            visible: text.length > 0
            text: timeline.windowText
            color: Theme.colors.textMuted
            font.pixelSize: Theme.fonts.caption
        }
    }
}
