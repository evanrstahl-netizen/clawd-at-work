// The popup: a header (the title and the New session, Keep open and Quiet buttons, then a line with the summary and the
// GPU line), the office, the session list, the Recently finished line and the Services section. 852 px wide (820 of scene and
// 16 px margins); the list shows up to six rows and scrolls beyond that. An opened row shows the session's timeline; the
// header's second line says what changed while the popup was closed for long (the Backend's awayText). Colours, sizes and
// gaps come from code/theme.mjs.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import "../code/format.mjs" as Format
import "../code/theme.mjs" as Theme

Item {
    id: popup

    // Backend.qml's instance, and whether the popup is open (set by main.qml)
    property var backend: null
    property bool popupOpen: false
    // "Keep open": main.qml owns the stored setting; the header button only asks for a toggle.
    property bool pinned: false
    signal pinToggled()

    // The session whose row is expanded and whose name tag is highlighted
    property string selectedId: ""

    readonly property int maxRows: 6
    readonly property int rowHeight: Theme.sizes.row
    readonly property int rowSpacing: Theme.gaps.small

    implicitWidth: Theme.sizes.card
    implicitHeight: column.implicitHeight + 2 * Theme.gaps.card
    Layout.minimumWidth: Theme.sizes.card
    Layout.preferredWidth: Theme.sizes.card
    Layout.maximumWidth: Theme.sizes.card
    Layout.minimumHeight: implicitHeight
    Layout.preferredHeight: implicitHeight

    // The New session menu is open
    property bool menuOpen: false
    // The Recently finished list is open (it is closed each time the popup is)
    property bool recentOpen: false

    function select(sid) {
        selectedId = (selectedId === sid) ? "" : sid;
    }

    function toggleMenu() {
        if (menuOpen) {
            menuOpen = false;
            return;
        }
        if (backend) backend.loadProfiles();
        menuOpen = true;
    }

    onPopupOpenChanged: {
        if (!popupOpen) {
            menuOpen = false;
            recentOpen = false;
        }
    }

    Rectangle {
        anchors.fill: parent
        radius: Theme.radii.card
        color: Theme.colors.card
        border.width: 1
        border.color: Theme.colors.cardBorder
    }

    ColumnLayout {
        id: column
        x: Theme.gaps.card
        y: Theme.gaps.card
        width: Theme.sizes.scene
        spacing: Theme.gaps.large

        // The header: the title and the three buttons, then one line for the summary (left, under the title) and the GPU line
        // (right, under the buttons). The summary is the longest text in it (`2 need you · 1 error · 4 working · 3 finished ·
        // 2 idle` is about 330 px) and has the whole left side of its line, so it is never cut. The line is always there, so
        // the popup keeps its height when the GPU line comes and goes.
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Theme.gaps.medium / 2

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.gaps.large

                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: "Claude Code"
                    color: Theme.colors.text
                    font.pixelSize: Theme.fonts.title
                    font.weight: Font.DemiBold
                }
                ActionButton {
                    id: newSessionButton
                    objectName: "newSessionButton"
                    text: "New session ▾"
                    checked: popup.menuOpen
                    onClicked: popup.toggleMenu()
                    Accessible.name: "New session"
                    Accessible.description: "Open a new Claude Code session in a Konsole tab"
                }
                ActionButton {
                    objectName: "pinButton"
                    text: "Keep open"
                    checked: popup.pinned
                    onClicked: popup.pinToggled()
                    QQC2.ToolTip.visible: hovered
                    QQC2.ToolTip.delay: Theme.delays.tooltip
                    QQC2.ToolTip.text: "Keep this popup open when you click elsewhere"
                    Accessible.description: "The popup stays open until you click the panel Clawd again"
                }
                ActionButton {
                    text: "Quiet"
                    checked: popup.backend ? popup.backend.quiet : false
                    onClicked: popup.backend.setQuiet(!popup.backend.quiet)
                    QQC2.ToolTip.visible: hovered
                    QQC2.ToolTip.delay: Theme.delays.tooltip
                    QQC2.ToolTip.text: "Quiet mode: no animation and no GPU readout, for GPU runs"
                    Accessible.description: "Stops the animation; on while a GPU job runs"
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: summaryText.implicitHeight
                spacing: Theme.gaps.large

                Text {
                    id: summaryText
                    objectName: "headerSummary"
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    // for a few seconds after a long absence it says what changed meanwhile (the Backend's awayText)
                    readonly property bool away: popup.backend ? popup.backend.awayText.length > 0 : false
                    text: away ? popup.backend.awayText : Format.summary(popup.backend ? popup.backend.sessions : [])
                    elide: Text.ElideRight
                    color: away ? Theme.colors.text : Theme.colors.textSecondary
                    font.pixelSize: Theme.fonts.secondary
                }
                // the GPU line: one nvidia-smi call every 5 s while the popup is open; none in quiet mode
                Row {
                    id: gpuLine
                    objectName: "gpuRow"
                    visible: popup.backend ? popup.backend.gpuText.length > 0 : false
                    spacing: 6
                    Accessible.role: Accessible.StaticText
                    Accessible.name: "GPU " + (popup.backend ? popup.backend.gpuText : "")
                    Text {
                        textFormat: Text.PlainText
                        text: "GPU"
                        color: Theme.colors.textMuted
                        font.pixelSize: Theme.fonts.caption
                        font.weight: Font.DemiBold
                        anchors.baseline: gpuValue.baseline
                    }
                    Text {
                        id: gpuValue
                        objectName: "gpuLine"
                        textFormat: Text.PlainText
                        text: popup.backend ? popup.backend.gpuText : ""
                        color: Theme.colors.text
                        font.family: "monospace"
                        font.pixelSize: Theme.fonts.caption
                    }
                }
            }
        }

        // the line under the header: why Go to session failed, or that the status cannot be read
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            visible: errorText.text.length > 0
            radius: Theme.radii.control
            color: Theme.colors.errorFill
            border.width: 1
            border.color: Theme.colors.error
            Text {
                id: errorText
                textFormat: Text.PlainText
                anchors.fill: parent
                anchors.leftMargin: Theme.gaps.large
                anchors.rightMargin: Theme.gaps.large
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
                color: Theme.colors.error
                font.pixelSize: Theme.fonts.secondary
                text: !popup.backend ? ""
                    : popup.backend.lastError.length > 0 ? popup.backend.lastError
                    : (popup.backend.polled && !popup.backend.available) ? "Cannot read the session status (clawd-status failed)"
                    : ""
            }
        }

        Office {
            objectName: "office"
            Layout.preferredWidth: Theme.sizes.scene
            Layout.preferredHeight: 400
            sessions: popup.backend ? popup.backend.sessions : []
            popupOpen: popup.popupOpen
            quiet: popup.backend ? popup.backend.quiet : false
            selectedId: popup.selectedId
            onGoRequested: (sid) => {
                popup.selectedId = sid;
                popup.backend.go(sid);
            }
        }

        // the session list
        ListView {
            id: list
            objectName: "sessionList"
            Layout.fillWidth: true
            Layout.preferredHeight: count > popup.maxRows
                ? popup.maxRows * popup.rowHeight + (popup.maxRows - 1) * popup.rowSpacing
                : Math.max(contentHeight, count === 0 ? popup.rowHeight : 0)
            model: popup.backend ? popup.backend.sessionModel : null
            spacing: popup.rowSpacing
            clip: true
            interactive: contentHeight > height
            boundsBehavior: Flickable.StopAtBounds

            QQC2.ScrollBar.vertical: QQC2.ScrollBar {
                policy: list.contentHeight > list.height ? QQC2.ScrollBar.AlwaysOn : QQC2.ScrollBar.AlwaysOff
            }

            delegate: SessionRow {
                id: sessionRow
                width: ListView.view.width
                expanded: popup.selectedId === sessionRow.sid
                historyEntry: popup.backend ? popup.backend.entryOf(sessionRow.sid) : null
                historyNow: popup.backend ? popup.backend.historyNow : 0
                historyFailed: popup.backend ? popup.backend.historyFailed : false
                historyOn: popup.backend ? !popup.backend.historyOff : false
                usage: popup.backend ? popup.backend.usage.entryOf(sessionRow.sid) : null
                usageOn: popup.backend ? popup.backend.usage.shown : false
                onToggled: popup.select(sessionRow.sid)
                onGoClicked: popup.backend.go(sessionRow.sid)
                onCodeClicked: popup.backend.openInCode(sessionRow.cwd)
                onFolderClicked: popup.backend.openFolder(sessionRow.cwd)
            }

            Text {
                textFormat: Text.PlainText
                anchors.fill: parent
                visible: list.count === 0
                verticalAlignment: Text.AlignVCenter
                leftPadding: Theme.gaps.large
                text: "No Claude Code sessions. Start one and Clawd walks in."
                color: Theme.colors.textMuted
                font.pixelSize: Theme.fonts.secondary
            }
        }

        // The tokens of each account, under the session list: its line is there while usage is on and there are sessions (not when
        // usage is switched off), and has the totals once `clawd-status usage` has numbers for an account
        UsageFooter {
            objectName: "usageFooter"
            Layout.fillWidth: true
            // the line is there (empty) from the first frame while usage is on and there are sessions, so the numbers coming move nothing
            reserved: popup.backend ? popup.backend.usage.shown && popup.backend.sessions.length > 0 : false
            segments: popup.backend ? popup.backend.usage.segments : []
        }

        // The sessions that ended in the last 24 h: one line, always there while the history is on (so Services stays where it is
        // as sessions end), a list when opened
        Recent {
            id: recentSection
            objectName: "recent"
            Layout.fillWidth: true
            visible: popup.backend ? !popup.backend.historyOff : false
            model: popup.backend ? popup.backend.endedModel : null
            failed: popup.backend ? popup.backend.historyFailed : false
            expanded: popup.recentOpen
            onToggled: popup.recentOpen = !popup.recentOpen
        }

        // the line above the Services section: there when the section is
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            visible: servicesSection.visible
            color: Theme.colors.cardBorder
        }

        // The services of services.json (their buttons run clawd-service, and an exit 4 shows the ConfirmBar); no section
        // when there are none
        Services {
            id: servicesSection
            objectName: "services"
            Layout.fillWidth: true
            visible: model !== null && model.count > 0
            model: popup.backend ? popup.backend.serviceModel : null
            confirm: popup.backend ? popup.backend.confirm : null
            busyTarget: popup.backend ? popup.backend.serviceBusy : ""
            onActionRequested: (target, action) => popup.backend.serviceAction(action, target)
            onConfirmed: popup.backend.confirmService()
            onCancelled: popup.backend.cancelConfirm()
        }
    }

    // the New session menu, over everything else
    NewSessionMenu {
        id: sessionMenu
        objectName: "newSessionMenu"
        anchors.fill: parent
        z: 10
        open: popup.menuOpen
        anchorItem: newSessionButton
        profiles: popup.backend ? popup.backend.profiles : []
        onPicked: (name) => {
            popup.menuOpen = false;
            popup.backend.newSession(name);
        }
        onCloseRequested: popup.menuOpen = false
    }
}
