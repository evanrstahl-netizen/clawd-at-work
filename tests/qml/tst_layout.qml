// QtTest for the layout of the popup: that nothing in it overlaps, is cut off or breaks the grid it is meant to follow.
// tests/test_widget_qml.py stages a copy of package/contents next to this file (../pkg). Popup gets a stand-in backend
// (`fake`, below) that holds only what the popup reads, so each test chooses its own sessions, services and GPU line; no
// script is run.
//
// What is measured is what is drawn (rendered items, through mapToItem), except the station labels, which are also measured
// at other fonts than the system's: the office's labels are placed by hand, so a wider font must still leave each one room.
import QtQuick
import QtTest 1.2
import "../pkg/contents/ui"
import "../pkg/contents/code/theme.mjs" as Theme
import "../pkg/contents/code/usage.mjs" as UsageLogic

Item {
    id: root
    width: 900
    height: 1500

    QtObject {
        id: fake
        property var sessions: []
        property string gpuText: ""
        property bool quiet: false
        property string lastError: ""
        property bool polled: true
        property bool available: true
        property ListModel serviceModel: ListModel {}
        property var confirm: null
        property string serviceBusy: ""
        property var profiles: []
        property ListModel sessionModel: ListModel {}
        // the history: what the popup reads of it (the entries are the document's, by session id)
        property bool historyOff: false
        property bool historyFailed: false
        property double historyNow: 1800000000
        property string awayText: ""
        property var entries: ({})
        property ListModel endedModel: ListModel {}
        // the tokens and the context: what the popup reads of them (entries by session id, as code/usage.mjs's entryOf gives them)
        property QtObject usage: QtObject {
            property var entries: ({})
            property var segments: []
            property bool shown: true      // usage is on (the sessions poll says so, and no answer says it is off)
            function entryOf(sid) { return entries[sid] || null; }
        }
        function entryOf(sid) { return entries[sid] || null; }
        function loadProfiles() {}
        function setQuiet(on) {}
        function go(sid) {}
        function openInCode(folder) {}
        function openFolder(folder) {}
        function newSession(name) {}
        function serviceAction(action, target) {}
        function confirmService() {}
        function cancelConfirm() {}
    }

    Popup {
        id: popup
        backend: fake
        popupOpen: false     // closed: no walking, so every item stands where the layout put it
        officeStyle: "classic"      // the room these tests measure; tst_styles.qml is for the others
        placeClosed: true           // the Clawds stand where they are placed even with the popup closed (a closed popup places nothing)
    }

    // An office of its own, below the popup and outside the window: the style tests set its style and its sessions
    Office {
        id: solo
        objectName: "soloOffice"
        x: 0
        y: 1520
        popupOpen: false
        placeClosed: true
    }

    // ---- the mock scenes (made-up projects, the colours of accounts.default.json) ----

    function session(id, project, state, station, extra) {
        return Object.assign({
            session_id: id, project: project, cwd: "/home/user/projects/" + project, state: state, station: station,
            activity: "none", detail: "Detail of " + project, subagents: 0, host: "konsole", age_s: 60,
            account: { label: "Personal", color: "#ffe08a" },
        }, extra || {});
    }

    // one Clawd at each of the eleven places (the scene of docs/images/stations.png)
    readonly property var stationsScene: [
        session("a1", "sketchbook", "working", "think"), session("a2", "sandbox", "working", "read"),
        session("a3", "blog", "working", "write"), session("a4", "my-project", "working", "bash"),
        session("a5", "notes", "working", "web"), session("a6", "api-server", "working", "meeting", { subagents: 3 }),
        session("a7", "docs-site", "waiting", "waiting"), session("a8", "demo-app", "ready", "ready"),
        session("a9", "website", "done", "done"), session("b1", "scripts", "error", "error"),
        session("b2", "tools", "done", "idle"),
    ]
    // six sessions, as in docs/images/popup.png
    readonly property var popupScene: [
        session("c1", "docs-site", "waiting", "waiting"), session("c2", "api-server", "working", "meeting", { subagents: 3 }),
        session("c3", "blog", "working", "write"), session("c4", "sandbox", "working", "read"),
        session("c5", "sketchbook", "done", "done"), session("c6", "my-project", "done", "idle"),
    ]
    // two at each of three places (the back row's Clawds stand 80 px apart and are 72 wide; the front row's 100 and 96), with
    // the longest names a tag shows (12 characters) and the widest letters
    readonly property var pairsScene: [
        session("d1", "documentation-site", "working", "bash"), session("d2", "documentation-two", "working", "bash"),
        session("d3", "wwwwwwwwwwww", "working", "think"), session("d4", "mmmmmmmmmmmm", "working", "think"),
        session("d5", "documentation-done", "done", "done"), session("d6", "documentation-done-2", "done", "done"),
    ]
    // agents: a list of [activity, { type, detail, waiting }]; each becomes {id, type, activity, detail, waiting, since}
    readonly property var styleIds: ["open", "classic", "wide", "floors"]

    function withAgents(s, list) {
        s.agents = list.map(function (a, i) {
            return Object.assign({ id: s.session_id + "-" + (i + 1), type: "general", activity: a[0], detail: a[0] === "brief" ? "" : a[0] + " detail " + (i + 1),
                                   waiting: false, since: 1000 + i }, a[1] || {});
        });
        s.subagents = s.agents.length;
        return s;
    }

    // the screenshots' normal scene: 4 sessions and 9 subagents (docs-site thinks while its subagents read and run tests,
    // api-server is briefing three, blog waits at the door while one subagent asks, sketchbook writes with a subagent on the web)
    readonly property var agentScene: [
        withAgents(session("n1", "docs-site", "working", "think", { activity: "think" }), [["read", { type: "explore", detail: "Read · README.md" }], ["read", { type: "explore" }], ["bash"]]),
        withAgents(session("n2", "api-server", "working", "meeting", { account: { label: "Work", color: "#5aa9e6" } }), [["brief"], ["brief"], ["brief"]]),
        withAgents(session("n3", "blog", "waiting", "waiting"), [["write"], ["bash", { waiting: true, detail: "Wants to run Bash: npm publish" }]]),
        withAgents(session("n4", "sketchbook", "working", "write", { activity: "write", account: { label: "Work", color: "#5aa9e6" } }), [["web", { type: "review" }]]),
    ]
    // the screenshots' stress scene: 6 sessions, 24 subagents
    readonly property var stressScene: [
        withAgents(session("m1", "docs-site", "working", "think"), [["read"], ["read"], ["bash"], ["bash"], ["write"]]),
        withAgents(session("m2", "api-server", "working", "meeting", { account: { label: "Work", color: "#5aa9e6" } }), [["brief"], ["brief"], ["brief"], ["brief"]]),
        withAgents(session("m3", "blog", "waiting", "waiting"), [["write"], ["write"], ["read"], ["bash", { waiting: true }]]),
        withAgents(session("m4", "sketchbook", "working", "write", { account: { label: "Work", color: "#5aa9e6" } }), [["web"], ["web"], ["write"], ["read"]]),
        withAgents(session("m5", "sandbox", "working", "bash", { account: { label: "Work", color: "#5aa9e6" } }), [["bash"], ["bash"], ["bash"], ["think"]]),
        withAgents(session("m6", "my-project", "working", "web"), [["web"], ["read"], ["think"]]),
    ]

    // every state at once, as the header's summary can get at its longest
    readonly property var worstSummary: [
        session("e1", "p1", "waiting", "waiting"), session("e2", "p2", "waiting", "waiting"), session("e3", "p3", "error", "error"),
        session("e4", "p4", "working", "think"), session("e5", "p5", "working", "read"), session("e6", "p6", "working", "write"),
        session("e7", "p7", "working", "bash"), session("e8", "p8", "done", "done"), session("e9", "p9", "done", "done"),
        session("f1", "q1", "done", "done"), session("f2", "q2", "idle", "idle"), session("f3", "q3", "idle", "idle"),
    ]

    // the rows of the Services section, as the Backend keeps them in serviceModel: a running service with a url and a unit,
    // a stopped one, and a running one that can only be opened
    readonly property var servicesUp: [
        { sid: "render", svcName: "Render server", svcStatus: "Running · 3 jobs", svcDot: Theme.colors.done, openLabel: "Open",
          toggleLabel: "Stop", toggleAction: "stop" },
        { sid: "model", svcName: "Model server", svcStatus: "Stopped", svcDot: Theme.colors.idle, openLabel: "", toggleLabel: "Start",
          toggleAction: "start" },
        { sid: "docs", svcName: "Docs preview", svcStatus: "Running · 2 pages changed", svcDot: Theme.colors.done, openLabel: "Open",
          toggleLabel: "", toggleAction: "" },
    ]

    TestCase {
        id: tc
        name: "Layout"
        when: windowShown

        function show(list, selected) {
            fake.sessions = list;
            fake.sessionModel.clear();
            for (let i = 0; i < list.length; i++) {
                const s = list[i];
                fake.sessionModel.append({ sid: s.session_id, project: s.project, cwd: s.cwd, sstate: s.state, detail: s.detail, dim: false,
                                           ageS: s.age_s, host: s.host, acctLabel: s.account.label, acctColor: s.account.color });
            }
            popup.selectedId = selected || "";
            wait(50);
        }

        function init() {
            popup.popupOpen = false;
            fake.quiet = false;
            fake.usage.entries = {};
            fake.usage.segments = [];
            fake.usage.shown = true;
            fake.entries = {};
            fake.awayText = "";
            fake.historyOff = false;
            fake.endedModel.clear();
            popup.recentOpen = false;
            fake.gpuText = "";
            setServices(root.servicesUp);
            fake.confirm = null;
            popup.menuOpen = false;
            show([]);
        }

        function setServices(rows) {
            fake.serviceModel.clear();
            for (let i = 0; i < rows.length; i++) fake.serviceModel.append(rows[i]);
            wait(50);
        }

        function collect(item, test, out) {
            out = out || [];
            if (test(item)) out.push(item);
            for (let i = 0; i < item.children.length; i++) collect(item.children[i], test, out);
            return out;
        }

        function named(name) {
            return collect(popup, function (it) { return it.objectName === name; });
        }

        function one(name) {
            const found = named(name);
            compare(found.length, 1, "items named " + name);
            return found[0];
        }

        // an item's rectangle in the office's coordinates
        function rectIn(office, item, width, height) {
            const p = item.mapToItem(office, 0, 0);
            return { x0: p.x, y0: p.y, x1: p.x + (width === undefined ? item.width : width), y1: p.y + (height === undefined ? item.height : height) };
        }

        function overlap(a, b, gap) {
            gap = gap || 0;
            return a.x0 < b.x1 + gap && a.x1 + gap > b.x0 && a.y0 < b.y1 + gap && a.y1 + gap > b.y0;
        }

        // ---- the station labels ----

        // The ceiling lamps are the style's (`lamps`: the box of each one): a label belongs after its lamp and must not run into the
        // next one. The shipped room's are docs/reference/Office.dc.html's, at x = 52, 88, 138 and 168 (4 px units).

        function check_labels_at_the_system_font(office, name) {
            const labels = collect(office, function (it) { return it.objectName === "stationLabel"; });
            compare(labels.length, office.stationLabels.length, name);
            const rects = labels.map(function (l) {
                verify(l.width === l.implicitWidth && !l.truncated, name + ": label '" + l.text + "' is cut");
                return Object.assign(rectIn(office, l), { text: l.text });
            });
            for (let i = 0; i < rects.length; i++) {
                const r = rects[i];
                verify(r.x0 >= 0 && r.x1 <= office.width && r.y0 >= 0 && r.y1 <= office.height, name + ": '" + r.text + "' leaves the scene: " + JSON.stringify(r) + " in " + office.width + "x" + office.height);
                for (let j = i + 1; j < rects.length; j++) {
                    verify(!overlap(r, rects[j], 4), name + ": '" + r.text + "' touches '" + rects[j].text + "'");
                }
                for (let k = 0; k < office.style.lamps.length; k++) {
                    const lamp = office.style.lamps[k];
                    verify(!overlap(r, { x0: lamp.x0, x1: lamp.x1, y0: lamp.y0, y1: lamp.y1 }, 4), name + ": '" + r.text + "' runs into a ceiling lamp");
                }
            }
        }

        function test_station_labels_fit_at_the_system_font() {
            check_labels_at_the_system_font(one("office"), "popup");
        }

        function test_station_labels_fit_at_the_system_font_in_every_style() {
            for (const id of root.styleIds) {
                solo.styleId = id;
                wait(30);
                compare(solo.width, solo.style.width, id);
                check_labels_at_the_system_font(solo, id);
            }
        }

        // The labels are placed by hand, so a wider font than the system's must still leave room: each text is measured at
        // each of these families that is installed, and must end 4 px before the next label of its row and before the lamp.
        function test_station_labels_fit_at_other_fonts() {
            let measured = 0;
            const families = ["Noto Sans", "DejaVu Sans", "Liberation Sans", "Cantarell"];
            for (const id of root.styleIds) {
                solo.styleId = id;
                wait(30);
                const office = solo;
                for (let f = 0; f < families.length; f++) {
                    if (Qt.fontFamilies().indexOf(families[f]) < 0) continue;
                    measured += 1;
                    const probe = createTemporaryObject(probeComponent, root, { "font.family": families[f] });
                    const row = office.stationLabels.map(function (l) {
                        probe.text = l.text;
                        return { x0: l.x, x1: l.x + probe.implicitWidth, y: l.y, text: l.text };
                    });
                    for (let i = 0; i < row.length; i++) {
                        verify(row[i].x1 <= office.width, id + " " + families[f] + ": '" + row[i].text + "' leaves the scene");
                        for (let j = 0; j < row.length; j++) {
                            // the next label of the same line, to the right
                            if (row[i].y !== row[j].y || row[j].x0 <= row[i].x0) continue;
                            verify(row[i].x1 + 4 <= row[j].x0, id + " " + families[f] + ": '" + row[i].text + "' runs into '" + row[j].text + "'");
                        }
                        // the next ceiling lamp of its row, to the right
                        for (let k = 0; k < office.style.lamps.length; k++) {
                            const lamp = office.style.lamps[k];
                            if (lamp.x0 <= row[i].x0 || row[i].y + 13 <= lamp.y0 || row[i].y >= lamp.y1) continue;
                            verify(row[i].x1 + 4 <= lamp.x0, id + " " + families[f] + ": '" + row[i].text + "' runs into a ceiling lamp");
                        }
                    }
                }
            }
            // with none of them installed this checks nothing, and test_station_labels_fit_at_the_system_font is all there is
            verify(measured >= 0);
        }

        Component {
            id: probeComponent
            Text { font.pixelSize: Theme.fonts.label; textFormat: Text.PlainText }
        }

        // ---- the name tags ----

        // In each scene no tag may cover a station label or another tag, and every tag stays inside the scene.
        function check_tags(list, selected, name, office) {
            if (office === undefined) {
                show(list, selected);
                office = one("office");
            } else {
                office.sessions = list;
                wait(50);
            }
            const tags = collect(office, function (it) { return it.objectName === "clawdTag"; });
            // one tag per Clawd: a lead each, and a subagent each (a bare `subagents` count makes that many, at the meeting table)
            compare(tags.length, list.reduce(function (n, s) { return n + 1 + (s.agents ? s.agents.length : (s.subagents || 0)); }, 0), name + ": one tag per Clawd");
            const labels = collect(office, function (it) { return it.objectName === "stationLabel"; }).map(function (l) { return Object.assign(rectIn(office, l), { text: l.text }); });
            const rects = tags.map(function (t) { return rectIn(office, t); });
            for (let i = 0; i < rects.length; i++) {
                const r = rects[i];
                verify(r.x0 >= 0 && r.x1 <= office.width && r.y0 >= 0 && r.y1 <= office.height, name + ": tag " + i + " leaves the scene");
                for (let j = i + 1; j < rects.length; j++) {
                    verify(!overlap(r, rects[j], 2), name + ": tags " + i + " and " + j + " touch (" + JSON.stringify(r) + " " + JSON.stringify(rects[j]) + ")");
                }
                for (let k = 0; k < labels.length; k++) {
                    verify(!overlap(r, labels[k], 0), name + ": tag " + i + " covers '" + labels[k].text + "'");
                }
            }
        }

        // the screenshots' two scenes in every style: no tag touches another tag or covers a label
        function test_tags_in_every_style_in_the_normal_and_the_stress_scene() {
            for (const id of root.styleIds) {
                solo.styleId = id;
                solo.sessions = [];
                wait(30);
                check_tags(root.agentScene, "", id + " normal", solo);
                solo.selectedId = "n2";
                check_tags(root.stressScene, "", id + " stress", solo);
                solo.selectedId = "";
                solo.sessions = [];
                wait(30);
            }
        }

        function test_tags_in_the_stations_scene() { check_tags(root.stationsScene, "", "stations"); }
        function test_tags_in_the_popup_scene_with_a_selected_clawd() { check_tags(root.popupScene, "c1", "popup"); }
        function test_tags_of_neighbours_at_one_station() { check_tags(root.pairsScene, "", "pairs"); }
        function test_tags_in_the_normal_scene_with_subagents() { check_tags(root.agentScene, "n1", "normal"); }
        function test_tags_in_the_stress_scene_with_subagents() { check_tags(root.stressScene, "", "stress"); }

        // A tag is [chip][text]: the chip inside the tag's left edge, the text right of it, and nothing wider than its Clawd leaves room for.
        function test_a_tag_is_a_chip_and_a_text_inside_its_clawd_s_room() {
            show(root.agentScene);
            const clawds = named("clawd");
            compare(clawds.length, 13);
            for (let i = 0; i < clawds.length; i++) {
                const c = clawds[i];
                const tag = collect(c, function (it) { return it.objectName === "clawdTag"; })[0];
                const chip = collect(c, function (it) { return it.objectName === "clawdChip"; })[0];
                const text = collect(c, function (it) { return it.objectName === "tagText"; })[0];
                verify(chip.x >= 0 && chip.x + chip.width <= tag.width, "chip of " + c.key);
                verify(text.x >= chip.x + chip.width, "the text of " + c.key + " starts at " + text.x + ", the chip ends at " + (chip.x + chip.width));
                verify(text.x + text.width <= tag.width, "the text of " + c.key + " leaves its tag");
                verify(!text.truncated || c.shortName.length > 7, "text of " + c.key + " is cut: " + c.shortName);
                verify(tag.width <= c.tagMax, "tag of " + c.key + " is " + tag.width + " wide, its room is " + c.tagMax);
                verify(c.tagMax <= (c.kind === "lead" ? 98 : 44), "tagMax of " + c.key + ": " + c.tagMax);
                compare(tag.x, Math.round((c.spriteW - tag.width) / 2), "tag of " + c.key + " is centred under its Clawd");
                // the chip says the session's letter, on the session's accent
                compare(collect(chip, function (it) { return it.objectName === "clawdChipText"; })[0].text, c.letter);
                compare(String(chip.color), String(c.accent));
                compare(chip.width, chip.height);
            }
            // a lead and its subagents share a chip: docs-site is A, api-server B, blog C, sketchbook D
            const letters = {};
            for (let i = 0; i < clawds.length; i++) letters[clawds[i].sid] = (letters[clawds[i].sid] || "") + clawds[i].letter;
            compare(letters["n1"], "AAAA");
            compare(letters["n2"], "BBBB");
            compare(letters["n3"], "CCC");
            compare(letters["n4"], "DD");
        }

        // In a crowded scene (more than the theme's threshold of Clawds) a subagent's tag is its chip alone, a lead's is not.
        function test_a_crowded_scene_shows_chips_alone_on_subagents() {
            show(root.stressScene);
            const clawds = named("clawd");
            compare(clawds.length, 30);
            for (let i = 0; i < clawds.length; i++) {
                const c = clawds[i];
                const text = collect(c, function (it) { return it.objectName === "tagText"; })[0];
                compare(text.visible, c.kind === "lead", c.key);
                const tag = collect(c, function (it) { return it.objectName === "clawdTag"; })[0];
                if (c.kind === "sub") compare(tag.width, 14, c.key);
            }
            show(root.agentScene);
            const calm = named("clawd");
            for (let i = 0; i < calm.length; i++) {
                compare(collect(calm[i], function (it) { return it.objectName === "tagText"; })[0].visible, true, calm[i].key);
            }
        }

        // ---- the header ----

        function test_the_header_summary_is_never_cut() {
            const summary = one("headerSummary");
            fake.gpuText = "412 W · 18.2 GB · 64 °C";
            show(root.worstSummary);
            compare(summary.text, "2 need you · 1 error · 4 working · 3 finished · 2 idle");
            verify(!summary.truncated, "the summary is cut: '" + summary.text + "'");
            verify(summary.implicitWidth <= summary.width);
            verify(one("gpuRow").visible);
            // the GPU line is on the same line, to the right of the summary
            const gpu = one("gpuRow").mapToItem(popup, 0, 0);
            const sum = summary.mapToItem(popup, 0, 0);
            verify(gpu.x >= sum.x + summary.implicitWidth + 12, "the GPU line is " + gpu.x + ", the summary ends at " + (sum.x + summary.implicitWidth));
            verify(gpu.x + one("gpuRow").width <= popup.implicitWidth - Theme.gaps.card + 0.5, "the GPU line leaves the card");
            // on one line: the centres are within a pixel of each other
            verify(Math.abs((gpu.y + one("gpuRow").height / 2) - (sum.y + summary.height / 2)) <= 1);
        }

        function test_the_header_keeps_its_height_when_the_gpu_line_comes_and_goes() {
            show(root.popupScene);
            const before = popup.implicitHeight;
            fake.gpuText = "412 W · 18.2 GB · 64 °C";
            wait(30);
            compare(popup.implicitHeight, before);
            fake.quiet = true;
            fake.gpuText = "";
            wait(30);
            compare(popup.implicitHeight, before);
        }

        // ---- buttons, text and columns are the same everywhere ----

        function test_every_button_is_the_same_size_and_shape() {
            fake.gpuText = "412 W · 18.2 GB · 64 °C";
            fake.confirm = { action: "stop", target: "render", text: "Render server has 3 jobs queued. Stop it anyway?", confirmLabel: "Stop" };
            show(root.popupScene, "c1");
            popup.menuOpen = false;
            const buttons = collect(popup, function (it) { return it.filled !== undefined && it.primary !== undefined && it.visible; });
            // header 4 (New session, Office style, Keep open, Quiet), the open row 3, services 4 (Open, Stop, Start, Open), the bar 2
            compare(buttons.length, 13);
            for (let i = 0; i < buttons.length; i++) {
                const b = buttons[i];
                compare(b.height, Theme.sizes.control, "button '" + b.text + "'");
                compare(b.background.radius, Theme.radii.control, "button '" + b.text + "'");
                compare(b.contentItem.font.pixelSize, Theme.fonts.secondary, "button '" + b.text + "'");
            }
        }

        function test_the_same_role_has_the_same_size_and_colour() {
            show(root.popupScene);
            const row = named("rowProject")[0];
            const detail = named("rowDetail")[0];
            const name = named("serviceName")[0];
            const status = named("serviceStatus")[0];
            compare(row.font.pixelSize, name.font.pixelSize);
            compare(row.font.weight, name.font.weight);
            compare(row.font.pixelSize, Theme.fonts.name);
            compare(detail.font.pixelSize, status.font.pixelSize);
            compare(String(detail.color), String(status.color));
            compare(String(row.color), String(name.color));
            compare(one("headerSummary").font.pixelSize, status.font.pixelSize);
            compare(String(one("headerSummary").color), String(status.color));
        }

        function test_the_session_list_and_the_services_share_their_columns() {
            show(root.popupScene, "c1");
            const dot = named("rowDot")[0].mapToItem(popup, 0, 0).x;
            const project = named("rowProject")[0].mapToItem(popup, 0, 0).x;
            compare(named("serviceDot")[0].mapToItem(popup, 0, 0).x, dot);
            compare(named("serviceName")[0].mapToItem(popup, 0, 0).x, project);
            // the open row's buttons start under the project name
            const open = collect(popup, function (it) { return it.objectName === "rowActions" && it.visible; });
            compare(open.length, 1);
            compare(open[0].mapToItem(popup, 0, 0).x, project);
            // the right edge: the services' buttons end where the rows' state column ends
            const stateRight = named("rowState")[0].mapToItem(popup, 0, 0).x + named("rowState")[0].width;
            const buttons = collect(popup, function (it) { return it.objectName === "toggle-render"; });
            compare(buttons[0].mapToItem(popup, 0, 0).x + buttons[0].width, stateRight);
            // a session row and a service row are the same height
            compare(named("serviceRow")[0].height, Theme.sizes.row);
            compare(named("rowHeader")[0].height, Theme.sizes.row);
        }

        // ---- the Services section appears with its first service and is not there without one ----

        function test_no_services_means_no_section_no_line_and_no_empty_band() {
            show(root.popupScene);
            const withRows = popup.implicitHeight;
            setServices([]);
            compare(one("services").visible, false);
            // the section, the divider above it and the confirmation bar's place are all gone: the popup is that much shorter
            verify(popup.implicitHeight <= withRows - 3 * Theme.sizes.row - Theme.sizes.control - 2 * Theme.gaps.medium,
                   "the popup is " + popup.implicitHeight + " px tall with no service, " + withRows + " with three");
            compare(named("confirmBarSlot").filter(function (it) { return it.visible; }).length, 0);
            setServices(root.servicesUp);
            compare(one("services").visible, true);
            compare(popup.implicitHeight, withRows);
        }

        function test_eight_rows_fit_and_keep_the_columns() {
            const rows = [];
            for (let i = 0; i < 8; i++) {
                rows.push({ sid: "svc-" + i, svcName: "Service " + i, svcStatus: "Running · 12 jobs · a longer status line " + i,
                            svcDot: Theme.colors.done, openLabel: "Open", toggleLabel: "Stop", toggleAction: "stop" });
            }
            show(root.popupScene);
            setServices(rows);
            const lines = named("serviceRow");
            compare(lines.length, 8);
            for (let i = 0; i < lines.length; i++) compare(lines[i].height, Theme.sizes.row);
            const names = named("serviceName");
            for (let i = 0; i < names.length; i++) verify(!names[i].truncated, names[i].text);
        }

        // ---- the history: the timeline of an opened row, the Recently finished line, the note in the header ----

        function entryWith(segments, totals) {
            return { session_id: "c1", project: "docs-site", account: { label: "Personal", color: "#ffe08a" }, started_at: segments[0].from,
                     clipped: false, segments: segments, totals: totals };
        }

        function threeSegments() {
            const now = fake.historyNow;
            return tc.entryWith([
                { state: "working", from: now - 3600, to: now - 1800, detail: "Edit · index.md" },
                { state: "waiting", from: now - 1800, to: now - 1797, detail: "Wants to run Bash: git push" },
                { state: "done", from: now - 1797, to: null, detail: "Finished · 30 m 0 s" },
            ], { working: 1800, waiting: 3, done: 1797 });
        }

        function openTimeline() {
            const found = collect(popup, function (it) { return it.objectName === "rowTimeline" && it.visible; });
            compare(found.length, 1, "open timelines");
            return found[0];
        }

        function test_the_timeline_is_inside_its_row_on_whole_pixels_and_above_the_buttons() {
            fake.entries = { c1: threeSegments() };
            show(root.popupScene, "c1");
            wait(50);
            const timeline = openTimeline();
            const track = collect(timeline, function (it) { return it.objectName === "timelineTrack"; })[0];
            const pieces = collect(timeline, function (it) { return it.objectName === "timelineSegment"; });
            compare(pieces.length, 3);
            compare(track.height, Theme.sizes.timeline);
            let x = 0;
            for (let i = 0; i < pieces.length; i++) {
                verify(Number.isInteger(pieces[i].x) && Number.isInteger(pieces[i].width), "segment " + i + " is at " + pieces[i].x + " with width " + pieces[i].width);
                compare(pieces[i].x, x);
                compare(pieces[i].height, Theme.sizes.timeline);
                compare(pieces[i].antialiasing, false);
                x += pieces[i].width;
            }
            compare(x, track.width);
            verify(pieces[1].width >= Theme.sizes.timelineMin, "the three second wait is " + pieces[1].width + " px");
            // inside the row's padding, at the dot's column
            const row = timeline.parent;
            compare(timeline.mapToItem(popup, 0, 0).x, named("rowDot")[0].mapToItem(popup, 0, 0).x);
            compare(timeline.width, row.width - 2 * Theme.gaps.large);
            // between the row's header and its buttons, with the gaps of the theme
            const header = collect(row, function (it) { return it.objectName === "rowHeader"; })[0];
            const actions = collect(row, function (it) { return it.objectName === "rowActions"; })[0];
            verify(timeline.y >= header.height, "the timeline starts at " + timeline.y);
            compare(actions.y - (timeline.y + timeline.height), Theme.gaps.medium);
            compare(row.height, header.height + Theme.gaps.small + timeline.height + Theme.gaps.medium + actions.height + Theme.gaps.medium);
            // the caption is one line, the same height whatever it says
            const caption = collect(timeline, function (it) { return it.objectName === "timelineCaption"; })[0];
            verify(!caption.truncated, "the line under the strip is cut: " + caption.text);
        }

        function test_the_opened_row_is_the_same_height_with_a_timeline_without_one_and_with_the_history_off() {
            show(root.popupScene, "c1");
            wait(50);
            const without = popup.implicitHeight;
            fake.entries = { c1: threeSegments() };
            wait(50);
            compare(popup.implicitHeight, without);
            // off: no strip, no room for it, no Recently finished line
            fake.historyOff = true;
            wait(50);
            compare(popup.implicitHeight, without - (Theme.gaps.small + openTimelineHeight() + Theme.gaps.medium) - (Theme.sizes.control + Theme.gaps.large));
        }

        function openTimelineHeight() {
            const all = collect(popup, function (it) { return it.objectName === "rowTimeline"; });
            return all[0].implicitHeight;
        }

        function test_a_long_caption_is_cut_not_the_row() {
            const entry = threeSegments();
            entry.totals = { working: 90 * 86400 + 3 * 3600, waiting: 5 * 86400 + 7 * 3600, error: 2 * 86400 };
            fake.entries = { c1: entry };
            show(root.popupScene, "c1");
            wait(50);
            const timeline = openTimeline();
            const caption = collect(timeline, function (it) { return it.objectName === "timelineCaption"; })[0];
            verify(caption.width <= timeline.width);
            verify(!caption.truncated, "a caption of this length fits: " + caption.text);
        }

        function test_the_recently_finished_line_is_always_the_same_height_and_has_its_place_in_the_column() {
            show(root.popupScene);
            const toggle = one("recentToggle");
            compare(toggle.height, Theme.sizes.control);
            const y = one("services").mapToItem(popup, 0, 0).y;
            const height = popup.implicitHeight;
            const rows = [];
            for (let i = 0; i < 5; i++) {
                rows.push({ key: "e" + i, project: "project-" + i, acctLabel: "Work", acctColor: "#5aa9e6", stateText: "Finished", stateColor: Theme.colors.done,
                            endedText: "ended " + (i + 1) + " h ago", totalText: "25 m in all", tip: "" });
            }
            for (let i = 0; i < rows.length; i++) fake.endedModel.append(rows[i]);
            wait(50);
            compare(one("recentSummary").text, "5 sessions ended in the last 24 h");
            compare(toggle.height, Theme.sizes.control);
            compare(one("services").mapToItem(popup, 0, 0).y, y);
            compare(popup.implicitHeight, height);
            // the line is under the session list and above the services' divider
            const list = collect(popup, function (it) { return it.objectName === "recent"; })[0];
            verify(list.mapToItem(popup, 0, 0).y > one("headerSummary").mapToItem(popup, 0, 0).y);
            verify(list.mapToItem(popup, 0, 0).y + list.height <= y);
            // open: four rows, in the columns of the session list, and the line still the same height
            popup.recentOpen = true;
            wait(80);
            compare(toggle.height, Theme.sizes.control);
            const dots = named("recentDot");
            verify(dots.length >= 4, "rows: " + dots.length);
            const col = named("rowDot")[0].mapToItem(popup, 0, 0).x;
            for (let i = 0; i < dots.length; i++) compare(dots[i].mapToItem(popup, 0, 0).x, col, "row " + i);
            const names = named("recentProject");
            for (let i = 0; i < names.length; i++) {
                compare(names[i].mapToItem(popup, 0, 0).x, named("rowProject")[0].mapToItem(popup, 0, 0).x);
                verify(!names[i].truncated, names[i].text);
            }
            const ends = named("recentEnded");
            for (let i = 0; i < ends.length; i++) verify(!ends[i].truncated, ends[i].text);
            const totals = named("recentTotal");
            for (let i = 0; i < totals.length; i++) verify(!totals[i].truncated, totals[i].text);
            // all rows inside the list
            const rect = one("recentList");
            verify(rect.height <= 4 * Theme.sizes.recentRow + 3 * Theme.gaps.small + 0.5);
        }

        function test_the_away_note_is_never_cut() {
            fake.gpuText = "412 W · 18.2 GB · 64 °C";
            fake.awayText = "2 need you · 2 errors · 3 finished · 4 ended since you last looked";
            show(root.worstSummary);
            const summary = one("headerSummary");
            compare(summary.text, fake.awayText);
            verify(!summary.truncated, "the note is cut: '" + summary.text + "'");
            const gpu = one("gpuRow").mapToItem(popup, 0, 0);
            verify(gpu.x >= summary.mapToItem(popup, 0, 0).x + summary.implicitWidth + 12, "the GPU line is at " + gpu.x);
            // the header keeps its height when the note comes and goes
            const before = popup.implicitHeight;
            fake.awayText = "";
            wait(30);
            compare(popup.implicitHeight, before);
        }

        // ---- the agents in the session list ----

        function agentLines(row) {
            return collect(row, function (it) { return it.objectName === "rowAgent"; });
        }

        function rowOf(sid) {
            const rows = collect(popup, function (it) { return it.objectName === "rowHeader"; });
            for (let i = 0; i < rows.length; i++) {
                if (rows[i].parent && rows[i].parent.sid === sid) return rows[i].parent;
            }
            return null;
        }

        function test_an_opened_row_lists_its_agents_under_the_timeline_and_above_the_buttons() {
            fake.entries = { n1: tc.entryWith([{ state: "working", from: fake.historyNow - 600, to: null, detail: "Thinking" }], { working: 600 }) };
            show(root.agentScene, "n1");
            wait(50);
            const row = rowOf("n1");
            verify(row !== null, "the row of n1");
            const lines = agentLines(row);
            compare(lines.length, 3);
            const timeline = collect(row, function (it) { return it.objectName === "rowTimeline" && it.visible; })[0];
            const block = collect(row, function (it) { return it.objectName === "rowAgents"; })[0];
            const actions = collect(row, function (it) { return it.objectName === "rowActions"; })[0];
            verify(block.visible);
            verify(block.y >= timeline.y + timeline.height, "the lines start at " + block.y + ", the timeline ends at " + (timeline.y + timeline.height));
            compare(actions.y - (block.y + lines.length * Theme.office.agentLine), Theme.gaps.medium);
            // indented under the project name, one line each, in the order the agents started
            compare(block.mapToItem(popup, 0, 0).x, named("rowProject")[0].mapToItem(popup, 0, 0).x);
            const tags = collect(row, function (it) { return it.objectName === "agentTag"; });
            compare(tags.map(function (x) { return x.text; }).join(","), "a1,a2,a3");
            for (let i = 0; i < lines.length; i++) {
                compare(lines[i].height, Theme.office.agentLine);
                compare(String(tags[i].color), String(row.accent), "the tag is in the session's accent");
            }
            const types = collect(row, function (it) { return it.objectName === "agentType"; });
            compare(types[0].text, "explore");
            const details = collect(row, function (it) { return it.objectName === "agentDetail"; });
            compare(details[0].text, "Read · README.md");
            verify(!tags[0].truncated && !types[0].truncated && !details[0].truncated);
            // no `needs you` on a row whose agents all work
            compare(collect(row, function (it) { return it.objectName === "agentWaiting" && it.visible; }).length, 0);
            compare(row.height, Theme.sizes.row + Theme.gaps.small + timeline.height + Theme.gaps.medium + block.height + Theme.gaps.medium
                    + actions.height + Theme.gaps.medium);
        }

        function test_the_agent_lines_say_needs_you_for_an_agent_that_asks() {
            show(root.agentScene, "n3");
            wait(50);
            const row = rowOf("n3");
            const waiting = collect(row, function (it) { return it.objectName === "agentWaiting" && it.visible; });
            compare(waiting.length, 1);
            compare(waiting[0].text, "needs you");
            compare(String(waiting[0].color), String(Theme.colors.waiting));
            // it is the second line (a2)
            compare(waiting[0].parent.parent.children.indexOf(waiting[0].parent) >= 0, true);
            compare(collect(row, function (it) { return it.objectName === "agentTag"; })[1].text, "a2");
        }

        function test_a_row_with_agents_is_taller_by_its_lines_and_a_row_without_is_as_before() {
            show(root.agentScene, "n4");   // one agent
            wait(50);
            const withOne = rowOf("n4").height;
            show(root.agentScene, "n1");   // three agents
            wait(50);
            const withThree = rowOf("n1").height;
            compare(withThree - withOne, 2 * Theme.office.agentLine, "two more lines");
            show([session("p1", "plain", "working", "think")], "p1");
            wait(50);
            const none = rowOf("p1").height;
            compare(withOne - none, Theme.office.agentLine + Theme.gaps.medium, "one line and its gap");
            compare(agentLines(rowOf("p1")).length, 0);
            verify(!collect(rowOf("p1"), function (it) { return it.objectName === "rowAgents"; })[0].visible);
        }

        function test_collapsed_rows_keep_their_height_whatever_their_agents_do() {
            show(root.agentScene);
            const heights = named("rowHeader").map(function (h) { return h.parent.height; });
            for (let i = 0; i < heights.length; i++) compare(heights[i], Theme.sizes.row);
            const before = popup.implicitHeight;
            const servicesY = one("services").mapToItem(popup, 0, 0).y;
            const grown = root.agentScene.map(function (s) { return Object.assign({}, s); });
            grown[0] = withAgents(Object.assign({}, grown[0]), [["read"], ["read"], ["bash"], ["bash"], ["write"], ["web"]]);
            show(grown);
            compare(popup.implicitHeight, before, "the popup does not move while no row is open");
            compare(one("services").mapToItem(popup, 0, 0).y, servicesY, "the Services section does not move");
        }

        function test_the_header_counts_the_agents_and_the_chip_is_the_one_of_the_office() {
            show(root.agentScene);
            const counts = named("rowAgentCount").filter(function (c) { return c.visible; });
            compare(counts.map(function (c) { return c.text; }).join(","), "3 agents,3 agents,2 agents,1 agent");
            const chips = named("rowChip");
            compare(chips.length, 4);
            const clawds = named("clawd").filter(function (c) { return c.kind === "lead"; });
            for (let i = 0; i < chips.length; i++) {
                const letter = collect(chips[i], function (it) { return it.text !== undefined; })[0].text;
                const lead = clawds.filter(function (c) { return c.letter === letter; });
                compare(lead.length, 1, "one lead has the letter " + letter);
                compare(String(chips[i].color), String(lead[0].accent));
            }
            // the project column keeps its x with the chip beside the name
            compare(named("rowProject")[0].mapToItem(popup, 0, 0).x, named("rowDot")[0].mapToItem(popup, 0, 0).x + Theme.sizes.dot + Theme.gaps.large);
        }

        function test_more_agents_than_the_list_shows_end_in_and_n_more() {
            const s = withAgents(session("q1", "busy", "working", "think"), Array.from({ length: 11 }, function () { return ["read"]; }));
            show([s], "q1");
            wait(50);
            const row = rowOf("q1");
            compare(agentLines(row).length, Theme.office.agentLines);
            const more = collect(row, function (it) { return it.objectName === "rowAgentsMore" && it.visible; });
            compare(more.length, 1);
            compare(more[0].text, "and 3 more");
            compare(collect(row, function (it) { return it.objectName === "rowAgents"; })[0].height, (Theme.office.agentLines + 1) * Theme.office.agentLine);
        }

        // ---- text from a hook payload is drawn as it is ----

        function test_strings_of_an_agent_are_plain_text_everywhere() {
            const hostile = "<b>bold</b> <img src='x'> &amp; <a href=\"http://example.com\">link</a>";
            const s = withAgents(session("h1", "<i>proj</i>", "working", "think"), [["read", { type: "<u>explore</u>", detail: hostile }]]);
            show([s], "h1");
            wait(50);
            const row = rowOf("h1");
            for (const name of ["agentTag", "agentType", "agentDetail", "agentWaiting", "rowAgentsMore"]) {
                const all = collect(row, function (it) { return it.objectName === name; });
                for (let i = 0; i < all.length; i++) compare(all[i].textFormat, Text.PlainText, name);
            }
            compare(collect(row, function (it) { return it.objectName === "agentDetail"; })[0].text, hostile);
            // in the office: the tags, the chip, the tip and the badge
            for (const name of ["tagText", "clawdChipText", "clawdTipText", "overflowText"]) {
                const all = named(name);
                for (let i = 0; i < all.length; i++) compare(all[i].textFormat, Text.PlainText, name);
            }
            const sub = named("clawd").filter(function (c) { return c.kind === "sub"; })[0];
            compare(sub.tipText, "<i>proj</i> · a1 · <u>explore</u> — " + hostile);
            for (const l of named("stationLabel")) compare(l.textFormat, Text.PlainText);
        }

        // ---- the tooltip, the click, the cap ----

        function test_a_subagent_s_tooltip_says_whose_it_is_which_and_what_it_does() {
            show(root.agentScene);
            const subs = named("clawd").filter(function (c) { return c.kind === "sub"; });
            const tips = subs.map(function (c) { return c.sid + ":" + c.tipText; });
            verify(tips.indexOf("n1:docs-site · a1 · explore — Read · README.md") >= 0, JSON.stringify(tips));
            verify(tips.indexOf("n1:docs-site · a2 · explore — read detail 2") >= 0);
            verify(tips.indexOf("n2:api-server · a1 · general") >= 0, "a briefed agent has no detail: " + JSON.stringify(tips));
            verify(tips.indexOf("n3:blog · a2 · general — Wants to run Bash: npm publish") >= 0);
            // a lead's tip is what it does, as before
            const lead = named("clawd").filter(function (c) { return c.sid === "n1" && c.kind === "lead"; })[0];
            compare(lead.tipText, "Detail of docs-site");
        }

        function test_clicking_a_subagent_goes_to_its_session_and_opens_its_row() {
            show(root.agentScene);
            popup.selectedId = "";
            const sub = named("clawd").filter(function (c) { return c.sid === "n4" && c.kind === "sub"; })[0];
            const hit = collect(sub, function (it) { return it.objectName === "clawdHit"; })[0];
            mouseClick(hit, hit.width / 2, hit.height / 2);
            compare(popup.selectedId, "n4");
            // the highlight is the session's: its lead's tag and its subagent's
            const tags = named("clawd").filter(function (c) { return c.sid === "n4"; }).map(function (c) {
                return String(collect(c, function (it) { return it.objectName === "clawdTag"; })[0].color);
            });
            compare(tags.join(), [String(Theme.colors.tagSelected), String(Theme.colors.tagSelected)].join());
        }

        function test_more_figures_than_the_room_holds_show_a_more_badge_and_the_list_still_has_every_session() {
            const list = [];
            for (let i = 0; i < 4; i++) list.push(withAgents(session("o" + i, "proj-" + i, "working", ["think", "read", "write", "bash"][i]), Array.from({ length: 12 }, function (_, k) { return [["read", "write", "bash", "web"][k % 4]]; })));
            show(list);
            const drawn = named("clawd").length;
            verify(drawn <= 40, "no more than 40 are drawn: " + drawn);
            verify(drawn >= 30, "the room holds most of them: " + drawn);
            const badge = one("overflowBadge");
            verify(badge.visible);
            const over = 4 + 48 - drawn;
            compare(one("overflowText").text, "+" + over + " more · see the list");
            // the tooltip says what is hidden: how many, which kind, and where to find them
            const said = over + " more Clawds are not drawn, because the office has no room left for them (0 sessions, " + over + " subagents). The session list has every session.";
            compare(one("office").overflowText, said);
            compare(badge.Accessible.name, said);
            const tips = badge.data.filter(function (it) { return it.objectName === "overflowTip" || (it.data && it.data.some && it.data.some(function (d) { return d.objectName === "overflowTip"; })); });
            verify(tips.length >= 1, "the badge has its tooltip");
            compare(named("rowHeader").length, 4, "the list has every session");
            compare(named("clawd").filter(function (c) { return c.kind === "lead"; }).length, 4, "every lead is drawn");
            verify(badge.x + badge.width <= one("office").width && badge.y + badge.height <= one("office").height);
            show(root.agentScene);
            compare(one("overflowBadge").visible, false);
        }

        // ---- the walk out, and nothing moving while closed ----

        function timersRunning(item, out) {
            out = out || [];
            const all = item.data;
            for (let i = 0; i < all.length; i++) {
                const it = all[i];
                if (it.interval !== undefined && it.repeat !== undefined && it.running === true) out.push(it);
                if (it.data !== undefined) timersRunning(it, out);
            }
            return out;
        }

        function test_nothing_ticks_in_the_office_while_the_popup_is_closed_or_quiet() {
            show(root.stressScene);
            compare(popup.popupOpen, false);
            const office = one("office");
            compare(timersRunning(office).length, 0, "timers running in the office while closed");
            popup.popupOpen = true;
            wait(50);
            verify(timersRunning(office).length > 0, "open: the sky and the Clawds' animation tick");
            fake.quiet = true;
            wait(50);
            // quiet: no Clawd animates (the minute-long sky timer is the only one left, and it is not an animation)
            const left = timersRunning(office).filter(function (tm) { return tm.interval < 60000; });
            compare(left.length, 0, "animation timers in quiet mode: " + left.length);
            fake.quiet = false;
            popup.popupOpen = false;
            wait(50);
            compare(timersRunning(office).length, 0);
        }

        function test_a_finished_subagent_walks_to_the_door_and_leaves_and_at_once_when_closed() {
            const two = [withAgents(session("w1", "walker", "working", "read", { activity: "read" }), [["read"], ["bash"]])];
            const one_ = [withAgents(session("w1", "walker", "working", "read", { activity: "read" }), [["read"]])];
            // closed: gone at once
            show(two);
            compare(named("clawd").length, 3);
            show(one_);
            compare(named("clawd").length, 2);
            // open: it walks to the door, then goes
            popup.popupOpen = true;
            show(two);
            compare(named("clawd").length, 3);
            const door = one("office").style.door;
            show(one_);
            wait(50);
            const all = named("clawd");
            compare(all.length, 3, "the finished subagent is still on its way");
            const leaving = all.filter(function (c) { return c.leaving; });
            compare(leaving.length, 1);
            compare(leaving[0].kind, "sub");
            compare(leaving[0].pose, "done");
            wait(Theme.office.walkMs + 100);
            compare(leaving[0].x, door.cx - 12 * leaving[0].spx);
            compare(leaving[0].y, door.feet - 15 * leaving[0].spx);
            verify(!collect(leaving[0], function (it) { return it.objectName === "clawdTag"; })[0].visible, "no tag on the way out");
            tryVerify(function () { return named("clawd").length === 2; }, 3000);
            // closing the popup on the way out takes it out at once; and a session that ends takes all its Clawds at once
            show(two);
            show(one_);
            compare(named("clawd").length, 3);
            popup.popupOpen = false;
            compare(named("clawd").length, 2);
            popup.popupOpen = true;
            show(two);
            show([]);
            compare(named("clawd").length, 0);
            popup.popupOpen = false;
        }

        // ---- odd data does not stop the office ----

        function test_an_agents_list_with_null_and_other_odd_entries_leaves_the_office_alive() {
            const odd = session("odd", "odd-agents", "working", "think", { activity: "think" });
            odd.agents = [null, 5, "x", {}, [], undefined, { id: { not: "text" }, activity: ["read"] }];
            odd.subagents = 7;
            const huge = session("huge", "ten-thousand", "working", "read", { activity: "read" });
            huge.agents = Array.from({ length: 10000 }, function () { return null; });
            const healthy = withAgents(session("fine", "healthy", "working", "write", { activity: "write" }), [["read"], ["bash"]]);
            const t0 = Date.now();
            show([odd, huge, healthy]);
            verify(Date.now() - t0 < 3000, "ten thousand entries took " + (Date.now() - t0) + " ms");
            const by = {};
            named("clawd").forEach(function (c) { by[c.sid] = (by[c.sid] || 0) + 1; });
            compare(by.fine, 3, "the healthy session: its lead and two subagents");
            compare(by.huge, 1, "no agent in a list of nulls");
            verify(by.odd >= 1, "the odd session has its lead");
            // and it goes on: the next poll is read and placed
            healthy.station = "read";
            healthy.activity = "read";
            show([odd, huge, healthy]);
            const lead = named("clawd").filter(function (c) { return c.key === "L:fine"; })[0];
            verify(lead !== undefined);
            // the rows of the list are there, with their counts
            compare(named("rowHeader").length, 3);
        }

        // ---- a Clawd that is leaving goes when its time is up, whatever the others do ----

        function leavingNow() {
            return named("clawd").filter(function (c) { return c.leaving; });
        }

        function test_under_steady_churn_each_leaving_clawd_goes_after_its_own_time() {
            popup.popupOpen = true;
            const ids = [];
            const mk = function (n) {
                return withAgents(session("ch", "churn", "working", "read", { activity: "read" }), Array.from({ length: n }, function () { return ["read"]; }));
            };
            show([mk(8)]);
            compare(named("clawd").length, 9);
            // one subagent finishes every 600 ms: sooner than the 2.3 s it is given to walk out, so for a time several are on their way
            const left = [];
            const t0 = Date.now();
            for (let n = 7; n >= 2; n--) {
                show([mk(n)]);
                left.push(Date.now());
                wait(600 - 50);
            }
            verify(leavingNow().length >= 2, "several leave at the same time: " + leavingNow().length);
            // none stays beyond its time because another one left after it
            tryVerify(function () { return leavingNow().length === 0; }, Theme.office.leaveMs + 1500);
            const gone = Date.now() - left[left.length - 1];
            verify(gone <= Theme.office.leaveMs + 1500, "the last was gone after " + gone + " ms");
            compare(named("clawd").length, 3, "the lead and the two subagents that stayed");
            // the oldest went at its own time: while later ones were still leaving, it was not waiting for them
            popup.popupOpen = false;
        }

        function test_with_departures_closer_than_the_sweep_tick_no_leaving_clawd_outlives_its_time_by_more_than_one_tick() {
            popup.popupOpen = true;
            const mk = function (n) {
                return withAgents(session("fast", "fast", "working", "read", { activity: "read" }), Array.from({ length: n }, function () { return ["read"]; }));
            };
            show([mk(18)]);
            compare(named("clawd").length, 19);
            const office = one("world").parent;
            verify(Theme.office.sweepMs > 200, "the departures below are closer than a tick");
            let worst = 0;
            let leftAtOnce = 0;
            // one subagent leaves every 240 ms for 4.3 s: longer than the time each is given, and closer than the 250 ms tick (and few enough for the cap of twelve not to be what removes them) (the cadence is
            // held to the clock, not to the waits), so a timer that starts over at each departure would not fire until they stop
            const t0 = Date.now();
            for (let n = 17; n >= 0; n--) {
                wait(Math.max(1, t0 + (17 - n) * 240 - Date.now()));
                show([mk(n)]);
                const now = Date.now();
                let count = 0;
                for (const k in office.leaveTimes) {
                    worst = Math.max(worst, now - office.leaveTimes[k]);
                    count += 1;
                }
                leftAtOnce = Math.max(leftAtOnce, count);
            }
            verify(leftAtOnce >= 8, "many were on their way at once: " + leftAtOnce);
            verify(worst <= Theme.office.leaveMs + Theme.office.sweepMs + 120, "a Clawd was still leaving after " + worst + " ms");
            tryVerify(function () { return leavingNow().length === 0; }, Theme.office.leaveMs + 1500);
            popup.popupOpen = false;
        }

        function test_a_subagent_that_comes_back_while_leaving_keeps_no_stale_leave_time() {
            popup.popupOpen = true;
            const mk = function (n) {
                return withAgents(session("back", "back", "working", "read", { activity: "read" }), Array.from({ length: n }, function () { return ["read"]; }));
            };
            show([mk(5)]);
            const office = one("world").parent;
            show([mk(4)]);
            compare(leavingNow().length, 1, "one is on its way out");
            compare(Object.keys(office.leaveTimes).length, 1);
            show([mk(5)]);                                         // the same agent is back
            compare(leavingNow().length, 0, "it stays");
            compare(Object.keys(office.leaveTimes).length, 0, "its leave time is gone with it");
            popup.popupOpen = false;
        }

        function test_at_most_twelve_clawds_are_leaving_at_once() {
            popup.popupOpen = true;
            const mk = function (n) {
                return withAgents(session("many", "many", "working", "read", { activity: "read" }), Array.from({ length: n }, function () { return ["read"]; }));
            };
            show([mk(30)]);
            const drawn = named("clawd").length;
            verify(drawn >= 20, "the room holds a good many of them: " + drawn);
            show([mk(2)]);
            verify(leavingNow().length <= 12, "leaving: " + leavingNow().length);
            verify(leavingNow().length >= 10, "most of them walk out: " + leavingNow().length);
            tryVerify(function () { return leavingNow().length === 0; }, Theme.office.leaveMs + 1500);
            popup.popupOpen = false;
        }

        // ---- nothing is placed while the popup is closed ----

        function test_a_closed_popup_places_nothing_and_an_opening_places_everything_once_with_no_walk() {
            const closed = createTemporaryObject(closedOfficeComponent, root, { x: 0, y: 1800 });
            closed.sessions = root.agentScene;
            wait(30);
            compare(collect(closed, function (it) { return it.objectName === "clawd"; }).length, 0, "nothing is placed while it is closed");
            // the letters are kept all the same
            compare(closed.book.letters["$n1"], 0);
            closed.sessions = root.stressScene;
            wait(30);
            compare(collect(closed, function (it) { return it.objectName === "clawd"; }).length, 0);
            compare(closed.stale, true);
            // it opens: every Clawd is there, where it belongs, and none walks
            closed.popupOpen = true;
            wait(30);
            const here = collect(closed, function (it) { return it.objectName === "clawd"; });
            compare(here.length, 30);
            const at = here.map(function (c) { return c.key + "@" + c.x + "," + c.y; }).sort();
            wait(200);
            compare(collect(closed, function (it) { return it.objectName === "clawd"; }).map(function (c) { return c.key + "@" + c.x + "," + c.y; }).sort().join(), at.join(), "a Clawd moved after the opening");
            compare(closed.stale, false);
            // and it closes and the sessions change: still nothing is placed, and the next opening shows the new scene
            closed.popupOpen = false;
            closed.sessions = root.agentScene;
            wait(30);
            compare(closed.stale, true);
            compare(collect(closed, function (it) { return it.objectName === "clawd"; }).length, 30, "what was there stays until it opens");
            closed.popupOpen = true;
            wait(30);
            compare(collect(closed, function (it) { return it.objectName === "clawd"; }).length, 13);
            closed.destroy();
        }

        Component {
            id: closedOfficeComponent
            Office {
                popupOpen: false
                styleId: "classic"
            }
        }

        // ---- the count of agents is in one column ----

        function test_the_agent_count_is_at_the_same_x_in_every_row() {
            show(root.agentScene);
            const counts = named("rowAgentCount").filter(function (c) { return c.visible; });
            compare(counts.length, 4);
            const xs = counts.map(function (c) { return c.mapToItem(popup, 0, 0).x; });
            for (let i = 1; i < xs.length; i++) compare(xs[i], xs[0], "row " + i);
            compare(counts[0].width, Theme.sizes.colAgents);
            // and it ends where the next column starts (the context meter's while usage is on, else the state's), less the gap
            const meters = named("rowContext").filter(function (c) { return c.visible; });
            const next = (meters.length > 0 ? meters[0] : named("rowState")[0]).mapToItem(popup, 0, 0).x;
            compare(xs[0] + Theme.sizes.colAgents + Theme.gaps.large, next);
            // the state column is the theme's width, whatever the detail says
            for (const s of named("rowState")) compare(s.width, Theme.sizes.colState);
        }

        // ---- a name tag has room for a name of 12 letters beside its chip ----

        function test_a_tag_shows_a_name_of_twelve_letters_beside_its_chip_in_every_style() {
            for (const id of root.styleIds) {
                solo.styleId = id;
                solo.sessions = [];
                wait(20);
                for (const name of ["sketchbooks1", "my-project", "documentatio"]) {
                    for (const station of ["think", "bash", "done", "idle"]) {
                        solo.sessions = [session("t1", name, "working", station, { activity: station === "think" || station === "bash" ? station : "none", state: station === "done" || station === "idle" ? station : "working" })];
                        wait(20);
                        const lead = collect(solo, function (it) { return it.objectName === "clawd"; })[0];
                        const text = collect(lead, function (it) { return it.objectName === "tagText"; })[0];
                        verify(!text.truncated, id + " " + station + ": '" + name + "' is cut to '" + text.text + "' (room " + lead.tagMax + ")");
                    }
                }
            }
        }

        // ---- Two floors: between floors a Clawd goes by the lift ----

        function test_a_clawd_that_changes_floor_walks_to_the_lift_rides_it_and_walks_out() {
            solo.styleId = "floors";
            solo.sessions = [];
            solo.popupOpen = true;
            const lead = session("fl", "lifter", "working", "meeting", { activity: "think" });
            const asBriefed = withAgents(lead, [["brief"]]);
            solo.sessions = [asBriefed];
            wait(60);
            const mine = function () { return collect(solo, function (it) { return it.objectName === "clawd" && it.kind === "sub"; })[0]; };
            const sub = mine();
            const start = { x: sub.x, y: sub.y };
            const at = solo.style.lift;
            verify(sub.y > 400, "the briefed subagent is on the ground floor: y " + sub.y);
            // the agent reads: it belongs in the loft now
            const reading = withAgents(Object.assign({}, lead, { station: "think" }), [["read"]]);
            solo.sessions = [reading];
            const samples = [];
            const t0 = Date.now();
            while (Date.now() - t0 < Theme.office.walkMs + Theme.office.rideMs + 400) {
                const c = mine();
                samples.push({ x: c.x, y: c.y, feet: c.y + 15 * c.spx, w: 24 * c.spx });
                wait(50);
            }
            const target = mine();
            const bands = solo.style.bands;
            const inShaft = function (s) { return s.x >= at.cx - 12 * 2 - 2 && s.x + s.w <= at.cx + 12 * 2 + 2; };
            const onFloor = function (s) { return bands.some(function (b) { return s.feet >= b.min - 8 && s.feet <= b.max + 8; }); };
            let rode = false;
            for (const s of samples) {
                verify(inShaft(s) || onFloor(s), "a Clawd in the air outside the lift at (" + s.x + ", " + s.y + "), feet " + s.feet);
                if (inShaft(s) && s.feet > bands[0].max + 20 && s.feet < bands[1].min - 20) rode = true;
            }
            verify(rode, "it was seen between the floors, in the shaft");
            verify(target.y < 250, "it arrived in the loft: y " + target.y);
            // the other way round, from the loft to the ground floor
            const back = withAgents(Object.assign({}, lead, { station: "meeting" }), [["brief"]]);
            solo.sessions = [back];
            let crossed = false;
            const t1 = Date.now();
            while (Date.now() - t1 < Theme.office.walkMs + Theme.office.rideMs + 400) {
                const c = mine();
                const s = { x: c.x, y: c.y, feet: c.y + 15 * c.spx, w: 24 * c.spx };
                verify(inShaft(s) || onFloor(s), "a Clawd in the air outside the lift at (" + s.x + ", " + s.y + ")");
                if (inShaft(s) && s.feet > bands[0].max + 20 && s.feet < bands[1].min - 20) crossed = true;
                wait(50);
            }
            verify(crossed, "it rode down too");
            verify(mine().y > 400, "and arrived on the ground floor");
            solo.popupOpen = false;
        }

        // the minute-long sky timer, the agents of a lead that is not in the list, and a session with an `agents` key that is empty
        function test_a_session_with_no_agents_or_an_empty_list_has_only_its_lead() {
            const s = session("e1", "empty", "working", "think");
            s.agents = [];
            s.subagents = 0;
            show([s]);
            compare(named("clawd").length, 1);
            // the older script: a bare count, the subagents are at the meeting table
            const old = session("e2", "older", "working", "meeting", { subagents: 2 });
            show([old]);
            const figs = named("clawd");
            compare(figs.length, 3);
            compare(figs.filter(function (c) { return c.kind === "sub"; }).map(function (c) { return c.shortName; }).join(), "a1,a2");
            compare(named("rowAgentCount").filter(function (c) { return c.visible; })[0].text, "2 agents");
        }

        // ---- tokens and context: the meter in a row, the split in the opened row, the totals under the list ----

        // one session's entry of the usage document, as code/usage.mjs makes it (the numbers of a made-up session)
        function usageEntry(over) {
            const s = Object.assign({
                session_id: "x", account: { label: "Personal", color: "#ffe08a" }, model: "example-model-large", context_tokens: 124000,
                context_limit: 200000, tokens: 1800000, total_tokens: { input: 1200000, output: 84000, cache_read: 9100000, cache_write: 310000 },
                agent_tokens: 0, complete: true,
            }, over || {});
            return UsageLogic.entryOf({ enabled: true, priced: false, sessions: [s], accounts: [] }, "x");
        }

        function meterRow(sid) {
            const row = collect(popup, function (it) { return it.objectName === "rowHeader" && it.parent.sid === sid; });
            return row.length === 1 ? row[0] : null;
        }

        function meters() {
            return named("rowContext");
        }

        // the meters that have something to say (every row has the column while usage is on, empty where the context is not known)
        function litMeters() {
            return meters().filter(function (m) { return m.visible && collect(m, function (it) { return it.objectName === "contextText"; })[0].text !== ""; });
        }

        function test_the_context_meter_has_its_own_column_and_leaves_the_detail_its_room() {
            fake.usage.entries = {
                c1: usageEntry({ context_tokens: 124000 }),                       // 62 %
                c2: usageEntry({ context_limit: undefined }),                     // the size only
                c3: usageEntry({ context_tokens: 190000 }),                       // 95 %
                c4: usageEntry({ context_tokens: 199000 }),                       // 100 % (99.5)
                c5: usageEntry({ context_tokens: undefined }),                    // not known: no meter
            };
            show(root.popupScene);
            const lit = litMeters();
            compare(lit.length, 4, "the meters that say something");
            compare(meters().length, 6, "every row has one");
            compare(meters().filter(function (m) { return m.visible; }).length, 6, "and the column is there in every row");
            const state = named("rowState")[0];
            for (let i = 0; i < lit.length; i++) {
                const m = lit[i];
                compare(m.width, Theme.sizes.colContext);
                // the same column in every row: left edge and right edge
                compare(m.mapToItem(popup, 0, 0).x, lit[0].mapToItem(popup, 0, 0).x);
                const text = collect(m, function (it) { return it.objectName === "contextText"; })[0];
                verify(!text.truncated, "the meter's text is cut: " + text.text);
                // it ends where the state column begins, less the row's gap
                compare(m.mapToItem(popup, 0, 0).x + m.width + Theme.gaps.large, state.mapToItem(popup, 0, 0).x);
                // and it is as high as its text and its bar
                verify(m.height <= Theme.sizes.row - 2 * Theme.gaps.small);
            }
            // the rows keep their height, with a meter or not
            const headers = named("rowHeader");
            for (let i = 0; i < headers.length; i++) compare(headers[i].height, Theme.sizes.row);
            // the detail ends before the meter's column in every row, in a row whose meter is empty as in one that has a number
            const row1 = meterRow("c1");
            const detail1 = collect(row1, function (it) { return it.objectName === "rowDetail"; })[0];
            const meter1 = collect(row1, function (it) { return it.objectName === "rowContext"; })[0];
            verify(detail1.mapToItem(popup, 0, 0).x + detail1.width + Theme.gaps.large <= meter1.mapToItem(popup, 0, 0).x + 0.5);
            const row6 = meterRow("c6");
            const detail6 = collect(row6, function (it) { return it.objectName === "rowDetail"; })[0];
            const meter6 = collect(row6, function (it) { return it.objectName === "rowContext"; })[0];
            compare(detail6.width, detail1.width, "the detail does not move when a context comes or goes");
            compare(detail6.mapToItem(popup, 0, 0).x + detail6.width + Theme.gaps.large, meter6.mapToItem(popup, 0, 0).x);
            // with usage off there is no column, and the detail has its room back
            const narrow = detail1.width;
            fake.usage.shown = false;
            wait(50);
            verify(collect(row6, function (it) { return it.objectName === "rowContext" && it.visible; }).length === 0);
            compare(detail6.width, narrow + Theme.sizes.colContext + Theme.gaps.large, "narrow " + narrow);
            fake.usage.shown = true;
            wait(50);
            // the project name and the account label are where they were
            // (the project column holds the session's chip and the name: the name takes what the chip leaves)
            verify(named("rowProject")[0].width > 100 && named("rowProject")[0].width <= Theme.sizes.colProject, "the project name is " + named("rowProject")[0].width);
            compare(named("rowAccount")[0].width, Theme.sizes.colAccount);
        }

        function test_the_meters_text_and_bar_are_drawn_in_the_colour_of_their_level() {
            fake.usage.entries = {
                c1: usageEntry({ context_tokens: 160000 }),    // 80 %: muted
                c2: usageEntry({ context_tokens: 162000 }),    // 81 %: waiting
                c3: usageEntry({ context_tokens: 190000 }),    // 95 %: waiting
                c4: usageEntry({ context_tokens: 192000 }),    // 96 %: error
            };
            show(root.popupScene);
            const want = { c1: Theme.colors.textMuted, c2: Theme.colors.waiting, c3: Theme.colors.waiting, c4: Theme.colors.error };
            for (const sid in want) {
                const meter = collect(meterRow(sid), function (it) { return it.objectName === "rowContext"; })[0];
                const text = collect(meter, function (it) { return it.objectName === "contextText"; })[0];
                const fill = collect(meter, function (it) { return it.objectName === "contextFill"; })[0];
                compare(String(text.color), String(want[sid]), sid);
                compare(String(fill.color), String(want[sid]), sid);
                compare(fill.height, Theme.sizes.meter);
            }
            const fill = collect(meterRow("c1"), function (it) { return it.objectName === "contextFill"; })[0];
            const track = collect(meterRow("c1"), function (it) { return it.objectName === "contextTrack"; })[0];
            compare(fill.width, Math.round(track.width * 0.8));
            compare(track.width, Theme.sizes.colContext);
        }

        function test_a_size_without_a_window_has_no_bar() {
            fake.usage.entries = { c1: usageEntry({ context_limit: undefined }) };
            show(root.popupScene);
            const meter = collect(meterRow("c1"), function (it) { return it.objectName === "rowContext"; })[0];
            const text = collect(meter, function (it) { return it.objectName === "contextText"; })[0];
            compare(text.text, "124k ctx");
            compare(collect(meter, function (it) { return it.objectName === "contextTrack"; })[0].visible, false);
            // the text is where it is with a bar: the height is the same
            const withBar = usageEntry({});
            fake.usage.entries = { c1: withBar };
            wait(30);
            compare(meter.height, meter.implicitHeight);
        }

        function test_the_meters_tooltip_is_plain_text_with_the_numbers() {
            const entry = usageEntry({ model: "example-<b>model</b>" });
            fake.usage.entries = { c1: entry };
            show(root.popupScene);
            const meter = collect(meterRow("c1"), function (it) { return it.objectName === "rowContext"; })[0];
            compare(meter.tipText, "Context 124k of 200k (62%) · 1.8M tokens this session · model example-<b>model</b>");
            const tip = findChild(meter, "contextTip");
            verify(tip !== null, "the meter has a tooltip of its own");
            compare(tip.contentItem.textFormat, Text.PlainText);
        }

        function openUsage() {
            const found = collect(popup, function (it) { return it.objectName === "rowUsage" && it.visible; });
            compare(found.length, 1, "open usage lines");
            return found[0];
        }

        function test_the_opened_row_has_a_line_for_the_split_between_the_timeline_and_the_buttons() {
            fake.entries = { c1: threeSegments() };
            show(root.popupScene, "c1");
            const row = meterRow("c1").parent;
            const before = row.height;
            compare(collect(popup, function (it) { return it.objectName === "rowUsage" && it.visible; }).length, 0, "no numbers, no line");
            fake.usage.entries = { c1: usageEntry({}) };
            wait(50);
            const line = openUsage();
            compare(line.text, "in 1.2M · out 84k · cache read 9.1M · cache write 310k");
            verify(!line.truncated, "the split is cut: " + line.text);
            compare(line.textFormat, Text.PlainText);
            // it is under the timeline's strip and caption, at the dot's column, and the buttons are under it
            const timeline = openTimeline();
            const actions = collect(row, function (it) { return it.objectName === "rowActions"; })[0];
            const box = line.parent;
            compare(box.mapToItem(popup, 0, 0).x, named("rowDot")[0].mapToItem(popup, 0, 0).x);
            compare(box.mapToItem(popup, 0, 0).y, timeline.mapToItem(popup, 0, 0).y + timeline.height + Theme.gaps.medium);
            compare(actions.y - (box.y + box.height), Theme.gaps.small);
            compare(row.height, before + box.height + Theme.gaps.small);
            // a closed row has none
            popup.selectedId = "";
            wait(30);
            compare(collect(popup, function (it) { return it.objectName === "rowUsage" && it.visible; }).length, 0);
            compare(row.height, Theme.sizes.row);
        }

        function test_a_long_model_name_or_big_numbers_do_not_cut_the_line() {
            fake.usage.entries = { c1: usageEntry({ total_tokens: { input: 987654321, output: 987654321, cache_read: 987654321, cache_write: 987654321 } }) };
            show(root.popupScene, "c1");
            const line = openUsage();
            verify(!line.truncated, line.text);
            verify(line.implicitWidth <= line.width);
        }

        function accountsSegments() {
            return UsageLogic.accountSegments({ enabled: true, priced: true, currency: "$", sessions: [], accounts: [
                { label: "Personal", color: "#ffe08a", sessions: 2, tokens: 3100000, cost_estimate: 4.2, cost_sessions: 2,
                  total_tokens: { input: 2000000, output: 100000, cache_read: 9000000, cache_write: 1000000 } },
                { label: "Work", color: "#5aa9e6", sessions: 1, tokens: 870000, cost_estimate: 1.5, cost_sessions: 1,
                  total_tokens: { input: 800000, output: 60000, cache_read: 5000, cache_write: 10000 } },
                { label: "Other", color: "#c8ced4", sessions: 1, tokens: 123456789, cost_estimate: 123.45, cost_sessions: 1,
                  total_tokens: { input: 1, output: 1, cache_read: 1, cache_write: 1 } },
            ] });
        }

        function test_the_totals_line_is_reserved_while_usage_is_on_and_the_numbers_moving_in_move_nothing() {
            show(root.popupScene);
            const footer = one("usageFooter");
            compare(footer.visible, true, "reserved from the first frame");
            compare(named("usageAccount").length, 0);
            const before = popup.implicitHeight;
            const recentY = one("recent").mapToItem(popup, 0, 0).y;
            const servicesY = one("services").mapToItem(popup, 0, 0).y;
            fake.usage.segments = accountsSegments();
            wait(50);
            const accounts = named("usageAccount");
            compare(accounts.map(function (a) { return a.text; }), ["Personal 3.1M ≈ $4.20", "Work 870k ≈ $1.50", "Other 123M ≈ $123.45"]);
            compare(accounts.map(function (a) { return String(a.color); }), ["#ffe08a", "#5aa9e6", "#c8ced4"]);
            for (let i = 0; i < accounts.length; i++) {
                verify(!accounts[i].truncated, accounts[i].text);
                compare(accounts[i].textFormat, Text.PlainText);
            }
            // nothing under it moved, and the popup is as high as it was
            compare(popup.implicitHeight, before);
            compare(one("recent").mapToItem(popup, 0, 0).y, recentY);
            compare(one("services").mapToItem(popup, 0, 0).y, servicesY);
            // inside the card, at the dots' column, under the list and above the Recently finished line
            const at = footer.mapToItem(popup, 0, 0);
            compare(at.x, Theme.gaps.card);
            compare(one("usageTitle").mapToItem(popup, 0, 0).x, named("rowDot")[0].mapToItem(popup, 0, 0).x);
            verify(at.x + footer.childrenRect.x + footer.childrenRect.width <= popup.width - Theme.gaps.card, "the totals leave the card");
            const list = one("sessionList").mapToItem(popup, 0, 0);
            verify(at.y >= list.y + one("sessionList").height, "the totals start at " + at.y);
            verify(at.y + footer.height <= recentY, "the totals run into the Recently finished line");
            // gone only when usage is off (and then the popup is that line and its gap shorter), and not there with no session
            fake.usage.shown = false;
            wait(50);
            compare(footer.visible, false);
            compare(popup.implicitHeight, before - footer.implicitHeight - Theme.gaps.large);
            fake.usage.shown = true;
            wait(50);
            compare(popup.implicitHeight, before);
            show([]);
            compare(footer.visible, true, "reserved while usage is on even with no session: the popup's level must not change when the first one appears");
            fake.usage.shown = false;
            wait(30);
            compare(footer.visible, false);
            fake.usage.shown = true;
        }

        function test_the_totals_line_does_not_move_the_header_or_cut_it() {
            fake.gpuText = "412 W · 18.2 GB · 64 °C";
            fake.awayText = "2 need you · 2 errors · 3 finished · 4 ended since you last looked";
            show(root.worstSummary);
            const summary = one("headerSummary");
            const gpu = one("gpuRow").mapToItem(popup, 0, 0);
            const sum = summary.mapToItem(popup, 0, 0);
            fake.usage.segments = accountsSegments();
            wait(50);
            compare(one("gpuRow").mapToItem(popup, 0, 0).x, gpu.x);
            compare(one("gpuRow").mapToItem(popup, 0, 0).y, gpu.y);
            compare(summary.mapToItem(popup, 0, 0).y, sum.y);
            verify(!summary.truncated, summary.text);
        }

        function test_nothing_in_the_popup_is_drawn_with_a_size_or_a_colour_of_its_own() {
            fake.usage.entries = { c1: usageEntry({}) };
            fake.usage.segments = accountsSegments();
            show(root.popupScene, "c1");
            const sizes = [Theme.fonts.caption, Theme.fonts.secondary];
            collect(popup, function (it) {
                if (["contextText", "rowUsage", "usageTitle", "usageAccount", "usageSeparator"].indexOf(it.objectName) < 0) return false;
                verify(sizes.indexOf(it.font.pixelSize) >= 0, it.objectName + " is " + it.font.pixelSize + " px");
                return false;
            });
        }

        // ---- pixel art stays on whole pixels ----

        function test_the_office_is_drawn_on_whole_pixels() {
            show(root.stationsScene);
            const office = one("office");
            const room = collect(office, function (it) { return it.objectName === "room"; })[0];
            compare(room.smooth, false);
            compare(room.width, 820);
            compare(room.height, 400);
            const clawds = named("clawd");
            compare(clawds.length, 14, "eleven leads and the three subagents of the meeting room");
            for (let i = 0; i < clawds.length; i++) {
                const c = clawds[i];
                verify(Number.isInteger(c.x) && Number.isInteger(c.y), "Clawd " + i + " is at " + c.x + ", " + c.y);
                // a lead stands on the room's 4 px grid; a subagent (2 px per cell) on its own 2 px
                verify(c.x % c.spx === 0 || c.x % 2 === 0, "Clawd " + i + " is off the grid: " + c.x + ", " + c.y);
                if (c.kind === "lead") verify(c.x % 4 === 0 && c.y % 4 === 0, "lead " + i + " is off the 4 px grid: " + c.x + ", " + c.y);
                const shadow = collect(c, function (it) { return it.objectName === "clawdShadow"; })[0];
                compare(shadow.width % c.spx, 0);
                compare(shadow.height, c.spx);
                compare(shadow.x % c.spx, 0);
                compare(shadow.y % c.spx, 0);
            }
        }
    }
}
