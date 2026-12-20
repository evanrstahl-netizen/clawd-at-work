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
