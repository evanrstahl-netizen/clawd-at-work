// QtTest for the office styles in the popup: the picker (a button and a menu in the header, keyboard reachable, kept through the
// configuration property main.qml passes in), the popup's size for each style, a switch of style (every Clawd placed again
// without walking), and compact mode on a 1920 x 1080 and on a 1366 x 768 screen. tests/test_widget_qml.py stages a copy of
// package/contents next to this file (../pkg); Popup gets a stand-in backend that holds only what the popup reads.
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

        function show(list, selected) {
            fake.sessions = list;
            fake.sessionModel.clear();
            for (let i = 0; i < list.length; i++) {
                const s = list[i];
                fake.sessionModel.append({ sid: s.session_id, project: s.project, cwd: s.cwd, sstate: s.state, detail: s.detail,
                                           ageS: s.age_s, host: s.host, acctLabel: s.account.label, acctColor: s.account.color });
            }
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

        // ---- size ----

        function test_the_popup_is_as_wide_as_the_office_of_its_style_plus_its_margins() {
            const widths = { open: 1040, classic: 820, wide: 1280, floors: 872 };
            const heights = { open: 560, classic: 400, wide: 400, floors: 640 };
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
            compare(sizes.floors - sizes.classic, 240);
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
                compare(popup.maxRows, 3, id);
                compare(one("services").visible, false);
                compare(one("servicesFold").visible, true);
                compare(office.width, Math.round(office.style.width * popup.zoom), id);
                compare(office.height, Math.round(office.style.height * popup.zoom), id);
                // the whole list is still there: three rows, then a scroll bar
                const list = one("sessionList");
                compare(list.height, 3 * Theme.sizes.row + 2 * Theme.gaps.small, id);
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
            compare(zooms.classic, 1);
            compare(zooms.wide, 1);
            compare(zooms.open, 1);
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
