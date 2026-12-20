// QtTest for the office styles in the popup: the picker (a button and a menu in the header, keyboard reachable, kept through the
// configuration property main.qml passes in), the popup's size for each style, a switch of style (every Clawd placed again
// without walking), and compact mode on a 1920 x 1080 and on a 1366 x 768 screen. tests/test_widget_qml.py stages a copy of
// package/contents next to this file (../pkg); Popup gets a stand-in backend that holds only what the popup reads.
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
        // the tokens and the context (entries by session id, as code/usage.mjs's entryOf gives them)
        property QtObject usage: QtObject {
            property var entries: ({})
            property var segments: []
            property bool shown: true
            function entryOf(sid) { return entries[sid] || null; }
        }
        // the history: what the popup reads of it (the entries are the document's, by session id)
        property bool historyOff: false
        property bool historyFailed: false
        property double historyNow: 1800000000
        property string awayText: ""
        property var entries: ({})
        property ListModel endedModel: ListModel {}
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

    // Plasma's configuration, as main.qml passes it on: the popup shows what is here and asks for a change through officeStyleChosen
    QtObject {
        id: config
        property string officeStyle: "open"
    }

    Popup {
        id: popup
        backend: fake
        popupOpen: false
        officeStyle: config.officeStyle
        placeClosed: true
        onOfficeStyleChosen: (id) => config.officeStyle = id
    }

    function session(id, project, state, station, extra) {
        return Object.assign({
            session_id: id, project: project, cwd: "/home/user/projects/" + project, state: state, station: station,
            activity: "none", detail: "Detail of " + project, subagents: 0, host: "konsole", age_s: 60,
            account: { label: "Personal", color: "#ffe08a" },
        }, extra || {});
    }

    function withAgents(s, list) {
        s.agents = list.map(function (a, i) {
            return { id: s.session_id + "-" + (i + 1), type: "general", activity: a[0], detail: a[0] === "brief" ? "" : a[0] + " detail", waiting: !!a[1], since: 1000 + i };
        });
        s.subagents = s.agents.length;
        return s;
    }

    // four sessions, nine subagents; and six sessions, 24 subagents
    readonly property var normalScene: [
        withAgents(session("n1", "docs-site", "working", "think", { activity: "think" }), [["read"], ["read"], ["bash"]]),
        withAgents(session("n2", "api-server", "working", "meeting", { account: { label: "Work", color: "#5aa9e6" } }), [["brief"], ["brief"], ["brief"]]),
        withAgents(session("n3", "blog", "waiting", "waiting"), [["write"], ["bash", true]]),
        withAgents(session("n4", "sketchbook", "working", "write", { activity: "write", account: { label: "Work", color: "#5aa9e6" } }), [["web"]]),
    ]
    readonly property var stressScene: [
        withAgents(session("m1", "docs-site", "working", "think"), [["read"], ["read"], ["bash"], ["bash"], ["write"]]),
        withAgents(session("m2", "api-server", "working", "meeting"), [["brief"], ["brief"], ["brief"], ["brief"]]),
        withAgents(session("m3", "blog", "waiting", "waiting"), [["write"], ["write"], ["read"], ["bash", true]]),
        withAgents(session("m4", "sketchbook", "working", "write"), [["web"], ["web"], ["write"], ["read"]]),
        withAgents(session("m5", "sandbox", "working", "bash"), [["bash"], ["bash"], ["bash"], ["think"]]),
        withAgents(session("m6", "my-project", "working", "web"), [["web"], ["read"], ["think"]]),
    ]
    readonly property var styleIds: ["open", "classic", "wide", "floors"]
    readonly property var servicesUp: [
        { sid: "render", svcName: "Render server", svcStatus: "Running · 3 jobs", svcDot: Theme.colors.done, openLabel: "Open", toggleLabel: "Stop", toggleAction: "stop" },
        { sid: "model", svcName: "Model server", svcStatus: "Stopped", svcDot: Theme.colors.idle, openLabel: "", toggleLabel: "Start", toggleAction: "start" },
        { sid: "docs", svcName: "Docs preview", svcStatus: "Running · 2 pages changed", svcDot: Theme.colors.done, openLabel: "Open", toggleLabel: "", toggleAction: "" },
    ]

    TestCase {
        id: tc
        name: "Styles"
        when: windowShown

        function threeSegmentsFor(sid) {
            const now = fake.historyNow;
            return { session_id: sid, project: "docs-site", account: { label: "Personal", color: "#ffe08a" }, started_at: now - 3600, clipped: false,
                     segments: [{ state: "working", from: now - 3600, to: now - 1800, detail: "Edit" }, { state: "done", from: now - 1800, to: null, detail: "Finished" }],
                     totals: { working: 1800, waiting: 0, done: 1800 } };
        }

        function show(list, selected) {
            fake.sessions = list;
            fake.sessionModel.clear();
            for (let i = 0; i < list.length; i++) {
                const s = list[i];
                fake.sessionModel.append({ sid: s.session_id, project: s.project, cwd: s.cwd, sstate: s.state, detail: s.detail, dim: false,
                                           ageS: s.age_s, host: s.host, acctLabel: s.account.label, acctColor: s.account.color });
            }
            const sessionsDoc = list.map(function (s, i) {
                return { session_id: s.session_id, account: s.account, model: "example-model-large", context_tokens: 40000 + 25000 * i, context_limit: 200000,
                         tokens: 1800000, total_tokens: { input: 1200000, output: 84000, cache_read: 9100000, cache_write: 310000 }, agent_tokens: 0, complete: true };
            });
            const entries = {};
            for (let i = 0; i < list.length; i++) entries[list[i].session_id] = UsageLogic.entryOf({ enabled: true, priced: false, sessions: sessionsDoc, accounts: [] }, list[i].session_id);
            fake.usage.entries = entries;
            popup.selectedId = selected || "";
            wait(50);
        }

        function init() {
            popup.popupOpen = false;
            fake.quiet = false;
            fake.entries = {};
            fake.historyOff = false;
            fake.endedModel.clear();
            popup.recentOpen = false;
            popup.servicesOpen = false;
            popup.styleMenuOpen = false;
            popup.menuOpen = false;
            popup.availableWidth = 0;
            popup.availableHeight = 0;
            config.officeStyle = "open";
            fake.serviceModel.clear();
            for (let i = 0; i < root.servicesUp.length; i++) fake.serviceModel.append(root.servicesUp[i]);
            show(root.normalScene);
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
        function rectIn(office, item) {
            const p = item.mapToItem(office, 0, 0);
            return { x0: p.x, y0: p.y, x1: p.x + item.width, y1: p.y + item.height };
        }

        function overlap(a, b, gap) {
            return a.x0 < b.x1 + gap && a.x1 + gap > b.x0 && a.y0 < b.y1 + gap && a.y1 + gap > b.y0;
        }

        // ---- size ----

        function test_the_popup_is_as_wide_as_the_office_of_its_style_plus_its_margins() {
            const widths = { open: 1040, classic: 820, wide: 1280, floors: 872 };
            const heights = { open: 560, classic: 400, wide: 400, floors: 672 };
            const sizes = {};
            for (const id of root.styleIds) {
                config.officeStyle = id;
                wait(30);
                const office = one("office");
                compare(office.style.id, id);
                compare(office.width, widths[id], id);
                compare(office.height, heights[id], id);
                compare(popup.implicitWidth, widths[id] + 32, id);
                const room = collect(office, function (it) { return it.objectName === "room"; })[0];
                compare([room.width, room.height].join(), [widths[id], heights[id]].join(), id + " room image");
                compare(room.smooth, false);
                compare(room.status, Image.Ready, id + ": " + room.source);
                // the office sits at the card's padding, the whole popup is its height plus the rest
                const p = office.mapToItem(popup, 0, 0);
                compare(p.x, Theme.gaps.card, id);
                sizes[id] = popup.implicitHeight;
            }
            // a taller office makes a taller popup, by exactly the difference of the offices
            compare(sizes.floors - sizes.classic, 272);
            compare(sizes.open - sizes.classic, 160);
            compare(sizes.wide, sizes.classic);
        }

        function test_an_unknown_style_in_the_configuration_is_the_default_one() {
            config.officeStyle = "nonsense";
            wait(30);
            compare(one("office").style.id, popup.style.id);
            compare(popup.style.id, "open");
            config.officeStyle = "";
            compare(popup.style.id, "open");
        }

        // ---- the picker ----

        function test_the_picker_lists_the_styles_marks_the_one_in_use_and_switches_at_once() {
            const button = one("styleButton");
            compare(button.text, "Office style ▾");
            compare(button.height, Theme.sizes.control);
            compare(popup.styleMenuOpen, false);
            mouseClick(button);
            compare(popup.styleMenuOpen, true);
            const menu = one("styleMenu");
            compare(menu.visible, true);
            for (const id of root.styleIds) compare(named("style-" + id).length, 1, id);
            compare(named("styleInUse").filter(function (it) { return it.visible; }).length, 1);
            compare(named("style-open")[0].inUse, true);
            // Wide
            mouseClick(named("style-wide")[0]);
            compare(config.officeStyle, "wide", "the configuration holds it");
            compare(popup.styleMenuOpen, false);
            compare(menu.visible, false);
            wait(30);
            compare(one("office").style.id, "wide", "the office is drawn in it at once");
            compare(popup.implicitWidth, 1312);
            // and the menu marks the new one
            mouseClick(button);
            compare(named("style-wide")[0].inUse, true);
            compare(named("style-open")[0].inUse, false);
        }

        function test_the_menu_closes_on_escape_and_on_a_click_outside_and_with_the_popup() {
            popup.styleMenuOpen = true;
            tryCompare(one("styleMenu"), "visible", true);
            keyClick(Qt.Key_Escape);
            compare(popup.styleMenuOpen, false);
            compare(config.officeStyle, "open");
            popup.styleMenuOpen = true;
            mouseClick(one("styleMenu"), 3, 3);       // the covered popup outside the card
            compare(popup.styleMenuOpen, false);
            popup.styleMenuOpen = true;
            popup.menuOpen = true;                     // the other menu replaces it
            popup.toggleMenu();
            popup.popupOpen = true;
            popup.styleMenuOpen = true;
            popup.popupOpen = false;
            compare(popup.styleMenuOpen, false);
            // the two menus are never open together
            popup.menuOpen = true;
            popup.toggleStyleMenu();
            compare([popup.menuOpen, popup.styleMenuOpen].join(), "false,true");
            popup.toggleMenu();
            compare([popup.menuOpen, popup.styleMenuOpen].join(), "true,false");
        }

        function test_the_picker_works_from_the_keyboard() {
            const button = one("styleButton");
            button.forceActiveFocus();
            compare(button.activeFocus, true);
            keyClick(Qt.Key_Space);                     // opens the menu
            compare(popup.styleMenuOpen, true);
            tryCompare(named("style-open")[0], "activeFocus", true, 2000);       // the one in use has the focus
            keyClick(Qt.Key_Down);
            tryCompare(named("style-classic")[0], "activeFocus", true, 2000);
            keyClick(Qt.Key_Down);
            keyClick(Qt.Key_Return);                    // picks Wide
            compare(config.officeStyle, "wide");
            compare(popup.styleMenuOpen, false);
            // Up moves back, Space picks as well
            popup.styleMenuOpen = true;
            tryCompare(named("style-wide")[0], "activeFocus", true, 2000);
            keyClick(Qt.Key_Up);
            keyClick(Qt.Key_Space);
            compare(config.officeStyle, "classic");
            // the entries have names a screen reader can say
            const entry = named("style-floors")[0];
            compare(entry.Accessible.name, "Office style: Two floors");
            compare(entry.Accessible.role, Accessible.RadioButton);
        }

        // ---- a switch is not a walk ----

        function test_a_switch_places_every_clawd_again_with_no_walk() {
            popup.popupOpen = true;                    // open: walks are on
            show(root.stressScene);
            wait(100);
            const before = named("clawd").length;
            compare(before, 30);
            config.officeStyle = "classic";
            // the Clawds stand where they are going to stand: they do not move afterwards
            const at = named("clawd").map(function (c) { return c.key + "@" + c.x + "," + c.y; }).sort();
            wait(150);
            const later = named("clawd").map(function (c) { return c.key + "@" + c.x + "," + c.y; }).sort();
            compare(later.join(), at.join(), "a Clawd moved after the switch");
            compare(named("clawd").length, before);
            config.officeStyle = "floors";
            const floors = named("clawd").map(function (c) { return c.key + "@" + c.x + "," + c.y; }).sort();
            wait(150);
            compare(named("clawd").map(function (c) { return c.key + "@" + c.x + "," + c.y; }).sort().join(), floors.join());
            popup.popupOpen = false;
        }

        // ---- compact mode ----

        function test_with_room_enough_the_popup_is_not_compact() {
            popup.availableWidth = 3840;
            popup.availableHeight = 2160;
            for (const id of root.styleIds) {
                config.officeStyle = id;
                wait(30);
                compare(popup.compact, false, id);
                compare(popup.zoom, 1);
                compare(popup.maxRows, 6);
                compare(one("office").zoom, 1);
                compare(one("services").visible, true, id);
                compare(one("servicesFold").visible, false, id);
            }
        }

        function check_fits(w, h, label) {
            popup.availableWidth = w;
            popup.availableHeight = h;
            const result = [];
            for (const id of root.styleIds) {
                config.officeStyle = id;
                show(root.stressScene);
                wait(30);
                const office = one("office");
                verify(popup.compact, label + " " + id + " is compact");
                verify(popup.level.fits, label + " " + id + ": nothing fits (level " + popup.level.index + ")");
                verify(popup.implicitHeight + 40 <= h, label + " " + id + ": the popup is " + popup.implicitHeight + " tall, the screen leaves " + h);
                verify(popup.implicitWidth + 40 <= w, label + " " + id + ": the popup is " + popup.implicitWidth + " wide, the screen leaves " + w);
                verify(popup.maxRows === 3 || popup.maxRows === 2, id + ": the list shows " + popup.maxRows + " rows");   // two at the last level, when the tokens line is reserved and three do not fit
                compare(one("services").visible, false);
                compare(one("servicesFold").visible, true);
                compare(office.width, Math.round(office.style.width * popup.zoom), id);
                compare(office.height, Math.round(office.style.height * popup.zoom), id);
                // the whole list is still there: three rows (two at the last level), then a scroll bar
                const list = one("sessionList");
                compare(list.height, popup.maxRows * Theme.sizes.row + (popup.maxRows - 1) * Theme.gaps.small, id);
                verify(list.contentHeight > list.height, id + ": the list scrolls");
                const closed = popup.implicitHeight;
                compare(popup.level.height, closed, id + ": compact.mjs's height is the real popup's");
                // with a row open the popup still fits: the list takes what room is left (and scrolls)
                popup.selectedId = "m1";
                wait(50);
                verify(popup.implicitHeight + 40 <= h, label + " " + id + " with a row open: " + popup.implicitHeight + " tall, the screen leaves " + h);
                verify(one("sessionList").height >= list.height, id);
                popup.selectedId = "";
                result.push(id + " " + popup.zoom + " " + popup.implicitWidth + "x" + closed);
            }
            return result;
        }

        function test_a_1920_by_1080_screen_gets_a_compact_popup_in_every_style() {
            // the screen less a 44 px panel
            const r = check_fits(1920, 1080 - 44, "1080p");
            verify(r.length === 4);
        }

        function test_a_1366_by_768_screen_gets_a_compact_popup_in_every_style() {
            check_fits(1366, 768 - 44, "768p");
        }

        function test_compact_mode_scales_the_office_only_when_the_full_size_cannot_fit() {
            popup.availableWidth = 1920;
            popup.availableHeight = 1036;
            const zooms = {};
            for (const id of root.styleIds) {
                config.officeStyle = id;
                show(root.stressScene);
                wait(30);
                zooms[id] = popup.zoom;
            }
            // at 1080p the rooms 400 and 560 px tall stay at their size (a short list, folded services); Two floors (640) needs 0.75
            // (with the tokens line reserved Open plan, at 560 px, has 15 px too little for an opened row at full size: 0.75)
            compare(zooms.classic, 1);
            compare(zooms.wide, 1);
            verify(zooms.open === 1 || zooms.open === 0.75, "open: " + zooms.open);
            compare(zooms.floors, 0.75);
            // a taller screen gives the full size back (no limit at all, too)
            popup.availableHeight = 1440;
            config.officeStyle = "floors";
            wait(30);
            verify(popup.zoom === 1 || popup.compact, "1440 px tall");
            popup.availableHeight = 0;
            popup.availableWidth = 0;
            wait(30);
            compare(popup.zoom, 1);
            compare(popup.compact, false);
        }

        function test_a_screen_narrower_than_the_office_scales_it_down() {
            popup.availableWidth = 1100;
            popup.availableHeight = 5000;
            config.officeStyle = "wide";     // 1312 wide at full size
            wait(30);
            compare(popup.zoom, 0.75);
            verify(popup.implicitWidth + 40 <= 1100, "the popup is " + popup.implicitWidth + " wide");
            compare(one("office").width, 960);
        }

        function test_the_services_line_folds_in_compact_mode_says_what_runs_and_opens_on_a_click() {
            popup.availableWidth = 1920;
            popup.availableHeight = 1036;
            config.officeStyle = "classic";
            wait(30);
            const fold = one("servicesFold");
            compare(fold.visible, true);
            compare(one("servicesSummary").text, "2 running · 1 stopped");
            compare(one("services").visible, false);
            const before = popup.implicitHeight;
            mouseClick(fold);
            compare(popup.servicesOpen, true);
            compare(one("services").visible, true);
            compare(fold.visible, false);
            wait(30);
            verify(popup.implicitHeight > before, "unfolded it is taller: " + popup.implicitHeight + " against " + before);
            // closing the popup folds it again
            popup.popupOpen = true;
            popup.popupOpen = false;
            compare(popup.servicesOpen, false);
            compare(one("services").visible, false);
            // a question about a service opens it by itself
            fake.confirm = { action: "stop", target: "render", text: "Stop it anyway?", confirmLabel: "Stop" };
            compare(one("services").visible, true);
            fake.confirm = null;
        }

        function test_the_summary_line_is_the_height_of_a_button_and_has_a_name_a_screen_reader_can_say() {
            popup.availableWidth = 1920;
            popup.availableHeight = 1036;
            config.officeStyle = "classic";
            wait(30);
            const fold = one("servicesFold");
            compare(fold.height, Theme.sizes.control);
            compare(fold.Accessible.name, "Services: 2 running · 1 stopped");
            compare(fold.activeFocusOnTab, true);
        }

        function test_a_popup_is_never_narrower_than_the_header_needs_and_a_smaller_office_is_centred_on_a_band() {
            popup.availableWidth = 1366;
            popup.availableHeight = 724;
            for (const id of root.styleIds) {
                config.officeStyle = id;
                show(root.stressScene);
                wait(30);
                compare(popup.zoom, 0.5, id);
                const office = one("office");
                verify(office.width < Theme.sizes.popupMin, id + ": the office is " + office.width + " wide");
                compare(popup.contentWidth, Theme.sizes.popupMin, id);
                compare(popup.implicitWidth, Theme.sizes.popupMin + 32, id);
                const band = one("officeBand");
                compare(band.width, Theme.sizes.popupMin);
                compare(band.height, office.height);
                compare(band.narrower, true);
                // centred, whole pixels, and the corners of the office are painted in the band's colour
                compare(office.x, Math.round((band.width - office.width) / 2), id);
                compare(String(office.cornerColor), String(Theme.colors.scene));
                // the header has its room: the title is not covered by the buttons
                const title = named("headerTitle")[0];
                const first = one("newSessionButton");
                const tp = title.mapToItem(popup, 0, 0);
                const bp = first.mapToItem(popup, 0, 0);
                verify(tp.x + title.implicitWidth <= bp.x, id + ": the title is covered (" + (tp.x + title.implicitWidth) + " against " + bp.x + ")");
                verify(!one("headerSummary").truncated, id + ": the summary is cut");
                // and the detail column of a row has room to say something
                const detail = named("rowDetail")[0];
                verify(detail.width >= 180, id + ": the detail has " + detail.width + " px");
            }
            // at full size the office fills the popup and there is no band
            popup.availableWidth = 0;
            popup.availableHeight = 0;
            config.officeStyle = "classic";
            wait(30);
            compare(one("officeBand").narrower, false);
            compare(String(one("office").cornerColor), String(Theme.colors.card));
        }

        // The zoom is chosen from the screen and the style only: opening a row, the Recently finished list or the Services section,
        // or a different number of sessions, never changes it (the lists scroll instead)
        function test_the_zoom_never_follows_what_the_popup_holds() {
            const rows = [];
            for (let i = 0; i < 8; i++) rows.push({ endedAt: i });
            for (const [w, h] of [[1920, 1036], [1366, 724], [1280, 700]]) {
                popup.availableWidth = w;
                popup.availableHeight = h;
                for (const id of root.styleIds) {
                    config.officeStyle = id;
                    show(root.stressScene);
                    wait(30);
                    const zoom = popup.zoom;
                    const level = popup.level.index;
                    show(root.stressScene, "m1");                      // a row with five agents open
                    wait(30);
                    compare(popup.zoom, zoom, id + " with a row open at " + w + "x" + h);
                    popup.recentOpen = true;
                    for (let i = 0; i < 8; i++) fake.endedModel.append({ key: "e" + i, project: "p" + i, acctLabel: "Work", acctColor: "#5aa9e6", stateText: "Finished", stateColor: "#27ae60", endedText: "ended 1 h ago", totalText: "5 m in all", tip: "" });
                    wait(30);
                    compare(popup.zoom, zoom, id + " with the Recently finished list open");
                    popup.servicesOpen = true;
                    wait(30);
                    compare(popup.zoom, zoom, id + " with Services open");
                    show(root.normalScene);                            // fewer sessions
                    compare(popup.zoom, zoom, id + " with four sessions");
                    show([root.normalScene[0]]);
                    compare(popup.level.index, level, id + " with one session");
                    popup.recentOpen = false;
                    popup.servicesOpen = false;
                    fake.endedModel.clear();
                }
            }
        }

        function test_in_compact_mode_the_recently_finished_list_shows_two_rows_and_the_popup_stays_in_the_room_that_is_left() {
            popup.availableWidth = 1920;
            popup.availableHeight = 1036;
            config.officeStyle = "classic";
            show(root.stressScene);
            wait(30);
            for (let i = 0; i < 8; i++) fake.endedModel.append({ key: "e" + i, project: "p" + i, acctLabel: "Work", acctColor: "#5aa9e6", stateText: "Finished", stateColor: "#27ae60", endedText: "ended 1 h ago", totalText: "5 m in all", tip: "" });
            popup.recentOpen = true;
            wait(80);
            compare(one("recent").maxRows, 2);
            verify(one("recentList").height <= 2 * Theme.sizes.recentRow + Theme.gaps.small + 0.5, "the list is " + one("recentList").height);
            verify(popup.implicitHeight + 40 <= 1036, "the popup is " + popup.implicitHeight + " tall");
            popup.recentOpen = false;
            popup.availableHeight = 0;
            popup.availableWidth = 0;
            wait(30);
            compare(one("recent").maxRows, Theme.sizes.recentRows);
            popup.recentOpen = true;
            wait(50);
            compare(one("recent").maxRows, 4);
            popup.recentOpen = false;
            fake.endedModel.clear();
        }

        // At a zoom below 1 the art is scaled and the text is not: the tags are chips alone at their own size, the labels are text at its
        // own size and only those that fit are there, and none at 0.5
        function test_below_zoom_1_the_tags_and_the_labels_are_real_text_over_the_scaled_art() {
            popup.availableWidth = 1920;
            popup.availableHeight = 1036;
            config.officeStyle = "floors";
            show(root.normalScene);
            wait(30);
            compare(popup.zoom, 0.75);
            let office = one("office");
            compare(one("world").scale, 0.75);
            const clawds = named("clawd");
            verify(clawds.length >= 13);
            for (const c of clawds) {
                const tag = collect(c, function (it) { return it.objectName === "clawdTag"; })[0];
                verify(Math.abs(tag.scale * 0.75 - 1) < 1e-9, "the tag of " + c.key + " is scaled " + tag.scale);
                compare(tag.width, 14, c.key + ": the tag is its chip alone");
                compare(collect(c, function (it) { return it.objectName === "tagText"; })[0].visible, false);
                const chip = collect(tag, function (it) { return it.objectName === "clawdChipText"; })[0];
                compare(chip.font.pixelSize, 9);
            }
            // labels: text at its own size, the ones that fit, none overlapping
            const labels = named("stationLabel");
            verify(labels.length >= 3 && labels.length < office.style.labels.length, "labels at 0.75: " + labels.length);
            const rects = labels.map(function (l) { return Object.assign(rectIn(office, l), { text: l.text }); });
            for (let i = 0; i < labels.length; i++) {
                verify(Math.abs(labels[i].parent.scale * 0.75 - 1) < 1e-9, "label scale");
                verify(rects[i].x0 >= 0 && rects[i].x1 <= office.width, "'" + rects[i].text + "' leaves the scene at 0.75");
                for (let j = i + 1; j < labels.length; j++) verify(!overlap(rects[i], rects[j], 2), "'" + rects[i].text + "' touches '" + rects[j].text + "'");
            }
            // at 0.5 there are no labels, and the tags are still chips
            popup.availableWidth = 1366;
            popup.availableHeight = 724;
            wait(30);
            compare(popup.zoom, 0.5);
            compare(named("stationLabel").length, 0);
            for (const c of named("clawd")) compare(collect(c, function (it) { return it.objectName === "clawdTag"; })[0].width, 14);
            // the hit box still holds the tag: its strip is longer so that it covers the chip at its own size
            const c0 = named("clawd")[0];
            compare(c0.height, c0.spriteH + 2 + 14 / 0.5);
            // back at full size: the labels and the full tags are there again
            popup.availableWidth = 0;
            popup.availableHeight = 0;
            wait(30);
            compare(named("stationLabel").length, one("office").style.labels.length);
        }

        // with a row open, the list scrolls freely (ListView changes its contentHeight as it makes delegates, which must not pull it back), and
        // an agent arriving in the opened row later does not move the view
        function test_with_a_row_open_the_list_scrolls_freely_and_a_late_agent_does_not_move_the_view() {
            popup.availableWidth = 1366;
            popup.availableHeight = 724;
            config.officeStyle = "classic";
            const many = [];
            for (let i = 0; i < 12; i++) many.push(session("w" + i, "project-" + i, "working", "think"));
            show(many, "w3");
            wait(900);                                             // past the moment the view follows the row
            const list = one("sessionList");
            verify(list.contentHeight > list.height, "the list scrolls");
            const seen = [];
            for (let k = 0; k < 6; k++) {
                list.contentY = Math.max(0, list.contentY - 20 * (k % 2 === 0 ? 1 : -1) + 15 * k);
                wait(120);
                seen.push(list.contentY);
            }
            const before = list.contentY;
            wait(300);
            compare(list.contentY, before, "the view stays where the user left it (" + seen.join(", ") + ")");
            verify(seen[seen.length - 1] !== seen[seen.length - 2] || seen[1] !== seen[0], "the view moved with the scrolling: " + seen.join(", "));
            // an agent arrives in the opened row (the poll changes the sessions; the model of the rows is updated in place, not cleared)
            fake.sessions = many.map(function (s, i) { return i === 3 ? withAgents(s, [["read"], ["bash"]]) : s; });
            wait(300);
            compare(list.contentY, before, "an arriving agent does not move the view");
        }

        function test_below_zoom_1_every_click_box_stays_inside_the_scene_with_its_whole_tag_strip() {
            popup.availableWidth = 1366;
            popup.availableHeight = 724;
            for (const id of root.styleIds) {
                config.officeStyle = id;
                show(root.stressScene.concat([session("e1", "oops", "error", "error"), session("e2", "bad", "error", "error")]));
                wait(80);
                verify(popup.zoom < 1, id + ": a zoom below 1");
                const world = one("world");
                const clawds = named("clawd");
                verify(clawds.length > 10, id + ": there are Clawds");
                clawds.forEach(function (c) {
                    verify(c.y >= 0 && c.y + c.height <= world.height + 0.01,
                           id + " at zoom " + popup.zoom + ": " + c.key + " spans " + c.y + " to " + (c.y + c.height) + " in a scene " + world.height + " tall");
                });
            }
        }

        // one row with agents and numbers, opened: header, timeline, token split, agent lines, buttons, in this order, each with its own room
        function test_a_row_with_agents_and_numbers_opened_has_every_part_in_its_own_place_in_every_style_at_every_size() {
            const sizes = [[0, 0, "natural"], [1920, 1036, "1080p"], [1366, 724, "768p"]];
            for (const [w, h, label] of sizes) {
                popup.availableWidth = w;
                popup.availableHeight = h;
                for (const id of root.styleIds) {
                    config.officeStyle = id;
                    fake.entries = { m1: tc.threeSegmentsFor("m1") };
                    show(root.stressScene, "");          // (a row that stays selected across a change of style is not scrolled again)
                    show(root.stressScene, "m1");
                    wait(300);
                    const where = id + " " + label + " zoom " + popup.zoom;
                    const list = one("sessionList");
                    const headers = named("rowHeader");
                    verify(headers.length >= 4, where + ": rows");
                    const row = headers.filter(function (h) { return h.parent.sid === "m1"; })[0].parent;
                    verify(row.expanded, where + ": the row is open");
                    // the header: its parts side by side, none over another, all inside the row
                    const parts = ["rowDot", "rowProject", "rowAccount", "rowDetail", "rowAgentCount", "rowContext", "rowState"].map(function (n) {
                        const f = collect(row, function (it) { return it.objectName === n && it.visible; });
                        compare(f.length, 1, where + ": " + n);
                        const p = f[0].mapToItem(row, 0, 0);
                        return { n: n, x0: p.x, x1: p.x + f[0].width, y0: p.y, y1: p.y + f[0].height };
                    });
                    for (let a = 0; a < parts.length; a++) {
                        verify(parts[a].x0 >= 0 && parts[a].x1 <= row.width + 0.5, where + ": " + parts[a].n + " is outside the row");
                        for (let b = a + 1; b < parts.length; b++) verify(parts[a].x1 <= parts[b].x0 + 0.5, where + ": " + parts[a].n + " runs into " + parts[b].n);
                    }
                    const detail = parts[3];
                    verify(detail.x1 - detail.x0 >= 180, where + ": the detail has " + (detail.x1 - detail.x0) + " px");
                    // the opened part, top to bottom
                    const order = ["rowTimeline", "rowUsage", "rowAgents", "rowActions"].map(function (n) {
                        const f = collect(row, function (it) { return it.objectName === n && it.visible; });
                        compare(f.length, 1, where + ": " + n);
                        const p = f[0].mapToItem(row, 0, 0);
                        return { n: n, y0: p.y, y1: p.y + f[0].height, x0: p.x, x1: p.x + f[0].width };
                    });
                    let top = row.children.length > 0 ? collect(row, function (it) { return it.objectName === "rowHeader"; })[0].height : 0;
                    for (const o of order) {
                        verify(o.y0 >= top - 0.5, where + ": " + o.n + " starts at " + o.y0 + ", the part above ends at " + top);
                        verify(o.x0 >= 0 && o.x1 <= row.width + 0.5, where + ": " + o.n + " is outside the row sideways");
                        top = o.y1;
                    }
                    verify(top <= row.height + 0.5, where + ": the buttons end at " + top + " in a row " + row.height + " tall");
                    // and the buttons can be reached: the last button is inside what the list shows
                    const button = collect(row, function (it) { return it.objectName === "rowFolderButton"; })[0];
                    const bp = button.mapToItem(list, 0, 0);
                    verify(bp.y >= -0.5 && bp.y + button.height <= list.height + 0.5, where + ": the buttons are at " + bp.y + " in a list " + list.height + " tall");
                }
            }
            show(root.normalScene);
        }

        function test_the_keyboard_focus_goes_back_to_the_style_button_when_its_menu_closes() {
            const button = one("styleButton");
            popup.toggleStyleMenu();
            tryCompare(named("style-open")[0], "activeFocus", true, 2000);
            keyClick(Qt.Key_Escape);
            compare(popup.styleMenuOpen, false);
            tryCompare(button, "activeFocus", true, 2000);
            // after a choice, too
            popup.toggleStyleMenu();
            tryCompare(named("style-open")[0], "activeFocus", true, 2000);
            keyClick(Qt.Key_Down);
            keyClick(Qt.Key_Return);
            compare(config.officeStyle, "classic");
            tryCompare(button, "activeFocus", true, 2000);
            // and after a click outside
            popup.toggleStyleMenu();
            mouseClick(one("styleMenu"), 3, 3);
            tryCompare(button, "activeFocus", true, 2000);
        }

        // an opened row scrolls into view with its buttons: in compact mode the list is short and a row far down opened below it
        function test_an_opened_row_scrolls_into_view_with_its_buttons_in_compact_mode() {
            popup.availableWidth = 1366;
            popup.availableHeight = 768 - 44;
            for (const id of root.styleIds) {
                config.officeStyle = id;
                show(root.stressScene);
                wait(60);
                const list = one("sessionList");
                verify(popup.compact, id + ": compact at 1366x768");
                for (const sid of ["m1", "m6"]) {                  // the first row and the lowest
                    show(root.stressScene, sid);
                    wait(250);
                    const rows = collect(list, function (it) { return it.sid === sid && it.objectName === ""; });
                    verify(rows.length > 0, id + ": the row of " + sid + " exists");
                    const buttons = collect(rows[0], function (it) { return it.objectName === "rowFolderButton"; });
                    compare(buttons.length, 1, id + ": the folder button of " + sid);
                    const p = buttons[0].mapToItem(list, 0, 0);
                    verify(p.y >= -0.5 && p.y + buttons[0].height <= list.height + 0.5,
                           id + " " + sid + ": the buttons are at " + p.y + " to " + (p.y + buttons[0].height) + " in a list " + list.height + " tall");
                }
                show(root.stressScene, "");
            }
        }

        function test_without_services_there_is_nothing_to_fold() {
            popup.availableWidth = 1920;
            popup.availableHeight = 700;
            fake.serviceModel.clear();
            config.officeStyle = "classic";
            wait(30);
            compare(one("servicesFold").visible, false);
            compare(one("services").visible, false);
            verify(popup.compact);
        }

    }
}
