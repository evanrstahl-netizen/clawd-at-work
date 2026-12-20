// The office: one scene of an office style (code/styles.mjs) with a Clawd for every session and for every subagent.
//
// Layers, bottom to top: the room (the style's picture), the sky and skyline painted over each window's frame (the rectangles
// of skyparts.js, coloured by sky() for the local time), the windows' mullions, the station labels, and the Clawds. A lead
// stands for its session, a subagent (smaller) for one of its agents; each has a floor ring and a chip in its name tag in the
// accent of its session, and wears the scarf of its account. Placement and the sky are office.mjs's, the figures are
// figures.mjs's; this file only binds them.
//
// Animation budget: nothing here moves or ticks while the popup is closed or quiet mode is on.
// `running` is that condition; the Clawds' walks (Behavior on x and y) are enabled only while it is true, so a
// session that changes station while the popup is closed is simply there when it opens. A subagent that has finished walks
// to the door and is then taken out of the scene (at once when not `running`).
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import "../code/office.mjs" as OfficeLogic
import "../code/figures.mjs" as Figures
import "../code/styles.mjs" as Styles
import "../code/skyparts.js" as SkyParts
import "../code/format.mjs" as Format
import "../code/theme.mjs" as Theme

Item {
    id: office

    // The backend's session array (most urgent first), and the popup's state. `book` is the office's memory between polls: the
    // letter of each session and the number of each subagent (figures.mjs); the session list reads it too.
    property var sessions: []
    property var book: Figures.emptyBook()
    property string styleId: Styles.DEFAULT_STYLE
    readonly property var style: Styles.styleOf(styleId)
    property bool popupOpen: false
    property bool quiet: false
    property string selectedId: ""
    readonly property bool running: popupOpen && !quiet

    signal goRequested(string sessionId)

    // How much smaller than its own size the office is drawn (see `world`); the item is that size.
    property real zoom: 1
    readonly property int scaledWidth: Math.round(style.width * zoom)
    readonly property int scaledHeight: Math.round(style.height * zoom)
    width: scaledWidth
    height: scaledHeight
    clip: true

    // sky(): the windows' colours for the local time, refreshed once a minute while the popup is open.
    property var skyNow: OfficeLogic.sky(new Date())
    // session_id -> the session record, and figure key -> the agent record, for tooltips and accessible names
    property var byId: ({})
    property var agentsByKey: ({})
    // session_id -> its agents ([{tag, type, detail, waiting, activity}], in start order), for the session list's lines
    property var agentLists: ({})
    // how many figures the style leaves out (the "+N" badge)
    property int overflow: 0
    property string placementKey: ""
    property string inputKey: ""
    // The scene has rounded corners (8 px). Qt Quick cannot clip to a radius, so the four corners are
    // painted over in the colour of the popup card behind the scene.
    property color cornerColor: Theme.colors.card
    readonly property real cornerRadius: Theme.radii.panel
    // Below its sprite a Clawd has a name tag: a tagGap of space and a tagHeight tall tag. The delegate (and its
    // MouseArea) covers sprite + tagStrip, so a Clawd's real click box is that tall. office.mjs's place() measures
    // what covers what with the same number (its TAG_STRIP): change both together. A front-row Clawd's tag ends at
    // y = 384 and the station labels along the bottom start there (their text starts 4 px lower), so a tag never covers one.
    readonly property int tagGap: 2
    readonly property int tagHeight: 14
    readonly property int tagStrip: tagGap + tagHeight
    // The chip in a tag (the session's letter on its accent) is a square tagHeight - 2 wide, 1 px from the tag's edge.
    readonly property int chipSize: tagHeight - 2

    // The station labels: where the office's places are named. Each one has room from its x to the next label's x
    // (or the scene's edge), checked by tests/qml/tst_layout.qml at Noto Sans and DejaVu Sans.
    readonly property var stationLabels: style.labels

    onSessionsChanged: syncSessions()
    Component.onCompleted: syncSessions()
    onPopupOpenChanged: {
        if (popupOpen) skyNow = OfficeLogic.sky(new Date());
    }
    // another style: every figure is placed anew where it belongs, with no walk
    onStyleChanged: {
        clawdModel.clear();
        placementKey = "";
        inputKey = "";
        syncSessions();
    }
    // the popup closed (or quiet mode came on) while a subagent was on its way out: it is gone now
    onRunningChanged: {
        if (!running) dropLeaving();
    }

    Timer {
        interval: 60000
        repeat: true
        running: office.popupOpen
        onTriggered: office.skyNow = OfficeLogic.sky(new Date())
    }

    // Takes the subagents that have reached the door out of the scene. Runs only while one is on its way.
    Timer {
        id: sweep
        objectName: "leaveSweep"
        interval: Theme.office.leaveMs
        repeat: false
        onTriggered: office.dropLeaving()
    }

    ListModel {
        id: clawdModel
    }

    function dropLeaving() {
        for (let j = clawdModel.count - 1; j >= 0; j--) {
            if (clawdModel.get(j).leaving) clawdModel.remove(j);
        }
    }

    // The agents' records by figure key (for the tooltips) and by session (for the list).
    function agentMaps(list) {
        const byKey = {};
        const bySession = {};
        for (let i = 0; i < list.length; i++) {
            const agents = Figures.agentsOf(list[i], book);
            bySession[list[i].session_id] = agents;
            for (let k = 0; k < agents.length; k++) byKey["S:" + list[i].session_id + ":" + agents[k].id] = agents[k];
        }
        return { byKey: byKey, bySession: bySession };
    }

    function syncSessions() {
        const map = {};
        let input = "";
        book = Figures.track(book, sessions);
        for (let i = 0; i < sessions.length; i++) {
            const s = sessions[i];
            map[s.session_id] = s;
            input += s.session_id + "|" + s.station + "|" + s.state + "|" + s.activity + "|" + s.subagents + "|" + (s.account ? s.account.color : "") + "|" + s.project;
            if (Array.isArray(s.agents)) {
                for (let k = 0; k < s.agents.length; k++) input += "|" + s.agents[k].id + ":" + s.agents[k].activity + ":" + s.agents[k].waiting;
            }
            input += "\n";
        }
        byId = map;
        const agentMaps = office.agentMaps(sessions);
        agentsByKey = agentMaps.byKey;
        agentLists = agentMaps.bySession;
        if (input === inputKey) return;         // only ages and details moved: nothing to place again
        inputKey = input;

        const result = OfficeLogic.place(Figures.figuresOf(sessions, book), style);
        const placed = result.figures;
        overflow = result.overflow;
        const key = JSON.stringify(placed);
        if (key === placementKey) return;
        placementKey = key;

        const keep = {};
        for (let i = 0; i < placed.length; i++) {
            const p = placed[i];
            keep[p.key] = true;
            // place() stacks its list: the first entry is on top, so it gets the highest z.
            const row = { key: p.key, sid: p.sid, kind: p.kind, posX: p.left, posY: p.top, spx: p.px, pose: p.pose, scarf: p.scarf,
                          shortName: p.label, letter: p.letter, accent: p.accent, tagMode: p.tagMode, zi: p.z, leaving: false };
            let at = -1;
            for (let j = 0; j < clawdModel.count; j++) {
                if (clawdModel.get(j).key === p.key) {
                    at = j;
                    break;
                }
            }
            if (at < 0) clawdModel.append(row);
            else clawdModel.set(at, row);
        }
        for (let j = clawdModel.count - 1; j >= 0; j--) {
            const row = clawdModel.get(j);
            if (keep[row.key] || row.leaving) continue;
            // a finished subagent of a session that goes on walks to the door and leaves; everything else just goes
            if (running && row.kind === "sub" && map[row.sid] !== undefined) {
                const door = style.door;
                clawdModel.set(j, { posX: door.cx - 12 * row.spx, posY: door.feet - 15 * row.spx, pose: "done", leaving: true, zi: 0 });
                sweep.restart();
            } else {
                clawdModel.remove(j);
            }
        }
    }

    // Everything drawn is on `world`, at the style's own size; `zoom` (1, or 0.75 and 0.5 in the popup's compact mode) scales it down
    // as a whole, nearest-neighbour (the room's picture and the sprites do not smooth), so the picture is the same at any zoom and the
    // clicks land where they are drawn.
    Item {
        id: world
        objectName: "world"
        width: office.style.width
        height: office.style.height
        scale: office.zoom
        transformOrigin: Item.TopLeft

        // --- the room ---

        Rectangle {
            anchors.fill: parent
            color: Theme.colors.scene
        }

        Image {
            id: room
            objectName: "room"
            x: 0
            y: 0
            width: office.style.width
            height: office.style.height
            source: "../images/" + office.style.room
            sourceSize: Qt.size(office.style.width, office.style.height)
            smooth: false
            cache: true
            asynchronous: false
        }

        // The windows' openings: sky, clouds, sun or moon, stars, skyline, lit windows, then the mullions. A tall window is the
        // shipped one (skyparts.js draws it at its place in the shipped room; here it is moved to the style's window); a ribbon
        // window's rectangles come from office.mjs's ribbonRects().
        Repeater {
            model: office.style.windows
            delegate: Item {
                id: win
                required property var modelData
                readonly property bool tall: modelData.kind === "tall"
                x: tall ? modelData.x - Styles.TALL_WINDOW.x : modelData.x
                y: tall ? modelData.y - Styles.TALL_WINDOW.y : modelData.y
                Repeater {
                    model: win.tall ? SkyParts.parts : []
                    delegate: Rectangle {
                        id: part
                        required property var modelData
                        // A string that does not start with "#" names a field of sky(); anything else is a literal.
                        function value(v) {
                            return (typeof v === "string" && v.charAt(0) !== "#") ? office.skyNow[v] : v;
                        }
                        x: value(modelData.x) * SkyParts.UNIT
                        y: value(modelData.y) * SkyParts.UNIT
                        width: value(modelData.w) * SkyParts.UNIT
                        height: value(modelData.h) * SkyParts.UNIT
                        color: value(modelData.fill)
                        opacity: modelData.opacity === undefined ? 1 : value(modelData.opacity)
                        antialiasing: false
                    }
                }
                Repeater {
                    model: win.tall ? SkyParts.mullions : []
                    delegate: Rectangle {
                        required property var modelData
                        x: modelData.x * SkyParts.UNIT
                        y: modelData.y * SkyParts.UNIT
                        width: modelData.w * SkyParts.UNIT
                        height: modelData.h * SkyParts.UNIT
                        color: modelData.fill
                        antialiasing: false
                    }
                }
                Repeater {
                    model: win.tall ? [] : OfficeLogic.ribbonRects(win.modelData.w, win.modelData.h, office.skyNow)
                    delegate: Rectangle {
                        required property var modelData
                        x: modelData.x
                        y: modelData.y
                        width: modelData.w
                        height: modelData.h
                        color: modelData.color
                        opacity: modelData.opacity
                        antialiasing: false
                    }
                }
            }
        }

        Repeater {
            model: office.style.labels
            delegate: Item {
                id: station
                required property var modelData
                x: modelData.x
                y: modelData.y
                width: label.implicitWidth
                height: 13
                Text {
                    textFormat: Text.PlainText
                    x: 0
                    y: 1
                    text: station.modelData.text
                    color: Theme.colors.stationLabelShadow
                    font.pixelSize: Theme.fonts.label
                    lineHeight: 13
                    lineHeightMode: Text.FixedHeight
                }
                Text {
                    id: label
                    objectName: "stationLabel"
                    textFormat: Text.PlainText
                    text: station.modelData.text
                    color: Theme.colors.stationLabel
                    font.pixelSize: Theme.fonts.label
                    lineHeight: 13
                    lineHeightMode: Text.FixedHeight
                }
            }
        }

        // --- one Clawd per session, one smaller Clawd per subagent ---

        Repeater {
            model: clawdModel
            delegate: Item {
                id: clawd
                objectName: "clawd"
                required property string key
                required property string sid
                required property string kind
                required property real posX
                required property real posY
                required property int spx
                required property string pose
                required property string scarf
                required property string shortName
                required property string letter
                required property string accent
                required property string tagMode
                required property int zi
                required property bool leaving

                readonly property var info: office.byId[sid] || null
                readonly property var agent: office.agentsByKey[key] || null
                readonly property string detail: info ? String(info.detail || "") : ""
                // A lead's tooltip is what it is doing; a subagent's says whose it is, which one, what kind, and what it is doing.
                readonly property string tipText: kind === "sub"
                    ? (info ? String(info.project) : "") + " · " + shortName + (agent && agent.type ? " · " + agent.type : "")
                      + (agent && agent.detail ? " — " + agent.detail : "")
                    : detail
                readonly property bool selected: office.selectedId === sid
                readonly property int spriteW: 24 * spx
                readonly property int spriteH: 16 * spx
                readonly property bool chipOnly: tagMode === "chip"

                x: posX
                y: posY
                z: zi
                width: spriteW
                height: spriteH + office.tagStrip

                Behavior on x {
                    enabled: office.running
                    NumberAnimation { duration: Theme.office.walkMs; easing.type: Easing.InOutQuad }
                }
                Behavior on y {
                    enabled: office.running
                    NumberAnimation { duration: Theme.office.walkMs; easing.type: Easing.InOutQuad }
                }

                // The contact shadow, in whole sprite pixels like everything else in the scene: the sprite's empty bottom row,
                // 14 pixels wide under the feet. It is drawn first, so it never covers the sprite.
                Rectangle {
                    objectName: "clawdShadow"
                    x: 5 * clawd.spx
                    y: clawd.spriteH - clawd.spx
                    width: 14 * clawd.spx
                    height: clawd.spx
                    color: Qt.rgba(0, 0, 0, 0.35)
                }

                // The floor ring in the session's accent: three rows of whole sprite pixels around the feet, a little narrower for
                // a subagent. It is the second cue (after the scarf) of which session a Clawd belongs to.
                Item {
                    id: ring
                    objectName: "clawdRing"
                    readonly property int cells: clawd.kind === "lead" ? 20 : 16
                    readonly property int first: 12 - cells / 2
                    Rectangle {
                        x: (ring.first + 2) * clawd.spx
                        y: 13 * clawd.spx
                        width: (ring.cells - 4) * clawd.spx
                        height: clawd.spx
                        color: clawd.accent
                        opacity: 0.55
                    }
                    Rectangle {
                        x: ring.first * clawd.spx
                        y: 14 * clawd.spx
                        width: 2 * clawd.spx
                        height: clawd.spx
                        color: clawd.accent
                    }
                    Rectangle {
                        x: (ring.first + ring.cells - 2) * clawd.spx
                        y: 14 * clawd.spx
                        width: 2 * clawd.spx
                        height: clawd.spx
                        color: clawd.accent
                    }
                    Rectangle {
                        x: (ring.first + 2) * clawd.spx
                        y: 15 * clawd.spx
                        width: (ring.cells - 4) * clawd.spx
                        height: clawd.spx
                        color: clawd.accent
                    }
                }

                ClawdSprite {
                    x: 0
                    y: 0
                    pose: clawd.pose
                    px: clawd.spx
                    scarf: clawd.scarf
                    running: office.running
                }

                // The name tag: [chip][text]. The chip is the session's letter on its accent; the text is a lead's project or a
                // subagent's number (a1), left out in a crowded scene (`chipOnly`: the tooltip has the name). It is never wider
                // than its Clawd's neighbours leave room for: a lead's up to its sprite plus 4 px (the back row's Clawds stand
                // 80 px apart and are 72 wide, so the tags of two neighbours do not touch), a subagent's 44 px.
                Rectangle {
                    id: tag
                    objectName: "clawdTag"
                    visible: !clawd.leaving
                    readonly property int maxWidth: clawd.kind === "lead" ? Math.min(98, clawd.spriteW + 6) : 44
                    readonly property int textX: office.chipSize + 3
                    height: office.tagHeight
                    width: clawd.chipOnly ? office.chipSize + 2 : Math.min(maxWidth, textX + tagText.implicitWidth + 4)
                    radius: Theme.radii.tag
                    x: Math.round((clawd.spriteW - width) / 2)
                    y: clawd.spriteH + office.tagGap
                    color: clawd.selected ? Theme.colors.tagSelected : Theme.colors.tag
                    Rectangle {
                        objectName: "clawdChip"
                        x: 1
                        y: 1
                        width: office.chipSize
                        height: office.chipSize
                        radius: 3
                        color: clawd.accent
                        Text {
                            objectName: "clawdChipText"
                            textFormat: Text.PlainText
                            anchors.centerIn: parent
                            text: clawd.letter
                            color: Theme.colors.tag
                            font.pixelSize: 9
                            font.weight: Font.Bold
                        }
                    }
                    Text {
                        id: tagText
                        objectName: "tagText"
                        visible: !clawd.chipOnly
                        textFormat: Text.PlainText
                        x: tag.textX
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, tag.maxWidth - tag.textX - 4)
                        text: clawd.shortName
                        elide: Text.ElideRight
                        color: Theme.colors.text
                        font.pixelSize: Theme.fonts.label
                        lineHeight: office.tagHeight
                        lineHeightMode: Text.FixedHeight
                    }
                }

                MouseArea {
                    id: hit
                    objectName: "clawdHit"
                    anchors.fill: parent
                    enabled: !clawd.leaving
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: office.goRequested(clawd.sid)

                    // The text is from a hook payload: shown as it is, never as rich text (the attached ToolTip
                    // cannot set textFormat, so this is a ToolTip of its own with a plain Text inside).
                    QQC2.ToolTip {
                        id: tip
                        objectName: "clawdTip"
                        visible: hit.containsMouse && clawd.tipText.length > 0
                        delay: 300
                        text: clawd.tipText
                        contentItem: Text {
                            objectName: "clawdTipText"
                            textFormat: Text.PlainText
                            text: tip.text
                            font: tip.font
                            color: tip.palette.toolTipText
                            wrapMode: Text.Wrap
                        }
                    }

                    Accessible.role: Accessible.Button
                    Accessible.name: clawd.info
                        ? (clawd.kind === "sub"
                            ? clawd.info.project + ", subagent " + clawd.shortName + (clawd.agent && clawd.agent.type ? " (" + clawd.agent.type + ")" : "")
                              + (clawd.agent && clawd.agent.detail ? ": " + clawd.agent.detail : "")
                            : clawd.info.project + ", " + (clawd.info.account ? clawd.info.account.label : "Other") + " account, "
                              + Format.stateLabel(clawd.info.state) + ": " + clawd.detail)
                        : clawd.shortName
                    Accessible.onPressAction: office.goRequested(clawd.sid)
                }
            }
        }

        // The figures the style does not draw (it holds at most maxFigures): counted near the door. The session list has them all.
        Rectangle {
            id: badge
            objectName: "overflowBadge"
            visible: office.overflow > 0
            x: office.style.badge.x
            y: office.style.badge.y
            z: 99999
            width: badgeText.implicitWidth + 12
            height: office.tagHeight + 2
            radius: Theme.radii.tag
            color: Theme.colors.tag
            border.width: 1
            border.color: Theme.colors.textMuted
            Text {
                id: badgeText
                objectName: "overflowText"
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: "+" + office.overflow
                color: Theme.colors.text
                font.pixelSize: Theme.fonts.label
                font.weight: Font.DemiBold
            }
            MouseArea {
                id: badgeHit
                anchors.fill: parent
                hoverEnabled: true
                QQC2.ToolTip {
                    visible: badgeHit.containsMouse
                    delay: 300
                    text: office.overflow + " more Clawds than the office holds. The list shows every session."
                }
            }
            Accessible.role: Accessible.StaticText
            Accessible.name: office.overflow + " more Clawds than the office draws"
        }

    }

    Canvas {
        id: corners
        anchors.fill: parent
        z: 100000                       // above every Clawd (their z is the crowd size at most)
        antialiasing: true
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections {
            target: office
            function onCornerColorChanged() { corners.requestPaint(); }
        }
        onPaint: {
            const ctx = getContext("2d");
            const r = office.cornerRadius;
            ctx.clearRect(0, 0, width, height);
            ctx.fillStyle = office.cornerColor;
            // One corner: the r x r square at the origin minus the quarter disc, mirrored into place.
            function corner(tx, ty, sx, sy) {
                ctx.save();
                ctx.translate(tx, ty);
                ctx.scale(sx, sy);
                ctx.beginPath();
                ctx.moveTo(0, 0);
                ctx.lineTo(r, 0);
                ctx.arc(r, r, r, -Math.PI / 2, Math.PI, true);
                ctx.closePath();
                ctx.fill();
                ctx.restore();
            }
            corner(0, 0, 1, 1);
            corner(width, 0, -1, 1);
            corner(0, height, 1, -1);
            corner(width, height, -1, -1);
        }
    }
}
