// The popup's "Recently finished" section: one line that says how many sessions ended in the last 24 hours (`3 sessions ended
// in the last 24 h`), and, when you open it, one row for each: project, account in its colour, how it ended, when, and how
// long it lasted. The line is always the same height and is there whenever the history is on, so the Services section under it
// stays where it is as sessions end; only opening the list makes the popup taller, and the list scrolls past `maxRows` rows.
//
// `model` is the Backend's endedModel (roles key, project, acctLabel, acctColor, stateText, stateColor, endedText, totalText,
// tip); the rows share their columns with the session list above (the dot, the project, the account). It is closed until
// asked, so a popup that opens shows one line.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import "../code/history.mjs" as Hist
import "../code/theme.mjs" as Theme

ColumnLayout {
    id: recent

    property var model: null
    property bool expanded: false
    property bool failed: false          // the last history poll failed and there is nothing known to show
    // how many rows show before the list scrolls: the theme's, or fewer when the popup is compact (the popup sets it)
    property int maxRows: Theme.sizes.recentRows
    readonly property int count: model ? model.count : 0
    readonly property bool openable: count > 0
    readonly property bool listShown: expanded && openable

    signal toggled()

    spacing: Theme.gaps.small

    QQC2.AbstractButton {
        id: head
        objectName: "recentToggle"
        Layout.fillWidth: true
        Layout.preferredHeight: Theme.sizes.control
        hoverEnabled: true
        enabled: recent.openable             // nothing to open: no button to press or to tab to
        focusPolicy: Qt.StrongFocus
        leftPadding: Theme.gaps.large
        rightPadding: Theme.gaps.large
        onClicked: recent.toggled()

        Accessible.role: Accessible.Button
        Accessible.name: summary.text
        Accessible.description: recent.openable ? (recent.expanded ? "Hide the list" : "Show the list") : ""

        background: Item {
            Rectangle {
                anchors.fill: parent
                radius: Theme.radii.panel
                color: head.hovered ? Theme.colors.rowHover : "transparent"
            }
            Rectangle {
                anchors.fill: parent
                anchors.margins: -Theme.sizes.focusRing
                radius: Theme.radii.panel + Theme.sizes.focusRing
                color: "transparent"
                border.width: Theme.sizes.focusRing
                border.color: Theme.colors.accent
                visible: head.visualFocus
            }
        }

        contentItem: RowLayout {
            spacing: Theme.gaps.medium

            Text {
                objectName: "recentChevron"
                textFormat: Text.PlainText
                Layout.alignment: Qt.AlignVCenter
                Layout.preferredWidth: Theme.sizes.dot
                visible: recent.openable
                text: recent.expanded ? "▾" : "▸"
                color: Theme.colors.textMuted
                font.pixelSize: Theme.fonts.caption
            }
            Text {
                id: summary
                objectName: "recentSummary"
                textFormat: Text.PlainText
                Layout.alignment: Qt.AlignVCenter
                Layout.fillWidth: true
                text: recent.failed && recent.count === 0 ? "The history could not be read" : Hist.recentSummary(recent.count)
                elide: Text.ElideRight
                color: recent.openable ? Theme.colors.textSecondary : Theme.colors.textMuted
                font.pixelSize: Theme.fonts.secondary
            }
        }
    }

    ListView {
        id: list
        objectName: "recentList"
        Layout.fillWidth: true
        Layout.preferredHeight: visible
            ? Math.min(count, recent.maxRows) * Theme.sizes.recentRow + (Math.min(count, recent.maxRows) - 1) * Theme.gaps.small
            : 0
        visible: recent.listShown
        model: recent.model
        spacing: Theme.gaps.small
        clip: true
        interactive: contentHeight > height
        boundsBehavior: Flickable.StopAtBounds

        QQC2.ScrollBar.vertical: QQC2.ScrollBar {
            policy: list.contentHeight > list.height ? QQC2.ScrollBar.AlwaysOn : QQC2.ScrollBar.AlwaysOff
        }

        delegate: Item {
            id: line
            objectName: "recentRow"

            required property string key
            required property string project
            required property string acctLabel
            required property string acctColor
            required property string stateText
            required property string stateColor
            required property string endedText
            required property string totalText
            required property string tip

            width: ListView.view.width
            height: Theme.sizes.recentRow

            Rectangle {
                anchors.fill: parent
                radius: Theme.radii.panel
                color: rowHover.containsMouse ? Theme.colors.rowHover : "transparent"
            }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: Theme.gaps.large
                anchors.rightMargin: Theme.gaps.large
                spacing: Theme.gaps.large

                Rectangle {
                    objectName: "recentDot"
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: Theme.sizes.dot
                    Layout.preferredHeight: Theme.sizes.dot
                    radius: Theme.sizes.dot / 2
                    color: line.stateColor
                }
                Text {
                    objectName: "recentProject"
                    textFormat: Text.PlainText
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: Theme.sizes.colProject
                    text: line.project
                    elide: Text.ElideRight
                    color: Theme.colors.text
                    font.pixelSize: Theme.fonts.name
                    font.weight: Font.DemiBold
                }
                Text {
                    objectName: "recentAccount"
                    textFormat: Text.PlainText
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: Theme.sizes.colAccount
                    text: line.acctLabel
                    elide: Text.ElideRight
                    color: line.acctColor
                    font.pixelSize: Theme.fonts.caption
                    font.weight: Font.DemiBold
                }
                Text {
                    objectName: "recentState"
                    textFormat: Text.PlainText
                    Layout.alignment: Qt.AlignVCenter
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: line.stateText
                    elide: Text.ElideRight
                    color: line.stateColor
                    font.pixelSize: Theme.fonts.secondary
                    font.weight: Font.DemiBold
                }
                Text {
                    objectName: "recentTotal"
                    textFormat: Text.PlainText
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: Theme.sizes.colTotal
                    horizontalAlignment: Text.AlignRight
                    text: line.totalText
                    elide: Text.ElideRight
                    color: Theme.colors.textSecondary
                    font.pixelSize: Theme.fonts.caption
                }
                Text {
                    objectName: "recentEnded"
                    textFormat: Text.PlainText
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: Theme.sizes.colEnded
                    horizontalAlignment: Text.AlignRight
                    text: line.endedText
                    elide: Text.ElideRight
                    color: Theme.colors.textMuted
                    font.pixelSize: Theme.fonts.caption
                }
            }

            MouseArea {
                id: rowHover
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.NoButton

                // plain text, like every other text that comes from a session (see Office.qml)
                QQC2.ToolTip {
                    id: rowTip
                    objectName: "recentTip"
                    visible: rowHover.containsMouse && line.tip.length > 0
                    delay: Theme.delays.tooltip
                    text: line.tip
                    contentItem: Text {
                        textFormat: Text.PlainText
                        text: rowTip.text
                        font: rowTip.font
                        color: rowTip.palette.toolTipText
                        wrapMode: Text.Wrap
                    }
                }
            }

            Accessible.role: Accessible.ListItem
            Accessible.name: line.project + ", " + line.acctLabel + " account, " + line.stateText + ", " + line.endedText + ", " + line.totalText
        }
    }
}
