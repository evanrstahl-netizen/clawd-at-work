// The line under the session list that adds up each account's tokens: `Tokens  Personal 3.1M · Work 870k`, each in its account's
// colour, with an estimate behind a total only when the user has a price table that covers every session of that account. Hovering
// an account shows the split and what ended in the last 24 h. It is there when `clawd-status usage` has numbers for at least one
// account, and not when usage is switched off or nothing is known; the text of an account comes from accounts.json by way of
// the hook and is shown as plain text.
//
// `segments` is code/usage.mjs's accountSegments: [{key, label, color, text, tip}].
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import "../code/theme.mjs" as Theme

Item {
    id: footer

    property var segments: []

    visible: segments.length > 0
    implicitHeight: row.implicitHeight

    Row {
        id: row
        x: Theme.gaps.large          // at the dot's column of the rows above
        spacing: Theme.gaps.medium

        Text {
            objectName: "usageTitle"
            textFormat: Text.PlainText
            text: "Tokens"
            color: Theme.colors.textMuted
            font.pixelSize: Theme.fonts.caption
            font.weight: Font.DemiBold
            anchors.verticalCenter: parent.verticalCenter
        }

        Repeater {
            model: footer.segments

            delegate: Row {
                id: part
                required property var modelData
                required property int index
                spacing: Theme.gaps.medium
                anchors.verticalCenter: parent.verticalCenter

                Text {
                    objectName: "usageSeparator"
                    textFormat: Text.PlainText
                    visible: part.index > 0
                    text: "·"
                    color: Theme.colors.textMuted
                    font.pixelSize: Theme.fonts.secondary
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    id: label
                    objectName: "usageAccount"
                    textFormat: Text.PlainText
                    text: part.modelData.text
                    color: part.modelData.color
                    font.pixelSize: Theme.fonts.secondary
                    anchors.verticalCenter: parent.verticalCenter

                    Accessible.role: Accessible.StaticText
                    Accessible.name: part.modelData.tip

                    HoverHandler {
                        id: hover
                    }
                    QQC2.ToolTip {
                        id: tip
                        objectName: "usageTip"
                        visible: hover.hovered && part.modelData.tip.length > 0
                        delay: Theme.delays.tooltip
                        text: part.modelData.tip
                        contentItem: Text {
                            textFormat: Text.PlainText
                            text: tip.text
                            font: tip.font
                            color: tip.palette.toolTipText
                            wrapMode: Text.Wrap
                        }
                    }
                }
            }
        }
    }
}
