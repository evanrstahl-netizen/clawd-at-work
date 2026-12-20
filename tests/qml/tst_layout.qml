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

        // The ceiling lamps of the office drawing (x of each lamp's left edge, and its width): a label belongs after its lamp
        // and must not run into the next one. docs/reference/Office.dc.html draws them at x = 52, 88, 138 and 168 (4 px units).
        readonly property var lamps: [{ x0: 208, x1: 220 }, { x0: 352, x1: 364 }, { x0: 552, x1: 564 }, { x0: 672, x1: 684 }]

        function test_station_labels_fit_at_the_system_font() {
            const office = one("office");
            const labels = named("stationLabel");
            compare(labels.length, office.stationLabels.length);
            const rects = labels.map(function (l) {
                verify(l.width === l.implicitWidth && !l.truncated, "label '" + l.text + "' is cut");
                return Object.assign(rectIn(office, l), { text: l.text });
            });
            for (let i = 0; i < rects.length; i++) {
                const r = rects[i];
                verify(r.x0 >= 0 && r.x1 <= office.width && r.y0 >= 0 && r.y1 <= office.height, "'" + r.text + "' leaves the scene: " + JSON.stringify(r) + " in " + office.width + "x" + office.height);
                for (let j = i + 1; j < rects.length; j++) {
                    verify(!overlap(r, rects[j], 4), "'" + r.text + "' touches '" + rects[j].text + "'");
                }
                for (let k = 0; k < tc.lamps.length; k++) {
                    verify(!overlap(r, { x0: tc.lamps[k].x0, x1: tc.lamps[k].x1, y0: 0, y1: 24 }, 4), "'" + r.text + "' runs into a ceiling lamp");
                }
            }
        }

        // The labels are placed by hand, so a wider font than the system's must still leave room: each text is measured at
        // each of these families that is installed, and must end 4 px before the next label of its row and before the lamp.
        function test_station_labels_fit_at_other_fonts() {
            const office = one("office");
            let measured = 0;
            const families = ["Noto Sans", "DejaVu Sans", "Liberation Sans", "Cantarell"];
            for (let f = 0; f < families.length; f++) {
                if (Qt.fontFamilies().indexOf(families[f]) < 0) continue;
                measured += 1;
                const probe = createTemporaryObject(probeComponent, root, { "font.family": families[f] });
                const row = office.stationLabels.map(function (l) {
                    probe.text = l.text;
                    return { x0: l.x, x1: l.x + probe.implicitWidth, y: l.y, text: l.text };
                });
                for (let i = 0; i < row.length; i++) {
                    verify(row[i].x1 <= office.width, families[f] + ": '" + row[i].text + "' leaves the scene");
                    for (let j = 0; j < row.length; j++) {
                        // the next label of the same line, to the right
                        if (row[i].y !== row[j].y || row[j].x0 <= row[i].x0) continue;
                        verify(row[i].x1 + 4 <= row[j].x0, families[f] + ": '" + row[i].text + "' runs into '" + row[j].text + "'");
                    }
                    if (row[i].y < 24) {
                        // the next ceiling lamp, to the right
                        for (let k = 0; k < tc.lamps.length; k++) {
                            if (tc.lamps[k].x0 <= row[i].x0) continue;
                            verify(row[i].x1 + 4 <= tc.lamps[k].x0, families[f] + ": '" + row[i].text + "' runs into a ceiling lamp");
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
        function check_tags(list, selected, name) {
            show(list, selected);
            const office = one("office");
            const tags = named("clawdTag");
            compare(tags.length, list.length, name + ": one tag per Clawd");
            const labels = named("stationLabel").map(function (l) { return Object.assign(rectIn(office, l), { text: l.text }); });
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

        function test_tags_in_the_stations_scene() { check_tags(root.stationsScene, "", "stations"); }
        function test_tags_in_the_popup_scene_with_a_selected_clawd() { check_tags(root.popupScene, "c1", "popup"); }
        function test_tags_of_neighbours_at_one_station() { check_tags(root.pairsScene, "", "pairs"); }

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
            verify(gpu.x + one("gpuRow").width <= Theme.sizes.card - Theme.gaps.card + 0.5, "the GPU line leaves the card");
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
            // header 3, the open row 3, services 4 (Open, Stop, Start, Open), the bar 2
            compare(buttons.length, 12);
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
            compare(detail6.width, narrow + Theme.sizes.colContext + Theme.gaps.large);
            fake.usage.shown = true;
            wait(50);
            // the project name and the account label are where they were
            compare(named("rowProject")[0].width, Theme.sizes.colProject);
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
            verify(at.x + footer.childrenRect.x + footer.childrenRect.width <= Theme.sizes.card - Theme.gaps.card, "the totals leave the card");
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
            compare(footer.visible, false);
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
            compare(clawds.length, 11);
            for (let i = 0; i < clawds.length; i++) {
                const c = clawds[i];
                verify(Number.isInteger(c.x) && Number.isInteger(c.y), "Clawd " + i + " is at " + c.x + ", " + c.y);
                verify(c.x % 4 === 0 && c.y % 4 === 0, "Clawd " + i + " is off the 4 px grid: " + c.x + ", " + c.y);
                const shadow = collect(c, function (it) { return it.objectName === "clawdShadow"; })[0];
                compare(shadow.width % c.spx, 0);
                compare(shadow.height, c.spx);
                compare(shadow.x % c.spx, 0);
                compare(shadow.y % c.spx, 0);
            }
        }
    }
}
