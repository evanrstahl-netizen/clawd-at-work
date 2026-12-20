// The office: one scene of an office style (code/styles.mjs) with a Clawd for every session and for every subagent.
//
// Layers, bottom to top: the room (the style's picture), the sky and skyline painted over each window's frame (the rectangles
// of skyparts.js, coloured by sky() for the local time), the windows' mullions, the station labels, and the Clawds. A lead
// stands for its session, a subagent (smaller) for one of its agents; each has a floor ring and a chip in its name tag in the
// accent of its session, and wears the scarf of its account. Placement and the sky are office.mjs's, the figures are
// figures.mjs's; this file only binds them.
//
// Animation budget: nothing here moves or ticks while the popup is closed or quiet mode is on.
// `running` is that condition; the Clawds' walks (an animation of x and y) are used only while it is true, so a
// session that changes station while the popup is closed is simply there when it opens. A subagent that has finished walks
// to the door and is then taken out of the scene (at once when not `running`). While the popup is closed nothing is placed at
// all (the panel icon does not need positions): the figures are placed once, with no walk, when it opens.
//
// A walk is a straight line, or in a style with a lift (Two floors) from one floor to the other a walk to the lift, a ride in
// its shaft and a walk out (office.mjs's route()). At a zoom below 1 the pictures are scaled and the text is not: the name
// tags (chips alone), the labels that fit and the badge are drawn at their real size on top of the scaled art.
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
    // Tests and the pictures of the docs draw the office settled while the popup is closed: this places the figures then too.
    property bool placeClosed: false
    readonly property bool placing: popupOpen || placeClosed
    // the sessions changed while nothing was placed: the placement is out of date
    property bool stale: true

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
    // how many figures the style does not draw (the "+N more" badge), and how many of them are leads
    property int overflow: 0
    property int overflowLeads: 0
    // what the badge says when asked: how many are not drawn, which kind, and where to find them
    readonly property string overflowText: overflow + " more Clawds are not drawn, because the office has no room left for them ("
        + overflowLeads + (overflowLeads === 1 ? " session, " : " sessions, ") + (overflow - overflowLeads)
        + (overflow - overflowLeads === 1 ? " subagent" : " subagents") + "). The session list has every session."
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
    readonly property int tagGap: OfficeLogic.TAG_GAP
    readonly property int tagHeight: OfficeLogic.TAG_HEIGHT
    readonly property int tagStrip: OfficeLogic.TAG_STRIP
    // The chip in a tag (the session's letter on its accent) is a square tagHeight - 2 wide, 1 px from the tag's edge.
    readonly property int chipSize: Theme.sizes.chip
    // The labels shown at this zoom (office.mjs's labelsAt()): all of them at 1, none below 0.75
    readonly property var shownLabels: OfficeLogic.labelsAt(style, zoom)

    // The station labels: where the office's places are named. Each one has room from its x to the next label's x
    // (or the scene's edge), checked by tests/qml/tst_layout.qml at Noto Sans and DejaVu Sans.
    readonly property var stationLabels: style.labels

    onSessionsChanged: syncSessions()
    Component.onCompleted: syncSessions()
    onPopupOpenChanged: {
        if (popupOpen) skyNow = OfficeLogic.sky(new Date());
        // opened with the sessions moved since it was last placed: place them all once, where they belong, with no walk
        if (popupOpen && stale) replace();
    }
    // another style: every figure is placed anew where it belongs, with no walk
    onStyleChanged: replace()
    // another zoom: the click box of a Clawd is taller in scene units (its tag keeps its size), so the places are found again
    onZoomChanged: replace()
    // the popup closed (or quiet mode came on) while a subagent was on its way out: it is gone now
    onRunningChanged: {
        if (!running) dropLeaving(true);
    }

    Timer {
        interval: 60000
        repeat: true
        running: office.popupOpen
        onTriggered: office.skyNow = OfficeLogic.sky(new Date())
    }

    // Takes the subagents that have reached the door out of the scene. It ticks only while one is on its way: each leaving row has
    // the time it started to leave, and goes when it has had `leaveMs`, whatever the others do.
    Timer {
        id: sweep
        objectName: "leaveSweep"
        interval: Theme.office.sweepMs
        repeat: true
        running: office.leavingCount > 0 && office.running
        onTriggered: office.dropLeaving(false)
    }

    ListModel {
        id: clawdModel
    }

    // every Clawd placed anew, none walking
    function replace() {
        clawdModel.clear();
        leavingCount = 0;
        leaveTimes = ({});
        placementKey = "";
        inputKey = "";
        syncSessions();
    }

    // How many rows are walking out at most; beyond that the one that has been at it longest goes at once.
    readonly property int maxLeaving: Theme.office.maxLeaving
    property int leavingCount: 0

    // when each row that is walking out started to (figure key -> ms since the epoch; kept here, not in the model: it is too big a number
    // for a role)
    property var leaveTimes: ({})

    // Takes out the rows that are walking out: all of them (`all`), or those that have had their time.
    function dropLeaving(all) {
        const now = Date.now();
        let left = 0;
        for (let j = clawdModel.count - 1; j >= 0; j--) {
            const row = clawdModel.get(j);
            if (!row.leaving) continue;
            if (all || now - leaveTimes[row.key] >= Theme.office.leaveMs) {
                delete leaveTimes[row.key];
                clawdModel.remove(j);
            } else {
                left += 1;
            }
        }
        leavingCount = left;
    }

    // Sends the row j to the door, in the done pose; the one that left longest ago goes if there are too many.
    function startLeaving(j) {
        let oldest = -1;
        let count = 0;
        for (let k = 0; k < clawdModel.count; k++) {
            const r = clawdModel.get(k);
            if (!r.leaving) continue;
            count += 1;
            if (oldest < 0 || leaveTimes[r.key] < leaveTimes[clawdModel.get(oldest).key]) oldest = k;
        }
        const row = clawdModel.get(j);
        const door = style.door;
        leaveTimes[row.key] = Date.now();
        clawdModel.set(j, { posX: door.cx - 12 * row.spx, posY: door.feet - 15 * row.spx, pose: "done", leaving: true, zi: 0 });
        if (count >= maxLeaving && oldest >= 0) {
            delete leaveTimes[clawdModel.get(oldest).key];
            clawdModel.remove(oldest);
        }
        let now = 0;
        for (let k = 0; k < clawdModel.count; k++) if (clawdModel.get(k).leaving) now += 1;
        leavingCount = now;
    }

    // The agents' records by figure key (for the tooltips) and by session (for the list).
    function agentMaps(list) {
        const byKey = {};
        const bySession = {};
        for (let i = 0; i < list.length; i++) {
            const agents = Figures.agentsOf(list[i], book);
            bySession[list[i].session_id] = agents;
            for (let k = 0; k < agents.length; k++) byKey[Figures.agentKey(list[i].session_id, agents[k].id)] = agents[k];
        }
        return { byKey: byKey, bySession: bySession };
    }

    // What decides where the figures stand, as one text: if it is what it was, nothing is placed again. The agents are read through
    // figures.mjs, which cleans them (a `null` or a number in the list, 10,000 entries, an id that is not text) and holds them to 64.
    function placementInput(list) {
        let input = "";
        for (let i = 0; i < list.length; i++) {
            const s = list[i];
            input += s.session_id + "|" + s.station + "|" + s.state + "|" + s.activity + "|" + s.subagents + "|" + (s.account ? s.account.color : "")
                + "|" + s.project;
            const agents = Figures.normalizeAgents(s);
            for (let k = 0; k < agents.length; k++) input += "|" + agents[k].id + ":" + agents[k].activity + ":" + agents[k].waiting;
            input += "\n";
        }
        return input;
    }

    function syncSessions() {
        // only the first Figures.MAX_SESSIONS sessions are considered (the list is in order of urgency): the work of a poll is bounded
        const considered = Figures.capSessions(sessions);
        book = Figures.track(book, considered);     // the letters and numbers are kept whether or not there is anything to place
        if (!(popupOpen || placeClosed)) {          // (not `placing`: a handler of popupOpen runs before that binding has changed)
            stale = true;                           // nothing is placed while the popup is closed: it is placed once when it opens
            return;
        }
        const map = {};
        for (let i = 0; i < considered.length; i++) map[considered[i].session_id] = considered[i];
        byId = map;
        const agentMaps = office.agentMaps(considered);
        agentsByKey = agentMaps.byKey;
        agentLists = agentMaps.bySession;
        const input = placementInput(considered) + "zoom " + zoom;
        stale = false;
        if (input === inputKey) return;         // only ages and details moved: nothing to place again
        inputKey = input;

        const result = OfficeLogic.place(Figures.figuresOf(considered, book), style, { zoom: zoom });
        const placed = result.figures;
        const beyond = sessions.length - considered.length;   // sessions past the cap are counted too: the list has them
        overflow = result.overflow + beyond;
        overflowLeads = result.overflowLeads + beyond;
        const key = JSON.stringify(placed);
        if (key === placementKey) return;
        placementKey = key;

        const keep = {};
        for (let i = 0; i < placed.length; i++) {
            const p = placed[i];
            keep[p.key] = true;
            // place() stacks its list: the first entry is on top, so it gets the highest z.
            const row = { key: p.key, sid: p.sid, kind: p.kind, posX: p.left, posY: p.top, spx: p.px, pose: p.pose, scarf: p.scarf,
                          shortName: p.label, letter: p.letter, accent: p.accent, tagMode: p.tagMode, tagMax: p.tagMax, zi: p.z,
                          leaving: false };
            let at = -1;
            for (let j = 0; j < clawdModel.count; j++) {
                if (clawdModel.get(j).key === p.key) {
                    at = j;
                    break;
                }
            }
            if (at < 0) {
                clawdModel.append(row);
            } else {
                // a subagent that comes back to its row while it was on its way out stays: its leave time is no longer due
                if (clawdModel.get(at).leaving) delete leaveTimes[p.key];
                clawdModel.set(at, row);
            }
        }
        for (let j = clawdModel.count - 1; j >= 0; j--) {
            const row = clawdModel.get(j);
            if (keep[row.key] || row.leaving) continue;
            // a finished subagent of a session that goes on walks to the door and leaves; everything else just goes
            if (running && row.kind === "sub" && map[row.sid] !== undefined) startLeaving(j);
            else clawdModel.remove(j);
        }
        let leaving = 0;
        for (let j = 0; j < clawdModel.count; j++) if (clawdModel.get(j).leaving) leaving += 1;
        leavingCount = leaving;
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

        // The station labels: text at its own size (undone against the world's zoom), at their places; at a smaller zoom only those that fit
        Repeater {
            model: office.shownLabels
            delegate: Item {
                id: station
                required property var modelData
                x: modelData.x
                y: modelData.y
                width: label.implicitWidth
                height: 13
                scale: 1 / office.zoom
                transformOrigin: Item.TopLeft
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
                required property int tagMax
                required property int zi
                required property bool leaving

                readonly property var info: office.byId[sid] || null
                readonly property var agent: office.agentsByKey[key] || null
                readonly property string detail: info ? Format.detailLine(info) : ""
                // A lead's tooltip is what it is doing; a subagent's says whose it is, which one, what kind, and what it is doing.
                readonly property string tipText: kind === "sub"
                    ? (info ? String(info.project) : "") + " · " + shortName + (agent && agent.type ? " · " + agent.type : "")
                      + (agent && agent.detail ? " — " + agent.detail : "")
                    : detail
                readonly property bool selected: office.selectedId === sid
                readonly property int spriteW: 24 * spx
                readonly property int spriteH: 16 * spx
                // below zoom 1 every tag is its chip alone (the pictures are scaled, the tag is not: there is no room for more)
                readonly property bool chipOnly: tagMode === "chip" || office.zoom < 1

                // x and y are where the Clawd is now: set at once when it arrives, walked while the popup is open (see go())
                z: zi
                width: spriteW
                // the click box: the sprite and the strip of the tag (the tag keeps its size when the zoom is below 1, so the strip is longer)
                height: spriteH + office.tagGap + office.tagHeight / office.zoom
                Component.onCompleted: {
                    x = posX;
                    y = posY;
                }
                onPosXChanged: Qt.callLater(go)
                onPosYChanged: Qt.callLater(go)
                onSpxChanged: Qt.callLater(go)

                // The legs of a walk, [x, y, ms] each; a leg of 0 ms is done as soon as it starts. A straight walk is one leg of walkMs;
                // between two floors it is a walk to the lift, the ride and a walk out, the two walks sharing walkMs by their lengths.
                property real l0x: 0
                property real l0y: 0
                property real l0ms: 0
                property real l1x: 0
                property real l1y: 0
                property real l1ms: 0
                property real l2x: 0
                property real l2y: 0
                property real l2ms: 0

                function go() {
                    walk.stop();
                    if (!office.running || (x === posX && y === posY)) {
                        x = posX;
                        y = posY;
                        return;
                    }
                    const legs = OfficeLogic.route(office.style, { left: x, top: y }, { left: posX, top: posY }, spx);
                    if (legs.length === 1) {
                        l0x = posX; l0y = posY; l0ms = Theme.office.walkMs;
                        l1x = posX; l1y = posY; l1ms = 0;
                        l2x = posX; l2y = posY; l2ms = 0;
                    } else {
                        const d1 = Math.max(1, Math.abs(legs[0].left - x) + Math.abs(legs[0].top - y));
                        const d3 = Math.max(1, Math.abs(legs[2].left - legs[1].left) + Math.abs(legs[2].top - legs[1].top));
                        const first = Math.max(150, Math.round(Theme.office.walkMs * d1 / (d1 + d3)));
                        l0x = legs[0].left; l0y = legs[0].top; l0ms = first;
                        l1x = legs[1].left; l1y = legs[1].top; l1ms = Theme.office.rideMs;
                        l2x = legs[2].left; l2y = legs[2].top; l2ms = Math.max(150, Theme.office.walkMs - first);
                    }
                    walk.restart();
                }

                SequentialAnimation {
                    id: walk
                    ParallelAnimation {
                        NumberAnimation { target: clawd; property: "x"; to: clawd.l0x; duration: clawd.l0ms; easing.type: Easing.InOutQuad }
                        NumberAnimation { target: clawd; property: "y"; to: clawd.l0y; duration: clawd.l0ms; easing.type: Easing.InOutQuad }
                    }
                    ParallelAnimation {
                        NumberAnimation { target: clawd; property: "x"; to: clawd.l1x; duration: clawd.l1ms; easing.type: Easing.InOutQuad }
                        NumberAnimation { target: clawd; property: "y"; to: clawd.l1y; duration: clawd.l1ms; easing.type: Easing.InOutQuad }
                    }
                    ParallelAnimation {
                        NumberAnimation { target: clawd; property: "x"; to: clawd.l2x; duration: clawd.l2ms; easing.type: Easing.InOutQuad }
                        NumberAnimation { target: clawd; property: "y"; to: clawd.l2y; duration: clawd.l2ms; easing.type: Easing.InOutQuad }
                    }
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
                    // as wide as its text needs, and no wider than the room beside it leaves (place()'s tagMax); with no room for the
                    // text, the chip alone
                    readonly property int textX: office.chipSize + 3
                    readonly property bool textShown: !clawd.chipOnly && clawd.tagMax >= textX + 16
                    height: office.tagHeight
                    width: textShown ? Math.min(clawd.tagMax, textX + tagText.implicitWidth + 4) : office.chipSize + 2
                    radius: Theme.radii.tag
                    x: Math.round((clawd.spriteW - width) / 2)
                    y: clawd.spriteH + office.tagGap
                    // the tag is not scaled with the world: at a zoom below 1 it is drawn at its own size, from its top middle
                    scale: 1 / office.zoom
                    transformOrigin: Item.Top
                    color: clawd.selected ? Theme.colors.tagSelected : Theme.colors.tag
                    Rectangle {
                        objectName: "clawdChip"
                        x: 1
                        y: 1
                        width: office.chipSize
                        height: office.chipSize
                        radius: Theme.radii.chip
                        color: clawd.accent
                        Text {
                            objectName: "clawdChipText"
                            textFormat: Text.PlainText
                            anchors.centerIn: parent
                            text: clawd.letter
                            color: Theme.colors.tag
                            font.pixelSize: Theme.fonts.chip
                            font.weight: Font.Bold
                        }
                    }
                    Text {
                        id: tagText
                        objectName: "tagText"
                        visible: tag.textShown
                        textFormat: Text.PlainText
                        x: tag.textX
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, clawd.tagMax - tag.textX - 4)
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

        // The figures the style does not draw (it holds at most maxFigures, and a Clawd that has no room left to stand in is left out):
        // counted near the door, at its own size. The session list has every session.
        Rectangle {
            id: badge
            objectName: "overflowBadge"
            visible: office.overflow > 0
            x: office.style.badge.x
            y: office.style.badge.y
            z: 99999
            width: badgeText.implicitWidth + Theme.sizes.badgePad
            height: office.tagHeight + 2
            radius: Theme.radii.tag
            color: Theme.colors.tag
            border.width: 1
            border.color: Theme.colors.textMuted
            scale: 1 / office.zoom
            transformOrigin: Item.TopLeft
            Text {
                id: badgeText
                objectName: "overflowText"
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: "+" + office.overflow + " more · see the list"
                color: Theme.colors.text
                font.pixelSize: Theme.fonts.label
                font.weight: Font.DemiBold
            }
            MouseArea {
                id: badgeHit
                anchors.fill: parent
                hoverEnabled: true
                QQC2.ToolTip {
                    objectName: "overflowTip"
                    visible: badgeHit.containsMouse
                    delay: 300
                    text: office.overflowText
                }
            }
            Accessible.role: Accessible.StaticText
            Accessible.name: office.overflowText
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
