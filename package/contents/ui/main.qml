// Clawd panel (local.clawdpanel): the compact Clawd in the panel, the office popup, and the Backend that polls
// `clawd-status sessions`. The panel shows itself (NeedsAttentionStatus) only while a session is waiting for you.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Window
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import "../code/format.mjs" as Format
import "../code/styles.mjs" as Styles

PlasmoidItem {
    id: root

    Backend {
        id: store
        popupOpen: root.expanded
    }

    readonly property string summaryText: Format.summary(store.sessions)

    Plasmoid.status: store.waitingCount > 0 ? PlasmaCore.Types.NeedsAttentionStatus : PlasmaCore.Types.ActiveStatus
    toolTipMainText: "Clawd panel"
    toolTipSubText: summaryText.length > 0 ? summaryText : "No Claude Code sessions"

    // "Keep open" in the popup's header: the popup then stays up when another window takes the focus. The choice
    // is kept in the widget's own configuration, so it survives a restart. Clicking the panel Clawd still closes it.
    // qmllint disable missing-property
    readonly property bool pinned: Plasmoid.configuration.pinned
    function togglePinned() { Plasmoid.configuration.pinned = !pinned; }
    // qmllint enable missing-property
    hideOnWindowDeactivate: !pinned

    // The office style (see code/styles.mjs) is kept in the configuration too. A value the widget does not know (a configuration
    // written by another version) is the default style, so the popup always draws something.
    // qmllint disable missing-property
    readonly property string officeStyle: Styles.styleOf(Plasmoid.configuration.officeStyle).id
    function chooseOfficeStyle(id) { Plasmoid.configuration.officeStyle = Styles.styleOf(id).id; }
    // The room the popup may take: the screen the widget is on, less the panels. Plasma's availableScreenRect says that; where it
    // is not there the screen the popup is on says the same (the popup is not placed at all while it is closed, so these are only
    // read when it opens).
    readonly property rect screenRoom: Plasmoid.availableScreenRect && Plasmoid.availableScreenRect.width > 0
        ? Plasmoid.availableScreenRect : Qt.rect(0, 0, Screen.desktopAvailableWidth, Screen.desktopAvailableHeight)
    // qmllint enable missing-property

    compactRepresentation: CompactClawd {
        backend: store
        expanded: root.expanded
        onActivated: root.expanded = !root.expanded
    }

    fullRepresentation: Popup {
        backend: store
        popupOpen: root.expanded
        pinned: root.pinned
        onPinToggled: root.togglePinned()
        officeStyle: root.officeStyle
        onOfficeStyleChosen: (id) => root.chooseOfficeStyle(id)
        availableWidth: root.screenRoom.width
        availableHeight: root.screenRoom.height
    }
}
