// QtTest for the tokens and the context in the popup, on the real Backend.qml and Popup.qml: when `clawd-status usage` is asked,
// what a row, an opened row and the line under the list show of its answer, and that nothing is shown when usage is off, unknown
// or failed. tests/test_widget_qml.py stages a copy of package/contents next to this file (../pkg) and points paths.js at
// tests/fakebin_widget, whose clawd-status answers `usage` from ../fake/usage.json. Nothing here reads a transcript.
import QtQuick
import QtTest 1.2
import "../pkg/contents/ui"
import "../pkg/contents/code/theme.mjs" as Theme

Item {
    id: root
    width: 1100            // the popup is as wide as its office (Open plan: 1072)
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
    }

    // ---- canned documents ----

    function entry(sid, over) {
        return Object.assign({
            session_id: sid, account: { label: "Personal", color: "#ffe08a" }, model: "example-model-large", context_tokens: 124000,
            context_limit: 200000, tokens: 1800000, total_tokens: { input: 1200000, output: 84000, cache_read: 9100000, cache_write: 310000 },
            agent_tokens: 0, complete: true,
        }, over || {});
    }

    function doc(sessions, accounts, over) {
        return Object.assign({ enabled: true, now: 1800000000, priced: false, sessions: sessions, accounts: accounts || [] }, over || {});
    }

    function account(label, color, tokens, over) {
        return Object.assign({ label: label, color: color, sessions: 1, tokens: tokens,
                               total_tokens: { input: tokens, output: 0, cache_read: 0, cache_write: 0 } }, over || {});
    }

    TestCase {
        id: tc
        name: "Usage"
        when: windowShown

        function sh(cmd) {
            let out = null;
            be.run(cmd, function (r) { out = r; });
            tryVerify(function () { return out !== null; }, 10000);
            return out;
        }

        function put(name, text) {
            sh("printf '%s' '" + text.replace(/'/g, "'\\''") + "' > '" + root.fakeDir + "/" + name + "'");
        }

        function calls() {
            return sh("cat '" + root.fakeDir + "/calls.log' 2>/dev/null").stdout.split("\n").filter(function (l) { return l.length > 0; });
        }

        function callCount(prefix) {
            return calls().filter(function (l) { return l.indexOf(prefix) === 0; }).length;
        }

        function usageCalls() {
            return callCount("clawd-status usage");
        }

        function collectNamed(item, name, out) {
            out = out || [];
            if (item.objectName === name) out.push(item);
            for (let i = 0; i < item.children.length; i++) collectNamed(item.children[i], name, out);
            return out;
        }

        function child(name) {
            const item = findChild(popup, name);
            verify(item !== null, "no item named " + name);
            return item;
        }

        // the accounts the totals line has, and the meters that have something to say (every row has the column while usage is on)
        function accountTexts() {
            return collectNamed(child("usageFooter"), "usageAccount").map(function (a) { return a.text; });
        }

        function litMeters() {
            return collectNamed(popup, "rowContext").filter(function (m) {
                return m.visible && collectNamed(m, "contextText")[0].text !== "";
            });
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

        // one poll of usage, waited for
        function pollUsageNow() {
            tryVerify(function () { return be.usage.cmd === ""; }, 10000);
            const before = be.usage.answers;
            be.usage.poll();
            tryVerify(function () { return be.usage.answers > before && be.usage.cmd === ""; }, 10000);
            wait(50);
        }

        function setUsage(d) {
            put("usage.json", JSON.stringify(d));
            pollUsageNow();
        }

        function init() {
            sh("rm -f '" + root.fakeDir + "/calls.log' '" + root.fakeDir + "/usage.json' '" + root.fakeDir + "/sessions.json' '"
               + root.fakeDir + "/usage.hang' '" + root.fakeDir + "/usage.delay' '" + root.fakeDir + "/history.json'");
            put("services.json", JSON.stringify({ services: [], gpu: null }));
            be.quiet = false;
            be.popupOpen = true;
            tryVerify(function () { return be.usage.cmd === ""; }, 10000);
            wait(50);
            be.usage.intervalMs = 15000;
            be.usage.timeoutMs = 20000;
            be.usage.doc = null;
            be.usage.docText = "";
            be.usage.failed = false;
            be.usage.failures = 0;
            be.usage.hint = true;
            popup.selectedId = "";
            findChild(be, "sessionsTimer").start();
            sh("rm -f '" + root.fakeDir + "/calls.log'");
        }

        // ---- when usage is asked for ----

        function test_opening_the_popup_asks_once() {
            be.popupOpen = false;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            put("usage.json", JSON.stringify(root.doc([], [])));
            be.popupOpen = true;
            tryVerify(function () { return usageCalls() === 1; }, 5000);
            tryVerify(function () { return be.usage.doc !== null; }, 5000);
            compare(be.usage.failed, false);
        }

        function test_never_while_the_popup_is_closed_and_every_interval_while_it_is_open() {
            put("usage.json", JSON.stringify(root.doc([], [])));
            const timer = findChild(be.usage, "usageTimer");
            compare(timer.interval, 15000);
            compare(timer.running, true);
            be.usage.intervalMs = 120;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            tryVerify(function () { return usageCalls() >= 3; }, 5000);
            be.popupOpen = false;
            compare(timer.running, false);
            wait(300);                               // anything in flight is answered
            const stopped = usageCalls();
            wait(600);
            compare(usageCalls(), stopped);
            be.usage.poll();                         // even when asked, it does not run
            wait(200);
            compare(usageCalls(), stopped);
        }

        function test_the_sessions_poll_never_asks_for_it() {
            be.popupOpen = false;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            tryVerify(function () { return callCount("clawd-status sessions") >= 2; }, 8000);
            compare(usageCalls(), 0);
        }

        function test_quiet_mode_asks_only_when_the_popup_opens() {
            put("usage.json", JSON.stringify(root.doc([], [])));
            put("sessions.json", JSON.stringify({ sessions: [], quiet: true, most_urgent: "", waiting: 0 }));
            be.quiet = true;
            tryVerify(function () { return be.quiet; }, 5000);
            be.popupOpen = false;
            be.usage.intervalMs = 100;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            be.popupOpen = true;
            tryVerify(function () { return usageCalls() === 1; }, 5000);
            compare(findChild(be.usage, "usageTimer").running, false);
            wait(700);
            compare(usageCalls(), 1);
            put("sessions.json", JSON.stringify({ sessions: [], quiet: false, most_urgent: "", waiting: 0 }));
            be.quiet = false;                        // and every interval once quiet mode is off
            compare(findChild(be.usage, "usageTimer").running, true);
            tryVerify(function () { return usageCalls() >= 3; }, 5000);
        }

        function test_an_answer_that_says_off_stops_the_timer_and_the_next_opening_asks_again() {
            setSessions([session("a")]);
            setUsage(root.doc([root.entry("a")], [root.account("Personal", "#ffe08a", 5)]));
            compare(child("usageFooter").visible, true);
            setUsage({ enabled: false, now: 1800000000, priced: false, sessions: [], accounts: [] });
            compare(be.usage.off, true);
            compare(findChild(be.usage, "usageTimer").running, false);
            compare(child("usageFooter").visible, false);
            compare(collectNamed(popup, "rowContext").filter(function (m) { return m.visible; }).length, 0);      // the column goes too
            be.popupOpen = false;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            put("usage.json", JSON.stringify(root.doc([root.entry("a")], [root.account("Personal", "#ffe08a", 5)])));
            be.popupOpen = true;
            tryVerify(function () { return be.usage.off === false && be.usage.doc !== null && be.usage.doc.enabled === true; }, 5000);
            compare(usageCalls(), 1);
            compare(findChild(be.usage, "usageTimer").running, true);
            compare(child("usageFooter").visible, true);
        }

        // ---- a poll that fails, or that never answers ----

        function test_a_failed_poll_shows_nothing_and_prints_nothing() {
            setSessions([session("a")]);
            pollUsageNow();                          // usage.json is missing: the script fails
            compare(be.usage.failed, true);
            compare(be.usage.doc, null);
            compare(accountTexts().length, 0);
            compare(litMeters().length, 0);
        }

        function test_one_failed_poll_keeps_what_was_known_and_three_forget_it() {
            setSessions([session("a")]);
            setUsage(root.doc([root.entry("a")], [root.account("Personal", "#ffe08a", 5)]));
            compare(child("usageFooter").visible, true);
            sh("rm -f '" + root.fakeDir + "/usage.json'");
            pollUsageNow();
            compare(be.usage.failed, true);
            compare(accountTexts().length, 1);
            pollUsageNow();
            compare(accountTexts().length, 1);
            pollUsageNow();                          // the third one in a row
            compare(be.usage.doc, null);
            compare(accountTexts().length, 0);
            put("usage.json", JSON.stringify(root.doc([root.entry("a")], [root.account("Personal", "#ffe08a", 5)])));
            pollUsageNow();
            compare(be.usage.failed, false);
            compare(accountTexts().length, 1);
        }

        function test_an_answer_that_is_not_a_document_is_a_failure() {
            for (const text of ['not json', '[]', '{"enabled":true}', '{"enabled":"yes","sessions":[],"accounts":[]}', '{"enabled":true,"sessions":5,"accounts":[]}',
                                '{"enabled":true,"sessions":[],"accounts":{}}', '5', 'null']) {
                put("usage.json", text);
                be.usage.failed = false;
                pollUsageNow();
                compare(be.usage.failed, true, text);
            }
        }

        function test_a_poll_that_never_answers_is_dropped_and_asked_again() {
            put("usage.json", JSON.stringify(root.doc([], [])));
            put("usage.hang", "");
            be.usage.timeoutMs = 300;
            be.usage.poll();
            tryVerify(function () { return usageCalls() === 1; }, 5000);
            verify(be.usage.cmd !== "" && be.usage.cmd.indexOf("#") < 0, "the poll is in flight, as it always is: " + be.usage.cmd);
            sh("rm -f '" + root.fakeDir + "/usage.hang'");
            be.usage.poll();                         // too soon: the poll in flight is still given its time
            wait(100);
            compare(usageCalls(), 1);
            wait(300);
            be.usage.poll();                         // past it: given up on and asked again
            verify(be.usage.cmd.indexOf(" #") > 0, "the retry has a text of its own: " + be.usage.cmd);
            tryVerify(function () { return usageCalls() === 2; }, 5000);
            tryVerify(function () { return be.usage.doc !== null && be.usage.cmd === ""; }, 5000);
            compare(be.usage.failed, false);
            be.usage.poll();                         // and the next one is the plain one again
            verify(be.usage.cmd.indexOf("#") < 0, be.usage.cmd);
            tryVerify(function () { return be.usage.cmd === ""; }, 5000);
        }

        // ---- what the rows show ----

        function rowMeter(sid) {
            const headers = collectNamed(popup, "rowHeader").filter(function (h) { return h.parent.sid === sid; });
            compare(headers.length, 1);
            return collectNamed(headers[0], "rowContext")[0];
        }

        function test_a_row_shows_the_context_and_an_unknown_one_shows_nothing() {
            setSessions([session("a"), session("b"), session("c"), session("d")]);
            setUsage(root.doc([
                root.entry("a"),                                                       // 62 %
                root.entry("b", { context_limit: undefined }),                         // the size only
                root.entry("c", { context_tokens: undefined }),                        // just compacted
            ], [root.account("Personal", "#ffe08a", 5400000)]));
            const text = function (sid) { return collectNamed(rowMeter(sid), "contextText")[0].text; };
            compare(rowMeter("a").visible, true);
            compare(text("a"), "62% ctx");
            compare(text("b"), "124k ctx");
            compare(litMeters().length, 2);
            compare(text("c"), "");                                                     // just compacted: the column is there and empty
            compare(text("d"), "");                                                     // no numbers for it at all
            compare(rowMeter("a").tipText, "Context 124k of 200k (62%) · 1.8M tokens this session · model example-model-large");
            // a document that has a different number for it makes the row say so, without being rebuilt
            setUsage(root.doc([root.entry("a", { context_tokens: 190000 })], []));
            compare(text("a"), "95% ctx");
            compare(String(collectNamed(rowMeter("a"), "contextText")[0].color), String(Theme.colors.waiting));
        }

        function test_the_meters_tooltip_shows_on_hover() {
            setSessions([session("a")]);
            setUsage(root.doc([root.entry("a")], []));
            const meter = rowMeter("a");
            const tip = findChild(meter, "contextTip");
            compare(tip.visible, false);
            mouseMove(meter, meter.width / 2, meter.height / 2);
            tryVerify(function () { return tip.visible; }, 3000);
            compare(tip.text, meter.tipText);
            mouseMove(root, 1, 1);
            tryVerify(function () { return !tip.visible; }, 3000);
        }

        function test_an_estimate_is_in_the_tooltip_only_with_a_price_table() {
            setSessions([session("a")]);
            setUsage(root.doc([root.entry("a", { cost_estimate: 1.2 })], [], { priced: false }));
            verify(rowMeter("a").tipText.indexOf("≈") < 0, rowMeter("a").tipText);
            setUsage(root.doc([root.entry("a", { cost_estimate: 1.2 })], [], { priced: true, currency: "$" }));
            verify(rowMeter("a").tipText.endsWith(" · ≈ $1.20"), rowMeter("a").tipText);
        }

        function test_an_opened_row_has_the_split_and_a_closed_one_does_not() {
            setSessions([session("a"), session("b")]);
            setUsage(root.doc([root.entry("a", { agent_tokens: 400000 })], []));
            const line = function () { return collectNamed(popup, "rowUsage").filter(function (l) { return l.visible; }); };
            compare(line().length, 0);
            popup.selectedId = "a";
            wait(50);
            compare(line().length, 1);
            compare(line()[0].text, "in 1.2M · out 84k · cache read 9.1M · cache write 310k");
            popup.selectedId = "b";                    // a session with no numbers: no line, and no room for one
            wait(50);
            compare(line().length, 0);
        }

        function test_the_totals_of_the_accounts_are_under_the_list_in_their_colours() {
            setSessions([session("a"), session("b", { account: { label: "Work", color: "#5aa9e6" } })]);
            setUsage(root.doc([root.entry("a"), root.entry("b", { account: { label: "Work", color: "#5aa9e6" } })], [
                root.account("Personal", "#ffe08a", 3100000), root.account("Work", "#5aa9e6", 870000),
            ]));
            const footer = child("usageFooter");
            compare(footer.visible, true);
            const accounts = collectNamed(footer, "usageAccount");
            compare(accounts.map(function (a) { return a.text; }), ["Personal 3.1M", "Work 870k"]);
            compare(accounts.map(function (a) { return String(a.color); }), ["#ffe08a", "#5aa9e6"]);
            compare(child("usageTitle").text, "Tokens");
        }

        function test_an_account_label_that_looks_like_markup_is_shown_as_it_is() {
            setSessions([session("a")]);
            setUsage(root.doc([root.entry("a")], [root.account("<b>Pwn</b>", "#ffe08a", 5000)]));
            const accounts = collectNamed(child("usageFooter"), "usageAccount");
            compare(accounts[0].text, "<b>Pwn</b> 5k");
            compare(accounts[0].textFormat, Text.PlainText);
        }

        function test_a_session_that_is_not_in_the_list_is_not_shown_and_costs_nothing() {
            setSessions([session("a")]);
            setUsage(root.doc([root.entry("gone"), root.entry("a")], []));
            compare(collectNamed(popup, "rowContext").length, 1);
            compare(rowMeter("a").visible, true);
        }

        function test_the_rows_keep_their_height_and_the_list_its_columns() {
            setSessions([session("a"), session("b")]);
            const before = popup.implicitHeight;
            setUsage(root.doc([root.entry("a")], []));
            const headers = collectNamed(popup, "rowHeader");
            for (let i = 0; i < headers.length; i++) compare(headers[i].height, Theme.sizes.row);
            compare(popup.implicitHeight, before);          // no totals line without an account that has numbers
        }

        // ---- known before the first answer, and nothing moves when it comes ----

        function test_the_sessions_poll_says_usage_is_off_before_any_answer() {
            setSessions([session("a")]);
            compare(be.usage.shown, true);
            put("sessions.json", JSON.stringify({ sessions: [session("a")], quiet: false, history: true, usage: false, most_urgent: "working", waiting: 0 }));
            findChild(be, "sessionsTimer").stop();
            tryVerify(function () { return Object.keys(be.waiting).filter(function (k) { return k.indexOf(" sessions") >= 0; }).length === 0; }, 10000);
            be.poll();
            tryVerify(function () { return be.usage.hint === false; }, 5000);
            compare(be.usage.doc, null);                      // no usage answer has come, and none is needed to know
            compare(be.usage.shown, false);
            compare(child("usageFooter").visible, false);
            compare(collectNamed(popup, "rowContext").filter(function (m) { return m.visible; }).length, 0);
            compare(findChild(be.usage, "usageTimer").running, false);
            // switched on again while the popup is open: asked at once
            put("usage.json", JSON.stringify(root.doc([root.entry("a")], [root.account("Personal", "#ffe08a", 5)])));
            put("sessions.json", JSON.stringify({ sessions: [session("a")], quiet: false, history: true, usage: true, most_urgent: "working", waiting: 0 }));
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            be.poll();
            tryVerify(function () { return be.usage.hint === true && be.usage.doc !== null; }, 5000);
            compare(child("usageFooter").visible, true);
            findChild(be, "sessionsTimer").start();
        }

        function test_the_first_numbers_move_nothing_and_leave_no_column_to_reflow() {
            setSessions([session("a"), session("b")]);
            const before = popup.implicitHeight;
            const recent = child("recent").mapToItem(popup, 0, 0).y;
            const detail = collectNamed(popup, "rowDetail")[0];
            const width = detail.width;
            compare(child("usageFooter").visible, true);      // reserved while the answer has not come
            setUsage(root.doc([root.entry("a"), root.entry("b")], [root.account("Personal", "#ffe08a", 5000)]));
            compare(accountTexts(), ["Personal 5k"]);
            compare(popup.implicitHeight, before);
            compare(child("recent").mapToItem(popup, 0, 0).y, recent);
            compare(detail.width, width);
            // a context going away (a compaction) leaves the detail where it was
            setUsage(root.doc([root.entry("a", { context_tokens: undefined }), root.entry("b")], [root.account("Personal", "#ffe08a", 5000)]));
            compare(detail.width, width);
            compare(litMeters().length, 1);
        }
    }
}
