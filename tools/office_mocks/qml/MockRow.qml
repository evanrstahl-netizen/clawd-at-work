// A session row for the popup mock: SessionRow.qml's header (state dot, project, account label, detail, state and age) with the
// session's chip in front of the project name, and, when open, the three buttons followed by one indented line per subagent
// (`a1 · explore · Read · README.md`). Spike code: this is what the real SessionRow would grow.
import QtQuick
import QtQuick.Layouts
import "../pkg/contents/code/format.mjs" as Format
import "../pkg/contents/code/theme.mjs" as Theme
import "../pkg/contents/ui"

Item {
    id: row
    property var d: ({})                  // the session: project, account, color, state, detail, age, letter, accent, subs, open
    readonly property bool expanded: d.open === true
    readonly property int subCount: d.subs ? d.subs.length : 0
    readonly property int subH: 28

    width: Theme.sizes.scene
    implicitHeight: 44 + (expanded ? 32 + Theme.gaps.medium + subCount * subH + (subCount > 0 ? Theme.gaps.medium : 0) : 0)
    height: implicitHeight

    Rectangle {
        anchors.fill: parent
        radius: Theme.radii.panel
        color: row.expanded ? Theme.colors.rowSelected : "transparent"
    }

    RowLayout {
        id: head
        x: Theme.gaps.large
        width: row.width - 2 * Theme.gaps.large
        height: 44
        spacing: Theme.gaps.large
        Rectangle {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: Theme.sizes.dot
            Layout.preferredHeight: Theme.sizes.dot
            radius: Theme.sizes.dot / 2
            color: Format.stateColor(row.d.state)
        }
        // the session's chip (the same letter and colour as on its Clawds)
        Rectangle {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 18
            Layout.preferredHeight: 18
            radius: 4
            color: row.d.accent
            Text {
                anchors.centerIn: parent
                text: row.d.letter
                color: "#121417"
                font.pixelSize: 12
                font.weight: Font.Bold
                textFormat: Text.PlainText
            }
        }
        Text {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 132
            text: row.d.project
            elide: Text.ElideRight
            color: Theme.colors.text
            font.pixelSize: Theme.fonts.name
            font.weight: Font.DemiBold
            textFormat: Text.PlainText
        }
        Text {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 70
            text: row.d.account
            color: row.d.color
            font.pixelSize: Theme.fonts.caption
            font.weight: Font.DemiBold
            textFormat: Text.PlainText
        }
        Text {
            Layout.alignment: Qt.AlignVCenter
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            text: row.d.detail
            elide: Text.ElideRight
            color: Theme.colors.textSecondary
            font.pixelSize: Theme.fonts.secondary
            textFormat: Text.PlainText
        }
        // new: how many subagents the session has, and how many of them are at work
        Rectangle {
            visible: row.subCount > 0
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: subText.implicitWidth + 14
            Layout.preferredHeight: 20
            radius: 10
            color: "#2d3136"
            border.width: 1
            border.color: Theme.colors.cardBorder
            Text {
                id: subText
                anchors.centerIn: parent
                text: row.subCount + (row.subCount === 1 ? " subagent" : " subagents") + (row.expanded ? " ▴" : " ▾")
                color: Theme.colors.textSecondary
                font.pixelSize: Theme.fonts.caption
                textFormat: Text.PlainText
            }
        }
        ColumnLayout {
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 72
            spacing: Theme.gaps.small
            Text {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignRight
                text: Format.stateLabel(row.d.state)
                color: Format.stateColor(row.d.state)
                font.pixelSize: Theme.fonts.caption
                font.weight: Font.DemiBold
                textFormat: Text.PlainText
            }
            Text {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignRight
                text: Format.formatAge(row.d.age)
                color: Theme.colors.textMuted
                font.pixelSize: Theme.fonts.caption
                textFormat: Text.PlainText
            }
        }
    }

    Row {
        visible: row.expanded
        x: Theme.gaps.large + Theme.sizes.dot + Theme.gaps.large
        y: 44
        spacing: Theme.gaps.medium
        ActionButton { text: "Go to session"; primary: true }
        ActionButton { text: "Open in Code" }
        ActionButton { text: "Open folder" }
    }

    // the subagent lines, indented under the project name
    Column {
        visible: row.expanded
        x: Theme.gaps.large + Theme.sizes.dot + Theme.gaps.large
        y: 44 + 32 + Theme.gaps.medium
        width: row.width - x - Theme.gaps.large
        Repeater {
            model: row.expanded && row.d.subs ? row.d.subs : []
            delegate: Item {
                id: sub
                required property var modelData
                width: parent.width
                height: row.subH
                RowLayout {
                    anchors.fill: parent
                    spacing: Theme.gaps.large
                    Rectangle {
                        Layout.alignment: Qt.AlignVCenter
                        Layout.preferredWidth: 8
                        Layout.preferredHeight: 8
                        radius: 4
                        color: Format.stateColor(sub.modelData.state)
                    }
                    Rectangle {
                        Layout.alignment: Qt.AlignVCenter
                        Layout.preferredWidth: 16
                        Layout.preferredHeight: 16
                        radius: 4
                        color: row.d.accent
                        Text {
                            anchors.centerIn: parent
                            text: row.d.letter
                            color: "#121417"
                            font.pixelSize: 11
                            font.weight: Font.Bold
                            textFormat: Text.PlainText
                        }
                    }
                    Text {
                        Layout.alignment: Qt.AlignVCenter
                        Layout.preferredWidth: 28
                        text: sub.modelData.tag
                        color: Theme.colors.text
                        font.pixelSize: Theme.fonts.secondary
                        font.weight: Font.DemiBold
                        textFormat: Text.PlainText
                    }
                    Text {
                        Layout.alignment: Qt.AlignVCenter
                        Layout.preferredWidth: 62
                        text: sub.modelData.type
                        color: Theme.colors.textMuted
                        font.pixelSize: Theme.fonts.caption
                        textFormat: Text.PlainText
                    }
                    Text {
                        Layout.alignment: Qt.AlignVCenter
                        Layout.fillWidth: true
                        text: sub.modelData.detail
                        elide: Text.ElideRight
                        color: Theme.colors.textSecondary
                        font.pixelSize: Theme.fonts.secondary
                        textFormat: Text.PlainText
                    }
                    Text {
                        Layout.alignment: Qt.AlignVCenter
                        Layout.preferredWidth: 150
                        horizontalAlignment: Text.AlignRight
                        text: sub.modelData.place
                        color: Theme.colors.textMuted
                        font.pixelSize: Theme.fonts.caption
                        textFormat: Text.PlainText
                    }
                    Text {
                        Layout.alignment: Qt.AlignVCenter
                        Layout.preferredWidth: 72
                        horizontalAlignment: Text.AlignRight
                        text: Format.formatAge(sub.modelData.age)
                        color: Theme.colors.textMuted
                        font.pixelSize: Theme.fonts.caption
                        textFormat: Text.PlainText
                    }
                }
            }
        }
    }
}
