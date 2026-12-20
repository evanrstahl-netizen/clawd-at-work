// The tokens and the context of the sessions: runs `clawd-status usage` and keeps its last good answer. It is asked once when the
// popup opens (also in quiet mode, once) and then every 15 s while the popup is open and quiet mode is off, never while the popup is
// closed, and never by the sessions poll, which does not read a transcript. An answer that says `enabled: false` (the file no-usage)
// stops the timer: the next opening asks once more, which is also how the switch coming back on is noticed. A poll that has not
// answered is never doubled, and one that is silent after 20 s is dropped and asked again (Backend.dropPoll). Three failures in a row
// forget what was known, so numbers that are no longer right do not stay on show.
//
// Backend.qml owns one (`usage`): `entryOf(sid)` is a session's numbers (code/usage.mjs), `segments` the footer's accounts.
import QtQuick
import "../code/usage.mjs" as Logic

Item {
    id: usage
    visible: false

    // Backend.qml's instance (it runs the commands and says whether the popup is open), and the command it is asked with
    // (the quoted path of clawd-status, and `usage`: Backend.qml knows where the scripts are)
    property var backend: null
    property string command: ""

    property var doc: null                  // the last good document, null before the first answer
    property string docText: ""             // its text: an answer that is the same leaves everything alone
    property bool failed: false             // the last poll failed
    property int failures: 0                // how many polls in a row have
    property int answers: 0                 // how many polls have answered (the QML tests wait on it)
    property string cmd: ""                 // the poll in flight ("" = none)
    property double started: 0
    property int timeoutMs: 20000
    property int intervalMs: 15000

    // Whether the sessions poll says usage is on (`"usage"` in `clawd-status sessions`, false while the file no-usage exists): known from the
    // first poll, before any answer here, so that the meters' column and the totals line are either there from the first frame or never.
    // An answer that says `enabled: false` also switches it off: nothing is shown and the timer stops.
    property bool hint: true
    readonly property bool off: !hint || (doc !== null && doc.enabled === false)
    readonly property bool shown: !off
    readonly property var segments: off ? [] : Logic.accountSegments(doc)

    // switched on while the popup is open: asked at once
    onHintChanged: {
        if (hint) poll();
    }

    // a session's numbers: code/usage.mjs's entry, or null
    function entryOf(sid) {
        return off ? null : Logic.entryOf(doc, sid);
    }

    function poll() {
        if (!backend || !backend.ready || !backend.popupOpen) return;
        if (command === "") return;
        let asked = command;
        if (cmd !== "") {
            if (Date.now() - started < timeoutMs) return;
            backend.dropPoll(cmd);                    // silent for 20 s: drop it and ask again, as a new process
            asked = backend.retryText(asked);
        }
        cmd = asked;
        started = Date.now();
        backend.run(asked, function (r) {
            if (usage.cmd === asked) usage.cmd = "";
            usage.onPolled(r);
        });
    }

    function onPolled(r) {
        answers += 1;
        let parsed = null;
        if (r.exitCode === 0) {
            try {
                parsed = JSON.parse(r.stdout);
            } catch (e) {
                parsed = null;
            }
        }
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed) || typeof parsed.enabled !== "boolean"
                || !Array.isArray(parsed.sessions) || !Array.isArray(parsed.accounts)) {
            failed = true;
            failures += 1;
            if (failures >= 3) {                      // too old to go on showing
                doc = null;
                docText = "";
            }
            return;
        }
        failed = false;
        failures = 0;
        if (r.stdout !== docText) {                   // an unchanged answer leaves the rows alone
            docText = r.stdout;
            doc = parsed;
        }
    }

    Connections {
        target: usage.backend

        function onPopupOpenChanged() {
            if (usage.backend.popupOpen) usage.poll();
        }

        // Backend creates its data source after its children: a command asked before that is lost
        function onReadyChanged() {
            if (usage.backend.ready && usage.backend.popupOpen) usage.poll();
        }
    }

    Timer {
        id: timer
        objectName: "usageTimer"
        interval: usage.intervalMs
        repeat: true
        running: usage.backend !== null && usage.backend.popupOpen && !usage.backend.quiet && !usage.off
        onTriggered: usage.poll()
    }
}
