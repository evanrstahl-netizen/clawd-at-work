// One session in the list.
// The header shows state dot, project, account label in its colour, the detail (elided), and the state with
// its age. Clicking the header expands the row to the session's timeline (see Timeline.qml: where the history is on) and the
// three actions. The roles come from Backend's model; the timeline's data (`historyEntry` and `historyNow`) is set by the
// popup from the Backend's history.
// Tokens and context: between the detail and the state the header has a context meter (ContextMeter.qml), and the opened row a line
// that splits the tokens (UsageSplit.qml); both come from `usage`, the session's entry of `clawd-status usage`, and are there only with one.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import "../code/format.mjs" as Format
import "../code/theme.mjs" as Theme

Item {
    id: row

    required property string sid
    required property string project
    required property string cwd
    required property string sstate
    required property string detail
    required property bool dim              // the state is inferred or stale (the detail starts with the note)
    required property real ageS
    required property string host
    required property string acctLabel
    required property string acctColor

    property bool expanded: false

    // The history: this session's entry of the last `clawd-status history` (null: none recorded), the document's clock, whether
    // the last poll failed, and whether the history is on at all (off: the row has no timeline, and no room for one).
    property var historyEntry: null
    property double historyNow: 0
    property bool historyFailed: false
    property bool historyOn: true

    // The tokens and the context: this session's entry of the last `clawd-status usage` (code/usage.mjs; null: none known)
    property var usage: null
    property bool usageOn: true         // usage is on: the meters' column is there (empty for a session with no context yet)

    signal toggled()
    signal goClicked()
    signal codeClicked()
    signal folderClicked()

    readonly property color stateTint: Format.stateColor(sstate)

    implicitWidth: Theme.sizes.scene
    // the opened row: the timeline (the same height whether or not it has anything to show yet, so the answer arriving
    // does not move the buttons under the pointer), then the actions
    readonly property int timelineBlock: historyOn ? Theme.gaps.small + timeline.implicitHeight + Theme.gaps.medium : 0
    // the line that splits the tokens, under the timeline: there only for a session that has numbers
    readonly property int usageBlock: usage !== null ? usageSplit.implicitHeight + Theme.gaps.small : 0
    implicitHeight: header.height + (expanded ? timelineBlock + usageBlock + actions.height + Theme.gaps.medium : 0)
    height: implicitHeight

    Rectangle {
        anchors.fill: parent
        radius: Theme.radii.panel
        color: row.expanded ? Theme.colors.rowSelected : (header.hovered ? Theme.colors.rowHover : "transparent")
    }

    QQC2.AbstractButton {
        id: header
        objectName: "rowHeader"
        x: 0
        y: 0
        width: row.width
        height: Theme.sizes.row
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        leftPadding: Theme.gaps.large
        rightPadding: Theme.gaps.large
        onClicked: row.toggled()

        Accessible.role: Accessible.Button
        Accessible.name: row.project + ", " + row.acctLabel + " account, " + Format.stateLabel(row.sstate) + ": " + row.detail
        Accessible.description: row.expanded ? "Hide actions" : "Show actions"

        background: Item {
            Rectangle {
                anchors.fill: parent
                anchors.margins: -Theme.sizes.focusRing
                radius: Theme.radii.panel + Theme.sizes.focusRing
                color: "transparent"
                border.width: Theme.sizes.focusRing
                border.color: Theme.colors.accent
                visible: header.visualFocus
            }
        }

        contentItem: RowLayout {
            spacing: Theme.gaps.large

            Rectangle {
                objectName: "rowDot"
                Layout.alignment: Qt.AlignVCenter
                Layout.preferredWidth: Theme.sizes.dot
                Layout.preferredHeight: Theme.sizes.dot
                radius: Theme.sizes.dot / 2
                color: row.stateTint
            }
            Text {
                objectName: "rowProject"
                textFormat: Text.PlainText
                Layout.alignment: Qt.AlignVCenter
                Layout.preferredWidth: Theme.sizes.colProject
                text: row.project
                elide: Text.ElideRight
                color: Theme.colors.text
                font.pixelSize: Theme.fonts.name
                font.weight: Font.DemiBold
            }
            Text {
                objectName: "rowAccount"
                textFormat: Text.PlainText
                Layout.alignment: Qt.AlignVCenter
                Layout.preferredWidth: Theme.sizes.colAccount
                text: row.acctLabel
                elide: Text.ElideRight
                color: row.acctColor
                font.pixelSize: Theme.fonts.caption
                font.weight: Font.DemiBold
            }
            Text {
                objectName: "rowDetail"
                textFormat: Text.PlainText
                Layout.alignment: Qt.AlignVCenter
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: row.detail
                elide: Text.ElideRight
                color: row.dim ? Theme.colors.textMuted : Theme.colors.textSecondary
                font.pixelSize: Theme.fonts.secondary
            }
            ContextMeter {
                objectName: "rowContext"
                Layout.alignment: Qt.AlignVCenter
                Layout.preferredWidth: Theme.sizes.colContext
                entry: row.usage
                reserved: row.usageOn
            }
            ColumnLayout {
                objectName: "rowState"
                Layout.alignment: Qt.AlignVCenter
                Layout.fillWidth: false     // a layout fills by default: it would take half of what the detail leaves, and the meter would not stay in its column
                Layout.preferredWidth: Theme.sizes.colState
                spacing: Theme.gaps.small
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignRight
                    text: Format.stateLabel(row.sstate)
                    color: row.stateTint
                    font.pixelSize: Theme.fonts.caption
                    font.weight: Font.DemiBold
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignRight
                    text: Format.formatAge(row.ageS)
                    color: Theme.colors.textMuted
                    font.pixelSize: Theme.fonts.caption
                }
            }
        }
    }

    Timeline {
        id: timeline
        objectName: "rowTimeline"
        visible: row.expanded && row.historyOn
        x: Theme.gaps.large
        y: header.height + Theme.gaps.small
        width: row.width - 2 * Theme.gaps.large
        entry: row.expanded ? row.historyEntry : null     // a closed row works out nothing
        now: row.historyNow
        failed: row.historyFailed
    }

    UsageSplit {
        id: usageSplit
        visible: row.expanded && row.usage !== null
        x: Theme.gaps.large
        y: header.height + row.timelineBlock
        width: row.width - 2 * Theme.gaps.large
        entry: row.usage
    }

    Row {
        id: actions
        objectName: "rowActions"
        visible: row.expanded
        x: Theme.gaps.large + Theme.sizes.dot + Theme.gaps.large   // under the project name
        y: header.height + row.timelineBlock + row.usageBlock
        height: Theme.sizes.control
        spacing: Theme.gaps.medium

        ActionButton {
            text: "Go to session"
            primary: true
            onClicked: row.goClicked()
        }
        ActionButton {
            text: "Open in Code"
            onClicked: row.codeClicked()
        }
        ActionButton {
            text: "Open folder"
            onClicked: row.folderClicked()
        }
    }
}
