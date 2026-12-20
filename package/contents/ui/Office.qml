// The office: an 820x400 scene (205x100 grid of 4 px units) with one Clawd per session.
//
// Layers, bottom to top: the room (office.svg), the window's sky and skyline painted over its frame (the
// rectangles of skyparts.js, coloured by sky() for the local time), the window's mullions, the station labels,
// the subagents' minis, and the Clawds. Placement and the sky are office.mjs's; this file only binds them.
//
// Animation budget: nothing here moves or ticks while the popup is closed or quiet mode is on.
// `running` is that condition; the Clawds' walks (Behavior on x and y) are enabled only while it is true, so a
// session that changes station while the popup is closed is simply there when it opens.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import "../code/office.mjs" as OfficeLogic
import "../code/skyparts.js" as SkyParts
import "../code/format.mjs" as Format
import "../code/theme.mjs" as Theme

Item {
    id: office

    // The backend's session array (most urgent first), and the popup's state.
    property var sessions: []
    property bool popupOpen: false
    property bool quiet: false
    property string selectedId: ""
    readonly property bool running: popupOpen && !quiet

    signal goRequested(string sessionId)

    width: 820
    height: 400
    clip: true

    // sky(): the window's colours for the local time, refreshed once a minute while the popup is open.
    property var skyNow: OfficeLogic.sky(new Date())
    // session_id -> the session record, for tooltips and accessible names
    property var byId: ({})
    // The subagents' minis, [{left, top, scarf}], at most 3
    property var minis: []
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

    // The station labels: where the office's places are named. Each one has room from its x to the next label's x
    // (or the scene's edge), checked by tests/qml/tst_layout.qml at Noto Sans and DejaVu Sans; the top row sits on the
    // wall between the ceiling lamps, the bottom row on the floor below the front row's name tags.
    readonly property var stationLabels: [
        { x: 64, y: 6, text: "Whiteboard · thinking" },
        { x: 226, y: 6, text: "Bookshelf · reading" },
        { x: 376, y: 6, text: "Desks · writing" },
        { x: 572, y: 6, text: "Terminal · shell" },
        { x: 692, y: 6, text: "Window · web" },
        { x: 16, y: 384, text: "Door · needs you" },
        { x: 244, y: 384, text: "Meeting room · the lead briefs its subagents" },
        { x: 516, y: 384, text: "Coffee · finished" },
        { x: 728, y: 384, text: "Couch · idle" },
    ]

    onSessionsChanged: syncSessions()
    Component.onCompleted: syncSessions()
    onPopupOpenChanged: {
        if (popupOpen) skyNow = OfficeLogic.sky(new Date());
    }

    Timer {
        interval: 60000
        repeat: true
        running: office.popupOpen
        onTriggered: office.skyNow = OfficeLogic.sky(new Date())
    }

    ListModel {
        id: clawdModel
    }

    function syncSessions() {
        const map = {};
        let input = "";
        for (let i = 0; i < sessions.length; i++) {
            const s = sessions[i];
            map[s.session_id] = s;
            input += s.session_id + "|" + s.station + "|" + s.subagents + "|" + (s.account ? s.account.color : "") + "|" + s.project + "\n";
        }
        byId = map;
        if (input === inputKey) return;         // only ages and details moved: nothing to place again
        inputKey = input;

        const placed = OfficeLogic.place(sessions, width);
        const key = JSON.stringify(placed);
        if (key === placementKey) return;
        placementKey = key;

        const mini = [];
        const keep = {};
        for (let i = 0; i < placed.length; i++) {
            const p = placed[i];
            keep[p.session_id] = true;
            for (let k = 0; k < p.minis.length; k++) {
                // The minis wear their lead's scarf: place() gives them only a position.
                mini.push({ left: p.minis[k].left, top: p.minis[k].top, scarf: p.scarf });
            }
            // place() stacks its list: the first entry is on top, so it gets the highest z (and none is under the minis).
            const row = { sid: p.session_id, posX: p.left, posY: p.top, spx: p.px, pose: p.pose, scarf: p.scarf, shortName: p.short,
                          zi: placed.length - i };
            let at = -1;
            for (let j = 0; j < clawdModel.count; j++) {
                if (clawdModel.get(j).sid === p.session_id) {
                    at = j;
                    break;
                }
            }
            if (at < 0) clawdModel.append(row);
            else clawdModel.set(at, row);
        }
        for (let j = clawdModel.count - 1; j >= 0; j--) {
            if (!keep[clawdModel.get(j).sid]) clawdModel.remove(j);
        }
        minis = mini;
    }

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
        width: 820
        height: 400
        source: "../images/office.svg"
        sourceSize: Qt.size(820, 400)
        smooth: false
        cache: true
        asynchronous: false
    }

    // The window's opening: sky, clouds, sun or moon, stars, skyline, lit windows.
    Repeater {
        model: SkyParts.parts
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
        model: SkyParts.mullions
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
        model: office.stationLabels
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

    // --- the subagents of a briefing lead ---

    Repeater {
        model: office.minis
        delegate: ClawdSprite {
            id: mini
            required property var modelData
            x: modelData.left
            y: modelData.top
            pose: "working"
            px: 2
            scarf: mini.modelData.scarf
            running: office.running
        }
    }

    // --- one Clawd per session ---

    Repeater {
        model: clawdModel
        delegate: Item {
            id: clawd
            objectName: "clawd"
            required property string sid
            required property real posX
            required property real posY
            required property int spx
            required property string pose
            required property string scarf
            required property string shortName
            required property int zi

            readonly property var info: office.byId[sid] || null
            readonly property string detail: info ? String(info.detail || "") : ""
            readonly property bool selected: office.selectedId === sid
            readonly property int spriteW: 24 * spx
            readonly property int spriteH: 16 * spx

            x: posX
            y: posY
            z: zi
            width: spriteW
            height: spriteH + office.tagStrip

            Behavior on x {
                enabled: office.running
                NumberAnimation { duration: 1400; easing.type: Easing.InOutQuad }
            }
            Behavior on y {
                enabled: office.running
                NumberAnimation { duration: 1400; easing.type: Easing.InOutQuad }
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

            ClawdSprite {
                x: 0
                y: 0
                pose: clawd.pose
                px: clawd.spx
                scarf: clawd.scarf
                running: office.running
            }

            // The project's short name. It is never wider than the sprite plus 4 px (the back row's Clawds stand 80 px apart
            // and are 72 wide), so the tags of two neighbours do not touch.
            Rectangle {
                id: tag
                objectName: "clawdTag"
                readonly property int maxWidth: Math.min(96, clawd.spriteW + 4)
                height: office.tagHeight
                width: Math.min(maxWidth, tagText.implicitWidth + 10)
                radius: Theme.radii.tag
                x: Math.round((clawd.spriteW - width) / 2)
                y: clawd.spriteH + office.tagGap
                color: clawd.selected ? Theme.colors.tagSelected : Theme.colors.tag
                Text {
                    id: tagText
                    objectName: "tagText"
                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    width: Math.min(implicitWidth, tag.maxWidth - 10)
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
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: office.goRequested(clawd.sid)

                // The detail is text from a hook payload: shown as it is, never as rich text (the attached ToolTip
                // cannot set textFormat, so this is a ToolTip of its own with a plain Text inside).
                QQC2.ToolTip {
                    id: tip
                    objectName: "clawdTip"
                    visible: hit.containsMouse && clawd.detail.length > 0
                    delay: 300
                    text: clawd.detail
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
                    ? clawd.info.project + ", " + (clawd.info.account ? clawd.info.account.label : "Other") + " account, "
                      + Format.stateLabel(clawd.info.state) + ": " + clawd.detail
                    : clawd.shortName
                Accessible.onPressAction: office.goRequested(clawd.sid)
            }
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
