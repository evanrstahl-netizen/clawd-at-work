// The popup's Services section: one row per service that services.json lists (at most eight), each with a state dot, its
// name, its status line and its buttons, and under them the ConfirmBar when a button needs a second click. `model` is the
// Backend's serviceModel, a ListModel with a row per service and the roles sid, svcName, svcStatus, svcDot, openLabel,
// toggleLabel and toggleAction (an empty label: no such button). It is updated in place by id, so a poll that changes a
// text keeps the row's items, the keyboard focus and the hover where they are. The section is not shown at all (and takes no
// room, not even the confirmation bar's) when there is no row.
//
// A row has two button slots, always in the same places: Open on the left, Start or Stop on the right. The ConfirmBar has a
// slot of its own that keeps its height whether the bar is shown or not, so showing it moves nothing.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../code/theme.mjs" as Theme

ColumnLayout {
    id: section

    property var model: null
    property var confirm: null              // {action, target, text, confirmLabel} or null
    property string busyTarget: ""          // the service whose command is running ("" = none)

    signal actionRequested(string target, string action)
    signal confirmed()
    signal cancelled()

    spacing: Theme.gaps.small

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        Layout.leftMargin: Theme.gaps.large
        Layout.bottomMargin: Theme.gaps.medium / 2
        text: "Services"
        font.capitalization: Font.AllUppercase
        font.letterSpacing: 0.72
        font.pixelSize: Theme.fonts.caption
        font.weight: Font.DemiBold
        color: Theme.colors.textMuted
        Accessible.role: Accessible.Heading
    }

    Repeater {
        model: section.model

        delegate: Item {
            id: line
            objectName: "serviceRow"

            required property string sid
            required property string svcName
            required property string svcStatus
            required property string svcDot
            required property string openLabel
            required property string toggleLabel
            required property string toggleAction

            Layout.fillWidth: true
            Layout.preferredHeight: Theme.sizes.row

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: Theme.gaps.large
                anchors.rightMargin: Theme.gaps.large
                spacing: Theme.gaps.large

                Rectangle {
                    objectName: "serviceDot"
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: Theme.sizes.dot
                    Layout.preferredHeight: Theme.sizes.dot
                    radius: Theme.sizes.dot / 2
                    color: line.svcDot
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignVCenter
                    spacing: Theme.gaps.small
                    Text {
                        objectName: "serviceName"
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: line.svcName
                        elide: Text.ElideRight
                        color: Theme.colors.text
                        font.pixelSize: Theme.fonts.name
                        font.weight: Font.DemiBold
                    }
                    Text {
                        objectName: "serviceStatus"
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: line.svcStatus
                        elide: Text.ElideRight
                        color: Theme.colors.textSecondary
                        font.pixelSize: Theme.fonts.secondary
                    }
                }
                ActionButton {
                    id: openSlot
                    objectName: "open-" + line.sid
                    visible: line.openLabel !== ""
                    text: line.openLabel
                    enabled: section.busyTarget === ""
                    Accessible.name: text + " " + line.svcName
                    onClicked: section.actionRequested(line.sid, "open")
                }
                ActionButton {
                    id: toggleSlot
                    objectName: "toggle-" + line.sid
                    visible: line.toggleLabel !== ""
                    text: line.toggleLabel
                    enabled: section.busyTarget === ""
                    Accessible.name: text + " " + line.svcName
                    onClicked: section.actionRequested(line.sid, line.toggleAction)
                }
            }
        }
    }

    // The bar's place is always there, shown or not: the popup is anchored at the bottom of the panel, so a bar that
    // appeared at the bottom and grew the popup would push every row up by its height, and the next click would land on
    // another service's button (a double-click on one service's Stop would hit the next one's Start).
    Item {
        id: barSlot
        objectName: "confirmBarSlot"
        Layout.fillWidth: true
        Layout.topMargin: Theme.gaps.medium
        Layout.preferredHeight: bar.implicitHeight

        ConfirmBar {
            id: bar
            objectName: "confirmBar"
            anchors.fill: parent
            visible: section.confirm !== null
            text: section.confirm ? section.confirm.text : ""
            confirmText: section.confirm ? section.confirm.confirmLabel : "Stop"
            busy: section.busyTarget !== ""
            onConfirmed: section.confirmed()
            onCancelled: section.cancelled()
        }
    }
}
