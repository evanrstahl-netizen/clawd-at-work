// QtTest for the office and the session list on the real Backend.qml and Popup.qml, fed by the fake clawd-status (tests/fakebin_widget):
// what `clawd-status sessions` says about a session's agents, and about a session that has only a count of subagents (an older
// script), arrives as Clawds in the office and as lines in the list. tests/test_widget_qml.py stages the package next to this file.
import QtQuick
import QtTest 1.2
import "../pkg/contents/ui"

Item {
    id: root
    width: 900
    height: 1500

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

    function session(id, project, state, station, extra) {
        return Object.assign({
            session_id: id, project: project, cwd: "/home/user/projects/" + project, state: state, station: station,
            activity: "none", detail: "Detail of " + project, subagents: 0, host: "konsole", age_s: 60,
            account: { label: "Personal", color: "#ffe08a" },
        }, extra || {});
    }

    TestCase {
        id: tc
        name: "OfficeAgents"
        when: windowShown

        function sh(cmd) {
            let out = null;
            be.run(cmd, function (r) { out = r; });
            tryVerify(function () { return out !== null; }, 10000);
            return out;
        }

        // The fake script prints this file; the JSON has no single quote, so it goes through the shell as it is.
        function say(list) {
            const doc = JSON.stringify({ sessions: list, quiet: false, most_urgent: "working", waiting: 0 });
            verify(doc.indexOf("'") < 0);
            sh("printf '%s' '" + doc + "' > '" + root.fakeDir + "/sessions.json'");
        }

        function collect(item, test, out) {
            out = out || [];
            if (test(item)) out.push(item);
            for (let i = 0; i < item.children.length; i++) collect(item.children[i], test, out);
            return out;
        }

        function clawds() {
            return collect(popup, function (it) { return it.objectName === "clawd"; });
        }

        function cleanup() {
            sh("rm -f '" + root.fakeDir + "/sessions.json'");
        }

        function test_agents_from_the_status_script_become_clawds_and_lines() {
            const a = root.session("a", "docs-site", "working", "meeting", { activity: "think", agents: [
                { id: "x1", type: "explore", activity: "brief", detail: "", waiting: false, since: 100 },
                { id: "x2", type: "explore", activity: "read", detail: "Read · README.md", waiting: false, since: 101 },
                { id: "x3", type: "general", activity: "bash", detail: "Wants to run Bash: npm publish", waiting: true, since: 102 },
            ], subagents: 3 });
            const b = root.session("b", "blog", "working", "write", { activity: "write" });
            say([a, b]);
            tryVerify(function () { return clawds().length === 5; }, 10000);
            const byKey = {};
            clawds().forEach(function (c) { byKey[c.key] = c; });
            // the lead is briefing in the meeting room, the briefed agent is at the table, the others at their stations; the third is at the door
            compare(byKey["L:a"].pose, "briefing");
            compare(byKey["S:a:x1"].pose, "ready");
            compare(byKey["S:a:x2"].pose, "working");
            compare(byKey["S:a:x3"].pose, "waiting");
            compare(byKey["L:b"].pose, "working");
            // the session list has the lines when the row is open
            popup.selectedId = "a";
            tryVerify(function () { return collect(popup, function (it) { return it.objectName === "rowAgent"; }).length === 3; }, 5000);
            compare(collect(popup, function (it) { return it.objectName === "rowAgentCount" && it.visible; })[0].text, "3 agents");
            const waiting = collect(popup, function (it) { return it.objectName === "agentWaiting" && it.visible; });
            compare(waiting.length, 1);
        }

        function test_a_script_without_agents_puts_its_subagents_at_the_meeting_table_numbered_a1_a2() {
            say([root.session("old", "older", "working", "meeting", { subagents: 2, activity: "think" })]);
            tryVerify(function () { return clawds().length === 3; }, 10000);
            const subs = clawds().filter(function (c) { return c.kind === "sub"; });
            compare(subs.map(function (c) { return c.shortName; }).sort().join(), "a1,a2");
            compare(subs.map(function (c) { return c.pose; }).join(), "ready,ready");
            popup.selectedId = "old";
            tryVerify(function () { return collect(popup, function (it) { return it.objectName === "rowAgent"; }).length === 2; }, 5000);
        }

        function test_letters_stay_with_their_session_and_are_given_back() {
            const mk = function (id, n) { return root.session(id, "p-" + id, "working", "think", { activity: "think" }); };
            say([mk("a"), mk("b"), mk("c")]);
            tryVerify(function () { return clawds().length === 3; }, 10000);
            const letters = function () {
                const all = {};
                clawds().forEach(function (c) { all[c.sid] = c.letter; });
                const out = {};
                Object.keys(all).sort().forEach(function (k) { out[k] = all[k]; });
                return out;
            };
            compare(JSON.stringify(letters()), JSON.stringify({ a: "A", b: "B", c: "C" }));
            say([mk("a"), mk("c")]);                  // b ends
            tryVerify(function () { return clawds().length === 2; }, 10000);
            compare(JSON.stringify(letters()), JSON.stringify({ a: "A", c: "C" }));
            say([mk("d"), mk("a"), mk("c")]);         // a new one takes the free B, whatever its place in the list
            tryVerify(function () { return clawds().length === 3; }, 10000);
            compare(JSON.stringify(letters()), JSON.stringify({ a: "A", c: "C", d: "B" }));
        }
    }
}
