// The popup: a header (the title and the New session, Office style, Keep open and Quiet buttons, then a line with the summary
// and the GPU line), the office, the session list, the Recently finished line and the Services section. It is as wide as the
// office of the chosen style (code/styles.mjs) plus 16 px margins on each side (852 px for the classic room); the list shows up to
// six rows and scrolls beyond that. An opened row shows the session's timeline and its agents; the header's second line says what
// changed while the popup was closed for long (the Backend's awayText). Colours, sizes and gaps come from code/theme.mjs.
//
// Compact mode (code/compact.mjs): when the popup for the style would not fit the room the screen leaves (`availableWidth` and
// `availableHeight`, set by main.qml from the screen the widget is on), the list shows three rows before it scrolls and the
// Services section folds into one line that opens on a click; if that is still too much the office is drawn at 0.75 of its size,
// and at 0.5 as the last resort.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import "../code/format.mjs" as Format
import "../code/figures.mjs" as Figures
import "../code/styles.mjs" as Styles
import "../code/compact.mjs" as Compact
import "../code/theme.mjs" as Theme

Item {
    id: popup

    // Backend.qml's instance, and whether the popup is open (set by main.qml)
    property var backend: null
    property bool popupOpen: false
    // "Keep open": main.qml owns the stored setting; the header button only asks for a toggle.
    property bool pinned: false
    signal pinToggled()
    // The office style (an id of styles.mjs) set by main.qml from the configuration, and the popup's request for another one.
    property string officeStyle: Styles.DEFAULT_STYLE
    signal officeStyleChosen(string id)
    // The room the screen leaves for the popup (the screen the widget is on, less the panels), set by main.qml; 0 is no limit.
    property real availableWidth: 0
    property real availableHeight: 0
    // For tests and the docs' pictures: place the Clawds while the popup is closed too (see Office.placeClosed)
    property bool placeClosed: false

    // The session whose row is expanded and whose name tag is highlighted
    property string selectedId: ""

    readonly property var style: Styles.styleOf(officeStyle)
    readonly property int rowHeight: Theme.sizes.row
    readonly property int rowSpacing: Theme.gaps.small

    // What compact mode took (see the header): the level, the office's zoom, how many rows the list shows before it scrolls, and
    // whether the Services section is folded (it opens on a click and folds again when the popup closes)
    readonly property var level: Compact.pickLevel(levelSpec, { width: availableWidth, height: availableHeight })
    readonly property bool compact: level.compact
    readonly property real zoom: level.zoom
    readonly property int maxRows: level.rows
    property bool servicesOpen: false
    readonly property bool servicesFolded: level.folded && !servicesOpen && !(backend && backend.confirm)

    // The popup's content is as wide as its office at this zoom, but never narrower than the header and the list need
    // (Theme.sizes.popupMin): a smaller office is centred on a band of that width.
    readonly property int contentWidth: Math.max(officeScene.scaledWidth, Theme.sizes.popupMin)
    implicitWidth: contentWidth + 2 * Theme.gaps.card
    implicitHeight: column.implicitHeight + 2 * Theme.gaps.card
    Layout.minimumWidth: implicitWidth
    Layout.preferredWidth: implicitWidth
    Layout.maximumWidth: implicitWidth
    Layout.minimumHeight: implicitHeight
    Layout.preferredHeight: implicitHeight

    // The list's height for `rows` rows. It is the same whatever the list holds (and the Recently finished line whether or not it is
    // open): the zoom and the rows are chosen from the screen and the style only, so opening a row or a list never changes them.
    function listHeightFor(rows) {
        return rows * rowHeight + (rows - 1) * rowSpacing;
    }

    // The parts of the popup's height, level by level (code/compact.mjs picks the first level that fits the screen): everything that
    // does not change with the level is `chrome`. (The error strip under the header is not in it: it is there for five seconds.)
    readonly property bool hasServices: servicesSection.model !== null && servicesSection.model.count > 0
    readonly property var levelSpec: {
        let items = 3;            // the header, the office and the list
        let chrome = 2 * Theme.gaps.card + headerBlock.implicitHeight;
        if (usageFooter.visible) {   // the tokens line under the list: reserved while usage is on and there are sessions, so it is in the spec then
            items += 1;
            chrome += usageFooter.implicitHeight;
        }
        if (recentSection.visible) {
            items += 1;
            chrome += Theme.sizes.control;
        }
        if (hasServices) {
            items += 2;           // the line above Services, and the section (or its folded line)
            chrome += 1;
        }
        chrome += (items - 1) * Theme.gaps.large;
        return {
            chrome: chrome,
            officeWidth: style.width,
            officeHeight: style.height,
            minWidth: Theme.sizes.popupMin,
            side: 2 * Theme.gaps.card,
            list: { full: listHeightFor(6), compact: listHeightFor(3), tight: listHeightFor(2) },
            services: hasServices ? { full: servicesSection.implicitHeight, folded: Theme.sizes.control } : null,
        };
    }

    // The room the list has when a row is open in compact mode: what the screen leaves less all the rest of the popup (and an
    // open Recently finished list)
    readonly property real listRoom: availableHeight > 0
        ? availableHeight - Compact.FRAME_MARGIN - (level.height - (level.rows === 2 ? levelSpec.list.tight : levelSpec.list.compact))
          - (recentSection.listShown ? recentSection.implicitHeight - Theme.sizes.control : 0)
        : 100000

    // The New session menu is open, or the Office style menu
    property bool menuOpen: false
    property bool styleMenuOpen: false
    // The Recently finished list is open (it is closed each time the popup is)
    property bool recentOpen: false

    function select(sid) {
        selectedId = (selectedId === sid) ? "" : sid;
    }

    // An opened row scrolls into view with its buttons: in compact mode the list is short, and a row far down would open below it.
    function revealSelected() {
        if (selectedId === "" || !backend) return;
        const rows = backend.sessions || [];
        for (let i = 0; i < rows.length; i++) {
            if (rows[i].session_id === selectedId) {
                // a row that is taller than the list shows its end (the buttons are what is wanted); one that fits, all of it. The view
                // is moved only when it has to be: positionViewAtIndex stops the flick animation each time, even with nothing to move.
                const item = list.itemAtIndex(i);
                if (!item) return;
                let y = list.contentY;
                if (item.height > list.height || item.y + item.height > y + list.height) y = item.y + item.height - list.height;
                else if (item.y < y) y = item.y;
                y = Math.max(0, Math.min(y, list.contentHeight - list.height));
                if (y !== list.contentY) list.contentY = y;
                return;
            }
        }
    }
    // the view follows the opened row only for a moment after it opens (the row grows as its parts arrive); after that the user's scrolling
    // is theirs: ListView changes its contentHeight as it makes delegates while one scrolls, and that must not pull the view back
    property double revealUntil: 0
    onSelectedIdChanged: {
        revealUntil = Date.now() + 600;
        Qt.callLater(revealSelected);
    }

    function toggleMenu() {
        if (menuOpen) {
            menuOpen = false;
            return;
        }
        if (backend) backend.loadProfiles();
        styleMenuOpen = false;
        menuOpen = true;
    }

    function toggleStyleMenu() {
        menuOpen = false;
        styleMenuOpen = !styleMenuOpen;
    }

    // The Office style menu closes (a choice, Escape or a click outside): the keyboard focus goes back to its button
    function closeStyleMenu() {
        styleMenuOpen = false;
        styleButton.forceActiveFocus();
    }

    onPopupOpenChanged: {
        if (!popupOpen) {
            menuOpen = false;
            styleMenuOpen = false;
            recentOpen = false;
            servicesOpen = false;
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
        width: popup.contentWidth
        spacing: Theme.gaps.large

        // The header: the title and the three buttons, then one line for the summary (left, under the title) and the GPU line
        // (right, under the buttons). The summary is the longest text in it (`2 need you · 1 error · 4 working · 3 finished ·
        // 2 idle` is about 330 px) and has the whole left side of its line, so it is never cut. The line is always there, so
        // the popup keeps its height when the GPU line comes and goes.
        ColumnLayout {
            id: headerBlock
            Layout.fillWidth: true
            spacing: Theme.gaps.medium / 2

            RowLayout {
                Layout.fillWidth: true
                spacing: Theme.gaps.large

                Text {
                    objectName: "headerTitle"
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
                    id: styleButton
                    objectName: "styleButton"
                    text: "Office style ▾"
                    checked: popup.styleMenuOpen
                    onClicked: popup.toggleStyleMenu()
                    Accessible.name: "Office style"
                    Accessible.description: "Choose how the office is drawn: " + popup.style.name + " now"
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
            id: errorStrip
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

        // The office, centred on a band of the scene's colour when it is narrower than the popup (compact mode at 0.75 or 0.5)
        Item {
            id: officeBand
            objectName: "officeBand"
            Layout.preferredWidth: popup.contentWidth
            Layout.preferredHeight: officeScene.scaledHeight
            readonly property bool narrower: officeScene.scaledWidth < popup.contentWidth
            Rectangle {
                anchors.fill: parent
                visible: officeBand.narrower
                radius: Theme.radii.panel
                color: Theme.colors.scene
            }
            Office {
                id: officeScene
                objectName: "office"
                x: Math.round((officeBand.width - scaledWidth) / 2)
                styleId: popup.officeStyle
                zoom: popup.zoom
                cornerColor: officeBand.narrower ? Theme.colors.scene : Theme.colors.card
                placeClosed: popup.placeClosed
                sessions: popup.backend ? popup.backend.sessions : []
                popupOpen: popup.popupOpen
                quiet: popup.backend ? popup.backend.quiet : false
                selectedId: popup.selectedId
                onGoRequested: (sid) => {
                    popup.selectedId = sid;
                    popup.backend.go(sid);
                }
            }
        }

        // the session list
        ListView {
            id: list
            objectName: "sessionList"
            Layout.fillWidth: true
            // (in compact mode a row that is open may take what room the screen has left, so that its buttons show; the list scrolls)
            Layout.preferredHeight: popup.compact && popup.selectedId !== ""
                ? Math.min(contentHeight, Math.max(popup.maxRows * popup.rowHeight + (popup.maxRows - 1) * popup.rowSpacing, popup.listRoom))
                : count > popup.maxRows
                ? popup.maxRows * popup.rowHeight + (popup.maxRows - 1) * popup.rowSpacing
                : Math.max(contentHeight, count === 0 ? popup.rowHeight : 0)
            model: popup.backend ? popup.backend.sessionModel : null
            spacing: popup.rowSpacing
            clip: true
            interactive: contentHeight > height
            boundsBehavior: Flickable.StopAtBounds
            // (the list got its room after the row opened, or the row grew: the view follows)
            onHeightChanged: if (popup.selectedId !== "" && Date.now() < popup.revealUntil) Qt.callLater(popup.revealSelected)
            // (the row opens a moment after it is selected, and its height grows then)
            onContentHeightChanged: if (popup.selectedId !== "" && Date.now() < popup.revealUntil) Qt.callLater(popup.revealSelected)

            QQC2.ScrollBar.vertical: QQC2.ScrollBar {
                policy: list.contentHeight > list.height ? QQC2.ScrollBar.AlwaysOn : QQC2.ScrollBar.AlwaysOff
            }

            delegate: SessionRow {
                id: sessionRow
                // with the scroll bar showing the rows end a theme gap before it: the state column does not run under it
                width: ListView.view.width - (list.contentHeight > list.height ? 2 * Theme.gaps.small : 0)
                expanded: popup.selectedId === sessionRow.sid
                historyEntry: popup.backend ? popup.backend.entryOf(sessionRow.sid) : null
                historyNow: popup.backend ? popup.backend.historyNow : 0
                historyFailed: popup.backend ? popup.backend.historyFailed : false
                historyOn: popup.backend ? !popup.backend.historyOff : false
                letter: Figures.chipOf({ session_id: sessionRow.sid }, officeScene.book).letter
                accent: Figures.chipOf({ session_id: sessionRow.sid }, officeScene.book).accent
                agents: officeScene.agentLists[sessionRow.sid] || []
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
            id: usageFooter
            objectName: "usageFooter"
            Layout.fillWidth: true
            // the line is there (empty) from the first frame while usage is on and there are sessions, so the numbers coming move nothing
            reserved: popup.backend ? popup.backend.usage.shown : false   // (not only with sessions: the level the popup is in must not change when the first one appears)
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
            maxRows: popup.compact ? 2 : Theme.sizes.recentRows
            onToggled: popup.recentOpen = !popup.recentOpen
        }

        // the line above the Services section: there when the section is (or its folded line)
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            visible: popup.hasServices
            color: Theme.colors.cardBorder
        }

        // compact mode folds the Services section into this line: how many run and how many are stopped, and a click opens it
        QQC2.AbstractButton {
            id: servicesFold
            objectName: "servicesFold"
            Layout.fillWidth: true
            Layout.preferredHeight: Theme.sizes.control
            visible: popup.hasServices && popup.servicesFolded
            hoverEnabled: true
            focusPolicy: Qt.StrongFocus
            leftPadding: Theme.gaps.large
            rightPadding: Theme.gaps.large
            onClicked: popup.servicesOpen = true
            Accessible.role: Accessible.Button
            Accessible.name: "Services: " + summary.text
            Accessible.description: "Show the services"
            readonly property int running: {
                let n = 0;
                const m = servicesSection.model;
                for (let i = 0; m && i < m.count; i++) if (m.get(i).svcDot === String(Theme.colors.done)) n += 1;
                return n;
            }
            background: Rectangle {
                radius: Theme.radii.control
                color: servicesFold.hovered ? Theme.colors.rowHover : "transparent"
                border.width: servicesFold.visualFocus ? Theme.sizes.focusRing : 0
                border.color: Theme.colors.accent
            }
            contentItem: Row {
                spacing: Theme.gaps.large
                Text {
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    text: "▸ Services"
                    font.capitalization: Font.AllUppercase
                    font.letterSpacing: 0.72
                    font.pixelSize: Theme.fonts.caption
                    font.weight: Font.DemiBold
                    color: Theme.colors.textMuted
                }
                Text {
                    id: summary
                    objectName: "servicesSummary"
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    text: Compact.servicesSummary(servicesFold.running, (servicesSection.model ? servicesSection.model.count : 0) - servicesFold.running)
                    color: Theme.colors.textSecondary
                    font.pixelSize: Theme.fonts.secondary
                }
            }
        }

        // The services of services.json (their buttons run clawd-service, and an exit 4 shows the ConfirmBar); no section
        // when there are none
        Services {
            id: servicesSection
            objectName: "services"
            Layout.fillWidth: true
            visible: popup.hasServices && !popup.servicesFolded
            model: popup.backend ? popup.backend.serviceModel : null
            confirm: popup.backend ? popup.backend.confirm : null
            busyTarget: popup.backend ? popup.backend.serviceBusy : ""
            onActionRequested: (target, action) => popup.backend.serviceAction(action, target)
            onConfirmed: popup.backend.confirmService()
            onCancelled: popup.backend.cancelConfirm()
        }
    }

    // the Office style menu, over everything else
    StyleMenu {
        id: styleMenu
        objectName: "styleMenu"
        anchors.fill: parent
        z: 10
        open: popup.styleMenuOpen
        current: popup.officeStyle
        anchorItem: styleButton
        onPicked: (id) => {
            popup.closeStyleMenu();
            popup.officeStyleChosen(id);
        }
        onCloseRequested: popup.closeStyleMenu()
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
