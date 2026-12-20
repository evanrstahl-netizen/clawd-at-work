// The "Office style" menu: a card under the header button that lists the office styles (code/styles.mjs), each with a line that says
// what it is, and marks the one in use. Picking one emits picked(id); the popup hands it to the widget's configuration and the
// office is drawn again in that style at once. Like the New session menu it is a plain item over the popup (not a Controls Menu,
// which may open as a window of its own), covers the whole popup while open, and closes on Escape or a click anywhere else.
// Up and Down move between the entries, Enter or Space picks, and the entry in use has the focus when the menu opens.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import "../code/styles.mjs" as Styles
import "../code/theme.mjs" as Theme

Item {
    id: menu

    property bool open: false
    property string current: ""         // the id of the style in use
    property Item anchorItem: null      // the button the card hangs under (right edges line up)
    readonly property var entries: Styles.styleList()

    signal picked(string id)
    signal closeRequested()

    visible: open
    focus: open

    function reposition() {
        if (!anchorItem) return;
        const below = anchorItem.mapToItem(menu, anchorItem.width, anchorItem.height);
        card.x = Math.max(0, Math.min(menu.width - card.width, below.x - card.width));
        card.y = below.y + 4;
    }

    onOpenChanged: {
        if (open) {
            reposition();
            focusTimer.restart();
        }
    }

    Keys.onEscapePressed: menu.closeRequested()

    MouseArea {
        anchors.fill: parent
        onClicked: menu.closeRequested()
    }

    // the entry in use takes the focus (the first one when none is)
    Timer {
        id: focusTimer
        interval: 0
        onTriggered: {
            let at = 0;
            for (let i = 0; i < menu.entries.length; i++) if (menu.entries[i].id === menu.current) at = i;
            if (items.count > 0) items.itemAt(at).forceActiveFocus();
            else menu.forceActiveFocus();
        }
    }

    Rectangle {
        id: card
        objectName: "styleMenuCard"
        width: Theme.sizes.styleMenu
        height: list.implicitHeight + 2 * Theme.gaps.medium
        radius: Theme.radii.panel
        color: Theme.colors.control
        border.width: 1
        border.color: Theme.colors.cardBorder

        Column {
            id: list
            x: Theme.gaps.medium
            y: Theme.gaps.medium
            width: card.width - 2 * Theme.gaps.medium

            Repeater {
                id: items
                model: menu.entries

                delegate: QQC2.AbstractButton {
                    id: entry
                    objectName: "style-" + entry.modelData.id

                    required property var modelData
                    readonly property bool inUse: entry.modelData.id === menu.current

                    width: list.width
                    height: Theme.sizes.row
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    leftPadding: Theme.gaps.large
                    rightPadding: Theme.gaps.large
                    onClicked: menu.picked(entry.modelData.id)
                    Keys.onDownPressed: nextItemInFocusChain(true).forceActiveFocus()
                    Keys.onUpPressed: nextItemInFocusChain(false).forceActiveFocus()
                    Keys.onReturnPressed: entry.clicked()
                    Keys.onEnterPressed: entry.clicked()

                    Accessible.role: Accessible.RadioButton
                    Accessible.name: "Office style: " + entry.modelData.name
                    Accessible.description: entry.modelData.summary
                    Accessible.checked: entry.inUse

                    background: Rectangle {
                        radius: Theme.radii.control
                        color: entry.down ? Theme.colors.controlPressed
                             : (entry.hovered || entry.visualFocus ? Theme.colors.controlHover : "transparent")
                        border.width: entry.visualFocus ? Theme.sizes.focusRing : 0     // inside: the entries touch each other
                        border.color: Theme.colors.accent
                    }
                    contentItem: Row {
                        spacing: Theme.gaps.large
                        // the mark of the style in use: a dot in the accent
                        Item {
                            width: Theme.sizes.dot
                            height: parent.height
                            Rectangle {
                                objectName: "styleInUse"
                                visible: entry.inUse
                                anchors.centerIn: parent
                                width: Theme.sizes.dot
                                height: Theme.sizes.dot
                                radius: Theme.sizes.dot / 2
                                color: Theme.colors.accent
                            }
                        }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            width: entry.availableWidth - Theme.sizes.dot - Theme.gaps.large
                            spacing: Theme.gaps.small
                            Text {
                                textFormat: Text.PlainText
                                width: parent.width
                                text: entry.modelData.name
                                elide: Text.ElideRight
                                color: Theme.colors.text
                                font.pixelSize: Theme.fonts.body
                                font.weight: entry.inUse ? Font.DemiBold : Font.Normal
                            }
                            Text {
                                textFormat: Text.PlainText
                                width: parent.width
                                text: entry.modelData.summary
                                elide: Text.ElideRight
                                color: Theme.colors.textMuted
                                font.pixelSize: Theme.fonts.caption
                            }
                        }
                    }
                }
            }
        }
    }
}
