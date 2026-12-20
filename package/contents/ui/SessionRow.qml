// One session in the list.
// The header shows state dot, project, account label in its colour, the detail (elided), and the state with
// its age. Clicking the header expands the row to the session's timeline (see Timeline.qml: where the history is on) and the
// three actions. The roles come from Backend's model; the timeline's data (`historyEntry` and `historyNow`) is set by the
// popup from the Backend's history.
// Tokens and context: between the detail and the state the header has a context meter (ContextMeter.qml), and the opened row a line
// that splits the tokens (UsageSplit.qml); both come from `usage`, the session's entry of `clawd-status usage`, and are there only with one.
pragma ComponentBehavior: Bound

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

    // The session's chip (its letter on its accent, as in the office) and its agents: [{tag, type, detail, waiting, activity}], in
    // start order. The opened row lists them under the timeline, at most Theme.office.agentLines of them.
    property string letter: ""
    property color accent: Theme.colors.textMuted
    property var agents: []
    readonly property int agentCount: agents.length
    readonly property int agentRows: Math.min(agentCount, Theme.office.agentLines) + (agentCount > Theme.office.agentLines ? 1 : 0)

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

    implicitWidth: Theme.sizes.popupMin
    // the opened row: the timeline (the same height whether or not it has anything to show yet, so the answer arriving
    // does not move the buttons under the pointer), then the actions
    readonly property int timelineBlock: historyOn ? Theme.gaps.small + timeline.implicitHeight + Theme.gaps.medium : 0
    // the line that splits the tokens, under the timeline: there only for a session that has numbers
    readonly property int usageBlock: usage !== null ? usageSplit.implicitHeight + Theme.gaps.small : 0
    // then one line for each agent (and a last one that says how many more), the same height whatever they say; with neither the timeline
    // nor the token line above them they keep a small gap from the header
    readonly property int agentsLead: (historyOn || usage !== null) ? 0 : Theme.gaps.small
    readonly property int agentsBlock: agentRows > 0 ? agentsLead + agentRows * Theme.office.agentLine + Theme.gaps.medium : 0
    implicitHeight: header.height + (expanded ? timelineBlock + usageBlock + agentsBlock + actions.height + Theme.gaps.medium : 0)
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
            + (row.agentCount > 0 ? ", " + row.agentCount + (row.agentCount === 1 ? " agent" : " agents") : "")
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
            RowLayout {
                Layout.alignment: Qt.AlignVCenter
                Layout.fillWidth: false                 // a layout fills by default; this column is the theme's width
                Layout.preferredWidth: Theme.sizes.colProject
                Layout.maximumWidth: Theme.sizes.colProject
                spacing: Theme.gaps.medium - 2
                Text {
                    objectName: "rowProject"
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: row.project
                    elide: Text.ElideRight
                    color: Theme.colors.text
                    font.pixelSize: Theme.fonts.name
                    font.weight: Font.DemiBold
                }
                // the session's chip, as in the office: the letter on the accent
                Rectangle {
                    objectName: "rowChip"
                    visible: row.letter.length > 0
                    Layout.preferredWidth: Theme.sizes.rowChip
                    Layout.preferredHeight: Theme.sizes.rowChip
                    radius: Theme.radii.chip
                    color: row.accent
                    Text {
                        textFormat: Text.PlainText
                        anchors.centerIn: parent
                        text: row.letter
                        color: Theme.colors.tag
                        font.pixelSize: Theme.fonts.rowChip
                        font.weight: Font.Bold
                    }
                }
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
            Text {
                objectName: "rowAgentCount"
                textFormat: Text.PlainText
                visible: row.agentCount > 0
                Layout.alignment: Qt.AlignVCenter
                Layout.preferredWidth: Theme.sizes.colAgents     // its own column, so it is at the same x in every row
                horizontalAlignment: Text.AlignRight
                text: row.agentCount + (row.agentCount === 1 ? " agent" : " agents")
                color: Theme.colors.textMuted
                font.pixelSize: Theme.fonts.caption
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
                Layout.fillWidth: false          // a layout fills by default: the detail takes what is left, not the state column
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

    // The agents, one line each under the timeline: the tag in the session's accent, the type, what it does, and `needs you` when it
    // asks for a permission. All of it is text from a hook payload, drawn as plain text and elided to its column.
    Column {
        id: agentLines
        objectName: "rowAgents"
        visible: row.expanded && row.agentCount > 0
        x: Theme.gaps.large + Theme.sizes.dot + Theme.gaps.large   // under the project name
        y: header.height + row.timelineBlock + row.usageBlock + row.agentsLead
        width: row.width - x - Theme.gaps.large
        Repeater {
            model: row.expanded ? Math.min(row.agentCount, Theme.office.agentLines) : 0
            delegate: RowLayout {
                id: agentLine
                required property int index
                readonly property var agent: row.agents[index]
                objectName: "rowAgent"
                width: agentLines.width
                height: Theme.office.agentLine
                spacing: Theme.gaps.large
                Text {
                    objectName: "agentTag"
                    textFormat: Text.PlainText
                    Layout.preferredWidth: Theme.sizes.colAgentTag
                    text: agentLine.agent.tag
                    color: row.accent
                    font.pixelSize: Theme.fonts.caption
                    font.weight: Font.DemiBold
                }
                Text {
                    objectName: "agentType"
                    textFormat: Text.PlainText
                    Layout.preferredWidth: Theme.sizes.colAgentType
                    text: agentLine.agent.type
                    elide: Text.ElideRight
                    color: Theme.colors.textMuted
                    font.pixelSize: Theme.fonts.caption
                }
                Text {
                    objectName: "agentDetail"
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: agentLine.agent.detail.length > 0 ? agentLine.agent.detail : (agentLine.agent.activity === "brief" ? "Just started" : "")
                    elide: Text.ElideRight
                    color: Theme.colors.textSecondary
                    font.pixelSize: Theme.fonts.caption
                }
                Text {
                    objectName: "agentWaiting"
                    textFormat: Text.PlainText
                    visible: agentLine.agent.waiting
                    text: "needs you"
                    color: Theme.colors.waiting
                    font.pixelSize: Theme.fonts.caption
                    font.weight: Font.DemiBold
                }
            }
        }
        Text {
            objectName: "rowAgentsMore"
            textFormat: Text.PlainText
            visible: row.agentCount > Theme.office.agentLines
            height: Theme.office.agentLine
            verticalAlignment: Text.AlignVCenter
            text: "and " + (row.agentCount - Theme.office.agentLines) + " more"
            color: Theme.colors.textMuted
            font.pixelSize: Theme.fonts.caption
        }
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
        y: header.height + row.timelineBlock + row.usageBlock + row.agentsBlock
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
            objectName: "rowFolderButton"
            text: "Open folder"
            onClicked: row.folderClicked()
        }
    }
}
