// The line of an opened session row that splits its tokens: `in 1.2M · out 84k · cache read 9.1M · cache write 310k` (subagents
// included). One plain line in the secondary colour, cut at its end when the row is narrow. It is only there for a session that has
// numbers; the row makes room for it then (SessionRow.usageBlock).
import QtQuick
import "../code/usage.mjs" as Usage
import "../code/theme.mjs" as Theme

Item {
    id: line

    property var entry: null            // code/usage.mjs's entry of the session, null when nothing is known
    readonly property alias label: splitText

    // the height of the timeline's caption line, so that the two read as one block
    implicitHeight: Theme.fonts.caption + Theme.gaps.medium / 2

    Text {
        id: splitText
        objectName: "rowUsage"
        textFormat: Text.PlainText
        width: parent.width
        anchors.verticalCenter: parent.verticalCenter
        text: Usage.splitText(line.entry)
        elide: Text.ElideRight
        color: Theme.colors.textSecondary
        font.pixelSize: Theme.fonts.caption

        Accessible.role: Accessible.StaticText
        Accessible.name: "Tokens: " + splitText.text
    }
}
