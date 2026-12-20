// Clawd panel (local.clawdpanel): the compact Clawd in the panel, the office popup, and the Backend that polls
// `clawd-status sessions`. The panel shows itself (NeedsAttentionStatus) only while a session is waiting for you.
pragma ComponentBehavior: Bound

import QtQuick
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import "../code/format.mjs" as Format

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
    }
}
