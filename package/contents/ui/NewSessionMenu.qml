// The "New session" menu: a 320 px card under the header button that
// lists the installed `Claude · ...` Konsole profiles. Picking one emits picked(profile name); the Backend then opens a
// Konsole tab with it. It covers the whole popup while open, so a click anywhere else, or Escape, closes it.
//
// It is drawn as a plain item over the popup, not as a Controls Menu: a Menu may open as its own window, and inside a
// Plasma popup that is not worth the risk.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import "../code/theme.mjs" as Theme

Item {
    id: menu

    property bool open: false
    property var profiles: []           // [{name, label}, ...] from Services.parseProfiles
    property Item anchorItem: null      // the button the card hangs under (right edges line up)

    signal picked(string name)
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

    // The list arrives a moment after the menu opens (the Backend asks clawd-new-session), so when it changes while
    // the menu is open the first entry takes the focus again. With no entry the menu itself holds it, so Escape works.
    onProfilesChanged: {
        if (open) focusTimer.restart();
    }

    Timer {
        id: focusTimer
        interval: 0
        onTriggered: {
            if (entries.count > 0) entries.itemAt(0).forceActiveFocus();
            else menu.forceActiveFocus();
        }
    }

    Rectangle {
        id: card
        objectName: "newSessionCard"
        width: 320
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
                id: entries
                model: menu.profiles

                delegate: QQC2.AbstractButton {
                    id: entry
                    objectName: "profile-" + entry.modelData.label

                    required property var modelData

                    width: list.width
                    height: Theme.sizes.row
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    leftPadding: Theme.gaps.large
                    rightPadding: Theme.gaps.large
                    onClicked: menu.picked(entry.modelData.name)
                    Keys.onDownPressed: nextItemInFocusChain(true).forceActiveFocus()
                    Keys.onUpPressed: nextItemInFocusChain(false).forceActiveFocus()

                    Accessible.role: Accessible.MenuItem
                    Accessible.name: "New session: " + entry.modelData.label

                    background: Rectangle {
                        radius: Theme.radii.control
                        color: entry.down ? Theme.colors.controlPressed
                             : (entry.hovered || entry.visualFocus ? Theme.colors.controlHover : "transparent")
                        border.width: entry.visualFocus ? Theme.sizes.focusRing : 0     // inside: the entries touch each other
                        border.color: Theme.colors.accent
                    }
                    contentItem: Text {
                        textFormat: Text.PlainText
                        text: entry.modelData.label
                        elide: Text.ElideRight
                        color: Theme.colors.text
                        font.pixelSize: Theme.fonts.body
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }

            Text {
                textFormat: Text.PlainText
                visible: menu.profiles.length === 0
                width: list.width
                height: Theme.sizes.row
                leftPadding: Theme.gaps.large
                rightPadding: Theme.gaps.large
                verticalAlignment: Text.AlignVCenter
                text: "No Claude profiles installed"
                elide: Text.ElideRight
                color: Theme.colors.textMuted
                font.pixelSize: Theme.fonts.secondary
            }
        }
    }
}
