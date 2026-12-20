// QtTest for the history in the popup, on the real Backend.qml and Popup.qml: when `clawd-status history` is asked, the
// timeline strip of an opened row, the Recently finished list, and the note "while you were away". tests/test_widget_qml.py
// stages a copy of package/contents next to this file (../pkg) and points paths.js at tests/fakebin_widget, whose
// clawd-status answers `history` from ../fake/history.json (with {{now-90}} turned into the time of the call minus 90).
// Nothing here reads a real history or starts a real script.
import QtQuick
import QtTest 1.2
import "../pkg/contents/ui"
import "../pkg/contents/code/theme.mjs" as Theme

Item {
    id: root
    width: 900
    height: 1800

    readonly property string fakeDir: Qt.resolvedUrl("../fake").toString().replace("file://", "")

    Backend {
        id: be
        popupOpen: true
    }

    Popup {
        id: popup
        backend: be
        popupOpen: be.popupOpen
        officeStyle: "classic"
        placeClosed: true
    }

    // ---- canned documents ----

    function seg(state, from, to, detail) {
        return { state: state, from: "{{now" + from + "}}", to: to === null ? null : "{{now" + to + "}}", detail: detail };
    }

    // a session that worked for 55 minutes, waited a minute for you, worked on, and finished 5 minutes ago
    function entry(sid, over) {
        return Object.assign({
            session_id: sid, project: "docs-site", account: { label: "Personal", color: "#ffe08a" }, started_at: "{{now-3600}}", clipped: false,
            segments: [
                seg("working", "-3600", "-1800", "Edit · index.md"),
                seg("waiting", "-1800", "-1740", "Wants to run Bash: git push"),
                seg("working", "-1740", "-300", "Read · notes.md"),
                seg("done", "-300", null, "Finished · 24 m 0 s"),
            ],
            totals: { ready: 0, working: 3300, waiting: 60, done: 300, error: 0 },
        }, over || {});
    }

    function endedEntry(sid, project, over) {
        return Object.assign({
            session_id: sid, project: project, account: { label: "Work", color: "#5aa9e6" }, final_state: "done", detail: "Finished · 3 m 0 s",
            ended_at: "{{now-7500}}", started_at: "{{now-9000}}", duration_s: 1500, working_s: 900, waiting_s: 60, lost: false,
        }, over || {});
    }

    function doc(live, ended, over) {
        return Object.assign({ enabled: true, now: "{{now}}", since: "{{now-86400}}", live: live, ended: ended, ended_count: ended.length }, over || {});
    }

    // the JSON of a document, with the {{now-N}} markers that stand for numbers put back out of their quotes
    function json(d) {
        return JSON.stringify(d).replace(/"(\{\{now[-+0-9]*\}\})"/g, "$1");
    }

    TestCase {
        id: tc
        name: "History"
        when: windowShown

        function sh(cmd) {
            let out = null;
            be.run(cmd, function (r) { out = r; });
            tryVerify(function () { return out !== null; }, 10000);
            return out;
        }

        function put(name, text) {
            sh("printf '%s' '" + text + "' > '" + root.fakeDir + "/" + name + "'");
        }

        function calls() {
            return sh("cat '" + root.fakeDir + "/calls.log' 2>/dev/null").stdout.split("\n").filter(function (l) { return l.length > 0; });
        }

        function callCount(prefix) {
            return calls().filter(function (l) { return l.indexOf(prefix) === 0; }).length;
        }

        function historyCalls() {
            return callCount("clawd-status history");
        }

        function child(name) {
            const item = findChild(popup, name);
            verify(item !== null, "no item named " + name);
            return item;
        }

        function collectNamed(item, name, out) {
            out = out || [];
            if (item.objectName === name) out.push(item);
            for (let i = 0; i < item.children.length; i++) collectNamed(item.children[i], name, out);
            return out;
        }

        // the timeline of the row that is open (every row has one, hidden)
        function openTimeline() {
            const found = collectNamed(popup, "rowTimeline").filter(function (it) { return it.visible; });
            compare(found.length, 1, "open timelines");
            return found[0];
        }

        function setHistory(d) {
            put("history.json", root.json(d));
            pollHistoryNow();
        }

        // one poll of the history, waited for
        function pollHistoryNow() {
            tryVerify(function () { return be.historyCmd === ""; }, 10000);
            const before = be.historyAnswers;
            be.pollHistory();
            tryVerify(function () { return be.historyAnswers > before && be.historyCmd === ""; }, 10000);
            wait(50);
        }

        function session(id, over) {
            return Object.assign({
                session_id: id, project: "proj-" + id, cwd: "/tmp/" + id, state: "working", station: "bash", activity: "bash",
                detail: "Bash · ls", age_s: 5, subagents: 0, host: "konsole", account: { label: "Personal", color: "#ffe08a" },
            }, over || {});
        }

        function setSessions(list) {
            put("sessions.json", JSON.stringify({ sessions: list, quiet: false, most_urgent: list.length ? list[0].state : "", waiting: 0 }));
            const timer = findChild(be, "sessionsTimer");
            timer.stop();
            tryVerify(function () { return Object.keys(be.waiting).filter(function (k) { return k.indexOf(" sessions") >= 0; }).length === 0; }, 10000);
            be.poll();
            tryVerify(function () { return Object.keys(be.waiting).filter(function (k) { return k.indexOf(" sessions") >= 0; }).length === 0; }, 10000);
            wait(50);
            timer.start();
            tryVerify(function () { return be.sessionModel.count === list.length; }, 5000);
        }

        function init() {
            sh("rm -f '" + root.fakeDir + "/calls.log' '" + root.fakeDir + "/history.json' '" + root.fakeDir + "/sessions.json' '"
               + root.fakeDir + "/history.hang' '" + root.fakeDir + "/history.delay'");
            put("services.json", JSON.stringify({ services: [
                { id: "render", name: "Render server", running: true, unit: "render-1.service", busy: 3, busy_known: true, has_busy: true,
                  status: "", can_start: true, can_stop: true, url: "http://127.0.0.1:8000" } ], gpu: null }));
            be.quiet = false;
            be.popupOpen = true;                    // (a test may have left it closed: that reads the history, once)
            tryVerify(function () { return be.historyCmd === ""; }, 10000);
            wait(50);
            be.historyIntervalMs = 15000;
            be.historyTimeoutMs = 20000;
            be.historyOnHint = true;
            be.awayShownMs = 15000;
            be.awayAfterS = 600;
            be.clock = null;
            be.closedAt = 0;
            be.awaySince = 0;
            be.awayText = "";
            be.history = null;
            be.historyFailed = false;
            be.syncEnded();
            popup.selectedId = "";
            popup.recentOpen = false;
            findChild(be, "sessionsTimer").start();
            be.pollServices();                      // the Services section is there, as it is for a real popup
            tryVerify(function () { return be.servicesCmd === "" && be.serviceRows.length > 0; }, 10000);
            sh("rm -f '" + root.fakeDir + "/calls.log'");
        }

        // ---- when the history is asked for ----

        function test_opening_the_popup_reads_the_history_at_once() {
            be.popupOpen = false;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            put("history.json", root.json(root.doc([], [])));
            be.popupOpen = true;
            tryVerify(function () { return historyCalls() === 1; }, 5000);
            tryVerify(function () { return be.history !== null; }, 5000);
            compare(be.historyFailed, false);
        }

        function test_never_while_the_popup_is_closed() {
            be.popupOpen = false;
            be.historyIntervalMs = 100;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            put("history.json", root.json(root.doc([], [])));
            tryVerify(function () { return callCount("clawd-status sessions") >= 1; }, 5000);   // the sessions poll runs, and is not it
            wait(500);
            compare(historyCalls(), 0);
            be.pollHistory();                       // even when asked, it does not run
            wait(200);
            compare(historyCalls(), 0);
            compare(findChild(be, "historyTimer").running, false);
        }

        function test_every_interval_while_open_and_not_after_closing() {
            put("history.json", root.json(root.doc([], [])));
            const timer = findChild(be, "historyTimer");
            compare(timer.interval, 15000);
            compare(timer.running, true);
            be.historyIntervalMs = 120;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            tryVerify(function () { return historyCalls() >= 3; }, 5000);
            be.popupOpen = false;
            compare(timer.running, false);
            wait(300);                              // anything in flight is answered
            const stopped = historyCalls();
            wait(600);
            compare(historyCalls(), stopped);
        }

        function test_quiet_mode_reads_the_history_only_when_the_popup_opens() {
            put("history.json", root.json(root.doc([], [])));
            put("sessions.json", JSON.stringify({ sessions: [], quiet: true, most_urgent: "", waiting: 0 }));   // the poll keeps it quiet
            be.quiet = true;
            tryVerify(function () { return be.quiet; }, 5000);
            be.popupOpen = false;
            be.historyIntervalMs = 100;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            be.popupOpen = true;
            tryVerify(function () { return historyCalls() === 1; }, 5000);
            compare(findChild(be, "historyTimer").running, false);
            wait(700);
            compare(historyCalls(), 1);
            put("sessions.json", JSON.stringify({ sessions: [], quiet: false, most_urgent: "", waiting: 0 }));
            be.quiet = false;                       // and again every interval once quiet mode is off
            compare(findChild(be, "historyTimer").running, true);
            tryVerify(function () { return historyCalls() >= 3; }, 5000);
        }

        function test_the_history_is_off_when_the_script_says_so() {
            setSessions([session("a")]);
            popup.selectedId = "a";
            setHistory(root.doc([], [], { enabled: false }));
            compare(be.historyOff, true);
            compare(child("recent").visible, false);
            compare(child("rowTimeline").visible, false);
            compare(findChild(be, "historyTimer").running, false);
            // the row is as high as a row with its three buttons and nothing else
            const row = child("rowActions");
            compare(row.y, Theme.sizes.row);
            // opened again: asked once more (it may have been switched on), and the sections come back
            be.popupOpen = false;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            put("history.json", root.json(root.doc([root.entry("a")], [])));
            be.popupOpen = true;
            tryVerify(function () { return be.historyOff === false && be.history !== null && be.history.enabled === true; }, 5000);
            compare(child("recent").visible, true);
            compare(child("rowTimeline").visible, true);
            compare(findChild(be, "historyTimer").running, true);
        }

        function test_a_failed_poll_keeps_what_was_known_and_says_when_there_is_nothing() {
            setSessions([session("a"), session("b")]);
            popup.selectedId = "b";
            // nothing yet: the row says so (and so does the Recently finished line)
            compare(child("timelineCaption").text, "No history recorded for this session yet");
            pollHistoryNow();                       // history.json is missing: the script fails
            compare(be.historyFailed, true);
            compare(child("timelineCaption").text, "The history could not be read");
            compare(child("recentSummary").text, "The history could not be read");
            // a good answer, then a failed one: the strip stays
            setHistory(root.doc([root.entry("b")], []));
            compare(be.historyFailed, false);
            verify(collectNamed(popup, "timelineSegment").length === 4);
            sh("rm -f '" + root.fakeDir + "/history.json'");
            pollHistoryNow();
            compare(be.historyFailed, true);
            compare(collectNamed(popup, "timelineSegment").length, 4);
        }

        // ---- a history command that never answers ----

        function test_a_history_poll_that_never_answers_is_dropped_and_asked_again() {
            put("history.json", root.json(root.doc([], [root.endedEntry("e", "blog")])));
            put("history.hang", "");
            be.historyTimeoutMs = 300;
            be.pollHistory();
            tryVerify(function () { return historyCalls() === 1; }, 5000);
            verify(be.historyCmd !== "" && be.historyCmd.indexOf("#") < 0, "the poll is in flight, as it always is: " + be.historyCmd);
            sh("rm -f '" + root.fakeDir + "/history.hang'");
            be.pollHistory();                       // too soon: the poll in flight is still given its time
            wait(100);
            compare(historyCalls(), 1);
            compare(be.history, null);
            wait(300);
            be.pollHistory();                       // past it: given up on and asked again
            verify(be.historyCmd.indexOf(" #") > 0, "the retry has a text of its own: " + be.historyCmd);
            tryVerify(function () { return historyCalls() === 2; }, 5000);
            tryVerify(function () { return be.history !== null && be.historyCmd === ""; }, 5000);
            compare(be.endedModel.count, 1);
            compare(be.historyFailed, false);
            be.pollHistory();                       // and the next one is the plain one again
            verify(be.historyCmd.indexOf("#") < 0, be.historyCmd);
            tryVerify(function () { return be.historyCmd === ""; }, 5000);
        }

        // ---- the room for the history is there from the start, or not at all ----

        // the sessions poll answers with one session, "a", and says the history is on or off
        function setSessionsFlag(on) {
            put("sessions.json", JSON.stringify({ sessions: [session("a")], quiet: false, history: on, most_urgent: "working", waiting: 0 }));
            findChild(be, "sessionsTimer").stop();
            tryVerify(function () { return Object.keys(be.waiting).filter(function (k) { return k.indexOf(" sessions") >= 0; }).length === 0; }, 10000);
            be.poll();
            tryVerify(function () { return Object.keys(be.waiting).filter(function (k) { return k.indexOf(" sessions") >= 0; }).length === 0; }, 10000);
            findChild(be, "sessionsTimer").start();
            wait(50);
        }

        function test_with_the_history_off_nothing_is_made_room_for_before_or_after_the_first_answer() {
            setSessions([session("a")]);
            setSessionsFlag(false);                 // no-history: the sessions poll says so before any history is asked for
            compare(be.history, null);
            compare(be.historyOff, true);
            popup.selectedId = "a";
            compare(child("recent").visible, false);
            compare(child("rowTimeline").visible, false);
            be.popupOpen = false;
            put("history.json", root.json(root.doc([], [], { enabled: false })));
            put("history.delay", "1");              // the answer comes a second after the opening
            be.popupOpen = true;
            wait(300);
            const before = popup.implicitHeight;
            compare(be.history, null);
            tryVerify(function () { return be.history !== null; }, 5000);
            wait(100);
            compare(be.historyOff, true);
            compare(popup.implicitHeight, before);  // the one-time jump: it was not there
            compare(child("recent").visible, false);
            compare(findChild(be, "historyTimer").running, false);
            // it was still asked once: that is when the files that are past their time are deleted
            compare(historyCalls() >= 1, true);
        }

        function test_with_the_history_on_the_room_is_there_before_the_first_answer() {
            setSessions([session("a")]);
            setSessionsFlag(true);
            compare(be.history, null);
            compare(be.historyOff, false);
            popup.selectedId = "a";
            compare(child("recent").visible, true);
            compare(child("rowTimeline").visible, true);
            be.popupOpen = false;
            put("history.json", root.json(root.doc([root.entry("a")], [root.endedEntry("e", "blog")])));
            put("history.delay", "1");
            be.popupOpen = true;
            wait(300);
            const before = popup.implicitHeight;
            compare(be.history, null);
            tryVerify(function () { return be.history !== null; }, 5000);
            wait(100);
            compare(popup.implicitHeight, before);
            compare(child("recent").visible, true);
        }

        function test_a_sessions_answer_without_the_flag_means_the_history_is_on() {
            setSessionsFlag(false);
            compare(be.historyOff, true);
            put("sessions.json", JSON.stringify({ sessions: [], quiet: false, most_urgent: "", waiting: 0 }));
            tryVerify(function () { return be.historyOff === false; }, 5000);
        }

        function test_the_flag_turning_off_while_the_popup_is_open_hides_it_and_turning_on_brings_it_back() {
            setSessions([session("a")]);
            put("history.json", root.json(root.doc([root.entry("a")], [])));
            popup.selectedId = "a";
            pollHistoryNow();
            compare(child("recent").visible, true);
            setSessionsFlag(false);
            compare(child("recent").visible, false);
            compare(child("rowTimeline").visible, false);
            compare(findChild(be, "historyTimer").running, false);
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            const answers = be.historyAnswers;
            setSessionsFlag(true);
            compare(child("recent").visible, true);
            compare(findChild(be, "historyTimer").running, true);
            // switched on while the popup is open: the history is read at once, not when the timer first fires (15 s)
            tryVerify(function () { return be.historyAnswers > answers; }, 5000);
            compare(historyCalls(), 1);
        }

        function test_the_flag_turning_on_while_the_popup_is_closed_reads_nothing() {
            setSessionsFlag(false);
            be.popupOpen = false;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            put("history.json", root.json(root.doc([], [])));
            setSessionsFlag(true);
            wait(400);
            compare(historyCalls(), 0);
        }

        // ---- the strip ----

        function test_an_opened_row_shows_its_timeline() {
            setSessions([session("a"), session("b")]);
            setHistory(root.doc([root.entry("a"), root.entry("b", { segments: [root.seg("working", "-100", null, "Thinking")], totals: { working: 100 } })], []));
            compare(child("rowTimeline").visible, false);      // closed rows have none
            popup.selectedId = "a";
            const timeline = child("rowTimeline");
            compare(timeline.visible, true);
            const track = child("timelineTrack");
            const pieces = collectNamed(timeline, "timelineSegment");
            compare(pieces.length, 4);
            compare(track.height, Theme.sizes.timeline);
            // whole pixels, side by side, and together as wide as the strip
            let x = 0;
            for (let i = 0; i < pieces.length; i++) {
                compare(pieces[i].x, x, "segment " + i + " starts where the one before ends");
                verify(Number.isInteger(pieces[i].width) && pieces[i].width > 0, "segment " + i + " is " + pieces[i].width + " wide");
                compare(pieces[i].height, Theme.sizes.timeline);
                x += pieces[i].width;
            }
            compare(x, track.width);
            // the colours of the states
            compare(String(pieces[0].color), String(Theme.colors.working));
            compare(String(pieces[1].color), String(Theme.colors.waiting));
            compare(String(pieces[3].color), String(Theme.colors.done));
            // 1800 s of 3600 s of work: half the strip
            verify(Math.abs(pieces[0].width - track.width * 1800 / 3600) <= 3, "the first segment is " + pieces[0].width);
            // the line under it
            compare(child("timelineCaption").text, "Working 55 m · waiting 1 m · finished 5 m ago");
            compare(child("timelineCaption").textFormat, Text.PlainText);
            compare(child("timelineWindow").visible, false);
            // across the width of the row, inside its padding
            compare(timeline.width, popup.width - 2 * Theme.gaps.card - 2 * Theme.gaps.large);
            // the other row, opened instead, has its own
            popup.selectedId = "b";
            compare(collectNamed(openTimeline(), "timelineSegment").length, 1);
            compare(collectNamed(openTimeline(), "timelineCaption")[0].text, "Working 1 m");
        }

        function test_a_window_cut_by_the_script_is_labelled() {
            setSessions([session("a")]);
            popup.selectedId = "a";
            setHistory(root.doc([root.entry("a", { clipped: true })], []));
            compare(child("timelineWindow").visible, true);
            compare(child("timelineWindow").text, "last 24 h");
        }

        function test_a_three_second_wait_is_still_seen() {
            setSessions([session("a")]);
            popup.selectedId = "a";
            setHistory(root.doc([root.entry("a", { segments: [
                root.seg("working", "-3600", "-1800", "a"), root.seg("waiting", "-1800", "-1797", "Wants to run Bash: ls"),
                root.seg("working", "-1797", null, "b")], totals: { working: 3597, waiting: 3 } })], []));
            const pieces = collectNamed(child("rowTimeline"), "timelineSegment");
            compare(pieces.length, 3);
            verify(pieces[1].width >= Theme.sizes.timelineMin, "the wait is " + pieces[1].width + " px");
            compare(pieces[0].width + pieces[1].width + pieces[2].width, child("timelineTrack").width);
        }

        function test_hovering_a_segment_names_it_in_plain_text() {
            setSessions([session("a")]);
            popup.selectedId = "a";
            const markup = "<b>Edit</b> <img src=x> &amp; index.md";
            setHistory(root.doc([root.entry("a", { segments: [
                root.seg("working", "-3600", "-1800", markup), root.seg("done", "-1800", null, "Finished · 30 m 0 s")] })], []));
            const timeline = child("rowTimeline");
            const pieces = collectNamed(timeline, "timelineSegment");
            const first = pieces[0].mapToItem(popup, pieces[0].width / 2, 4);
            mouseMove(popup, first.x, first.y);
            tryVerify(function () { return timeline.tipText.length > 0; }, 5000);
            verify(/^Working \d\d:\d\d–\d\d:\d\d · /.test(timeline.tipText), timeline.tipText);
            verify(timeline.tipText.indexOf(markup) >= 0, "the detail is shown as it is: " + timeline.tipText);
            const tip = child("timelineHover").data.filter(function (it) { return it.objectName === "timelineTip"; })[0];
            verify(tip !== undefined, "no tooltip on the strip");
            compare(tip.contentItem.textFormat, Text.PlainText);
            compare(tip.contentItem.text, timeline.tipText);
            const second = pieces[1].mapToItem(popup, pieces[1].width / 2, 4);
            mouseMove(popup, second.x, second.y);
            tryVerify(function () { return timeline.tipText.indexOf("Finished ") === 0; }, 5000);
            verify(timeline.tipText.indexOf("–now · Finished · 30 m 0 s") > 0, timeline.tipText);
            mouseMove(popup, 2, 2);
            tryVerify(function () { return timeline.tipText === ""; }, 5000);
        }

        function test_opening_a_row_does_not_change_its_height_when_the_history_arrives() {
            setSessions([session("a")]);
            popup.selectedId = "a";
            tryVerify(function () { return child("rowTimeline").visible; }, 5000);
            wait(300);                              // the list settles on the opened row's height
            const before = popup.implicitHeight;
            const actions = child("rowActions").mapToItem(popup, 0, 0).y;
            setHistory(root.doc([root.entry("a")], []));
            compare(popup.implicitHeight, before);
            compare(child("rowActions").mapToItem(popup, 0, 0).y, actions);
        }

        function test_the_texts_of_a_session_are_plain() {
            setSessions([session("a")]);
            popup.selectedId = "a";
            setHistory(root.doc([root.entry("a", { segments: [root.seg("working", "-600", null, "<i>x</i>")] })], [root.endedEntry("e", "<b>proj</b>")]));
            popup.recentOpen = true;
            tryVerify(function () { return findChild(popup, "recentProject") !== null; }, 5000);
            const texts = [];
            (function walk(item) {
                if (item.textFormat !== undefined && item.visible) texts.push(item);
                for (let i = 0; i < item.children.length; i++) walk(item.children[i]);
            })(popup);
            verify(texts.length > 30);
            for (let i = 0; i < texts.length; i++) compare(texts[i].textFormat, Text.PlainText, "text '" + texts[i].text + "'");
            compare(child("recentProject").text, "<b>proj</b>");
        }

        // ---- Recently finished ----

        function endedList(count, over) {
            const list = [];
            for (let i = 0; i < count; i++) {
                list.push(root.endedEntry("e" + i, ["docs-site", "api-server", "sketchbook", "sandbox", "my-project", "blog", "notes", "site"][i % 8],
                                          Object.assign({ ended_at: "{{now-" + (600 + 900 * i) + "}}" }, over || {})));
            }
            return list;
        }

        function test_the_list_is_one_line_until_it_is_opened() {
            setHistory(root.doc([], endedList(3)));
            compare(child("recentSummary").text, "3 sessions ended in the last 24 h");
            compare(child("recentList").visible, false);
            compare(child("recentToggle").height, Theme.sizes.control);
            mouseClick(child("recentToggle"));
            compare(popup.recentOpen, true);
            compare(child("recentList").visible, true);
            tryVerify(function () { return collectNamed(child("recentList"), "recentRow").length === 3; }, 5000);
            compare(child("recentProject").text, "docs-site");
            compare(child("recentAccount").text, "Work");
            compare(String(child("recentAccount").color), "#5aa9e6");
            compare(child("recentState").text, "Finished");
            compare(child("recentEnded").text, "ended 10 m ago");
            compare(child("recentTotal").text, "25 m in all");
            mouseClick(child("recentToggle"));
            compare(child("recentList").visible, false);
            compare(popup.recentOpen, false);
        }

        function test_one_session_and_none() {
            setHistory(root.doc([], endedList(1)));
            compare(child("recentSummary").text, "1 session ended in the last 24 h");
            setHistory(root.doc([], []));
            compare(child("recentSummary").text, "No sessions ended in the last 24 h");
            compare(child("recent").visible, true);            // the line is there: Services does not move when the first one ends
            mouseClick(child("recentToggle"));                 // nothing to open
            compare(child("recentList").visible, false);
            compare(child("recentChevron").visible, false);
        }

        function test_the_list_is_closed_each_time_the_popup_is() {
            setHistory(root.doc([], endedList(2)));
            popup.recentOpen = true;
            be.popupOpen = false;
            compare(popup.recentOpen, false);
        }

        function test_the_closed_line_does_not_move_the_services_section() {
            setHistory(root.doc([], []));
            tryVerify(function () { return child("services").visible; }, 5000);
            const y = child("services").mapToItem(popup, 0, 0).y;
            const height = popup.implicitHeight;
            setHistory(root.doc([], endedList(5)));
            compare(child("services").mapToItem(popup, 0, 0).y, y);
            compare(popup.implicitHeight, height);
            // opening it is the user's own doing: it makes room, four rows of it
            popup.recentOpen = true;
            const rows = Math.min(5, 4);
            compare(Theme.sizes.recentRows, 4);
            tryCompare(child("recentList"), "height", rows * Theme.sizes.recentRow + (rows - 1) * Theme.gaps.small);
            tryCompare(child("services").mapToItem(popup, 0, 0), "y", y + child("recentList").height + Theme.gaps.small);
            popup.recentOpen = false;
            wait(50);
            compare(child("services").mapToItem(popup, 0, 0).y, y);
        }

        function test_the_list_scrolls_past_four_rows() {
            setHistory(root.doc([], endedList(7)));
            popup.recentOpen = true;
            const list = child("recentList");
            tryCompare(list, "height", 4 * Theme.sizes.recentRow + 3 * Theme.gaps.small);
            verify(list.contentHeight > list.height);
            compare(list.interactive, true);
            setHistory(root.doc([], endedList(3)));
            tryCompare(list, "height", 3 * Theme.sizes.recentRow + 2 * Theme.gaps.small);
            compare(list.interactive, false);
        }

        function test_a_poll_updates_the_rows_in_place() {
            setHistory(root.doc([], endedList(3)));
            popup.recentOpen = true;
            tryVerify(function () { return collectNamed(child("recentList"), "recentRow").length === 3; }, 5000);
            const first = collectNamed(child("recentList"), "recentRow")[0];
            const key = first.key;
            const ended = first.endedText;
            setHistory(root.doc([], endedList(3, { final_state: "error" })));
            compare(collectNamed(child("recentList"), "recentRow")[0], first);     // the same item
            compare(first.key, key);
            compare(first.stateText, "Error");
            compare(String(first.stateColor), String(Theme.colors.error));
            compare(first.endedText, ended);
            // one more ended: it appears, the others stay
            const four = endedList(4);
            four.unshift(root.endedEntry("fresh", "newest", { ended_at: "{{now-5}}" }));
            setHistory(root.doc([], four));
            compare(be.endedModel.count, 5);
            compare(be.endedModel.get(0).key, "fresh");
            compare(be.endedModel.get(0).endedText, "ended just now");
        }

        function test_rows_follow_the_columns_of_the_session_list() {
            setSessions([session("a")]);
            setHistory(root.doc([], endedList(2)));
            popup.recentOpen = true;
            tryVerify(function () { return findChild(popup, "recentDot") !== null; }, 5000);
            compare(child("recentDot").mapToItem(popup, 0, 0).x, child("rowDot").mapToItem(popup, 0, 0).x);
            compare(child("recentProject").mapToItem(popup, 0, 0).x, child("rowProject").mapToItem(popup, 0, 0).x);
            compare(child("recentAccount").mapToItem(popup, 0, 0).x, child("rowAccount").mapToItem(popup, 0, 0).x);
            // one set of widths, the theme's
            compare(child("recentProject").width, Theme.sizes.colProject);
            compare(child("rowProject").parent.width, Theme.sizes.colProject);     // the column: the name and the session's chip
            compare(child("recentAccount").width, Theme.sizes.colAccount);
            compare(child("rowAccount").width, Theme.sizes.colAccount);
            compare(child("recentTotal").width, Theme.sizes.colTotal);
            compare(child("recentEnded").width, Theme.sizes.colEnded);
            const right = child("recentEnded").mapToItem(popup, 0, 0).x + child("recentEnded").width;
            compare(right, child("rowState").mapToItem(popup, 0, 0).x + child("rowState").width);
        }

        // ---- while you were away ----

        function awayDoc() {
            // one session started to wait 5 minutes ago, one finished 3 minutes ago, one ended 4 minutes ago, one is as it was
            return root.doc([
                root.entry("a", { segments: [root.seg("working", "-3600", "-300", "x"), root.seg("waiting", "-300", null, "Wants to run Bash: ls")] }),
                root.entry("b", { segments: [root.seg("working", "-3600", "-180", "x"), root.seg("done", "-180", null, "Finished")] }),
                root.entry("c", { segments: [root.seg("working", "-3600", null, "x")] }),
            ], [root.endedEntry("e", "blog", { ended_at: "{{now-240}}" })]);
        }

        function reopenAfter(seconds) {
            be.popupOpen = false;
            be.closedAt = be.nowSeconds() - seconds;
            put("history.json", root.json(awayDoc()));
            be.popupOpen = true;
            tryVerify(function () { return historyCalls() >= 1 && be.historyCmd === ""; }, 5000);
            wait(50);
        }

        function test_after_a_long_absence_the_header_says_what_changed() {
            reopenAfter(1200);
            compare(be.awayText, "1 needs you · 1 finished · 1 ended since you last looked");
            compare(child("headerSummary").text, be.awayText);
            compare(String(child("headerSummary").color), String(Theme.colors.text));
        }

        function test_the_note_goes_after_a_while_and_with_the_popup() {
            setSessions([session("a")]);
            be.awayShownMs = 300;
            reopenAfter(1200);
            compare(be.awayText.length > 0, true);
            tryVerify(function () { return be.awayText === ""; }, 5000);
            compare(child("headerSummary").text, "1 working");
            compare(String(child("headerSummary").color), String(Theme.colors.textSecondary));
            be.awayShownMs = 15000;
            reopenAfter(1200);
            compare(be.awayText.length > 0, true);
            be.popupOpen = false;
            compare(be.awayText, "");
        }

        function test_not_after_a_short_absence_nor_on_the_first_opening() {
            reopenAfter(300);
            compare(be.awayText, "");
            reopenAfter(1200);
            verify(be.awayText.length > 0);
            be.popupOpen = false;
            be.closedAt = 0;                        // never seen closed
            be.popupOpen = true;
            tryVerify(function () { return be.historyCmd === ""; }, 5000);
            wait(100);
            compare(be.awayText, "");
        }

        function test_ten_minutes_exactly_is_not_long_enough_and_one_second_more_is() {
            const R = Math.floor(Date.now() / 1000);
            be.clock = function () { return R; };
            for (const row of [{ gap: 600, away: false }, { gap: 601, away: true }]) {
                be.popupOpen = false;
                compare(be.closedAt, R);            // the closing is stamped by the same clock
                be.closedAt = R - row.gap;
                put("history.json", root.json(awayDoc()));
                be.popupOpen = true;
                tryVerify(function () { return be.historyCmd === ""; }, 5000);
                wait(50);
                compare(be.awayText.length > 0, row.away, "closed for " + row.gap + " s");
            }
        }

        function test_nothing_new_says_nothing() {
            be.popupOpen = false;
            be.closedAt = be.nowSeconds() - 100;    // well, ten minutes plus: but the history says nothing happened since
            be.awayAfterS = 10;
            put("history.json", root.json(root.doc([root.entry("c", { segments: [root.seg("working", "-3600", null, "x")] })], [])));
            be.popupOpen = true;
            tryVerify(function () { return be.historyCmd === "" && be.historyAnswers > 0 && be.history !== null; }, 5000);
            wait(100);
            compare(be.awayText, "");
        }

        function test_with_the_history_off_or_failed_it_says_nothing() {
            be.popupOpen = false;
            be.closedAt = be.nowSeconds() - 1200;
            put("history.json", root.json(root.doc([], [], { enabled: false })));
            be.popupOpen = true;
            tryVerify(function () { return be.historyOff; }, 5000);
            compare(be.awayText, "");
            be.popupOpen = false;
            be.closedAt = be.nowSeconds() - 1200;
            sh("rm -f '" + root.fakeDir + "/history.json'");
            be.popupOpen = true;
            tryVerify(function () { return be.historyFailed; }, 5000);
            compare(be.awayText, "");
        }
    }
}
