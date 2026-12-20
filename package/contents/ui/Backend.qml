// The widget's only door to the rest of the system: it runs the repo's commands through Plasma's `executable`
// data engine and keeps the session list.
//
// - Polls `clawd-status sessions` every 1 s while the popup is open and every 2 s while it is closed (the
//   panel's Clawd still needs the data). A poll that has not answered yet is never doubled; one that is still
//   silent after 10 s is dropped and started again.
// - Every command's source is disconnected as soon as its result arrives, so sources do not pile up.
// - `sessions` is the array from the command (most urgent first); `sessionModel` is the same data as a
//   ListModel, updated in place by session id, so the list's rows and their expanded state survive each poll.
// - Services: `clawd-status services [--gpu]` every 5 s with the GPU while the popup is open, every 30 s
//   without it while closed, every 60 s without it in quiet mode (Services.pollPlan). The services are whatever services.json
//   lists: `serviceRows` is the list of the last answer and `serviceModel` the same as a ListModel, updated in place by id so
//   that a poll never rebuilds a row (and never takes the keyboard focus from one). `serviceAction` runs `clawd-service`, and
//   an exit 4 becomes `confirm`, the question the popup shows before it reruns with --force.
//   The New session menu's list and launch go through `clawd-new-session`; Open in Code and Open folder go through
//   `clawd-launch`.
// - History: `clawd-status history` once when the popup opens and then every 15 s while it is open and quiet mode is off;
//   never while it is closed, and never by the sessions poll. `history` is the last good document (null before the first
//   answer), `endedModel` the sessions that ended in the last 24 h as a ListModel updated in place by id, `entryOf(sid)` the
//   timeline of one session. `closedAt` is when the popup was last closed (kept here, in memory: it is the widget's own
//   state, no file): opened again after more than 10 minutes, the popup says what changed meanwhile (`awayText`, shown for
//   15 s in the header's second line).
// - Usage: `clawd-status usage` (tokens and context) once when the popup opens and then every 15 s while it is open and quiet mode is
//   off, never while it is closed (UsageStore.qml, the `usage` property).
import QtQuick
import org.kde.plasma.plasma5support as Plasma5Support
import "../code/paths.js" as Paths
import "../code/format.mjs" as Format
import "../code/services.mjs" as Svc
import "../code/history.mjs" as Hist

Item {
    id: backend
    visible: false

    // Set by main.qml: whether the popup is open.
    property bool popupOpen: false

    property var sessions: []
    property string mostUrgent: ""      // a state name, or "" when there are no sessions
    property int waitingCount: 0
    property bool quiet: false
    property string lastError: ""       // one line for the popup's error strip; clears itself after 5 s
    property bool available: false      // whether the last poll worked
    property int failedPolls: 0         // how many polls in a row have failed
    property bool polled: false         // whether a poll has answered at all yet
    readonly property alias sessionModel: modelStore

    // Services: the last good `clawd-status services` document (null before the first answer and after a failed one), the
    // last good one kept as `knownServices` (after a failed poll the services seen before show as unreadable), the rows built
    // from them, and the GPU line ("" in quiet mode and without a reading). With no services listed there are no rows, and
    // the popup shows no Services section.
    property var services: null
    property var knownServices: null
    property bool servicesFailed: false
    readonly property var serviceRows: Svc.serviceRows(services, knownServices)
    readonly property var serviceIds: serviceRows.map(function (r) { return r.key; })
    readonly property alias serviceModel: serviceStore
    readonly property string gpuText: quiet ? "" : Svc.gpuLine(services ? services.gpu : null)
    property string serviceBusy: ""      // the service whose clawd-service command is running, "" when none
    // How long a clawd-service command may stay silent before the watchdog gives up on it: longer than the script's own
    // slowest path (a stop can take 126 s, see Svc.SERVICE_TIMEOUT_MS). A property so a test can lower it.
    property int serviceTimeoutMs: Svc.SERVICE_TIMEOUT_MS
    // {action, target, text, confirmLabel, facts, askedAt} while the popup asks "anyway?"; `facts` is what the question
    // says (Services.confirmStillValid) and `askedAt` when it was asked: only a poll that began after that can drop it
    property var confirm: null
    // A click on a service button within this long of the question appearing is ignored: it was aimed before the bar
    // appeared (the second click of a double-click), and the button under the pointer may be another service's by now.
    // A property so a test can change it.
    property int questionGraceMs: 500
    property var profiles: []            // the New session menu's entries: [{name, label}]

    // History: the last good `clawd-status history` document (null before the first answer), and whether the last poll failed.
    // `historyOff` is true once the script has said the history is switched off (the file no-history): the popup then shows
    // no timeline and no Recently finished line. `historyNow` is the document's own clock, which the timelines end on.
    property var history: null
    property bool historyFailed: false
    // Whether the sessions poll says the history is on (`clawd-status sessions` has a `history` key, false while the file
    // no-history exists): known from the first poll, long before the popup is first opened, so the room for the history is
    // either there from the first frame or never, and nothing jumps when the first answer comes. An answer from an older
    // script has no such key, which counts as on.
    property bool historyOnHint: true
    readonly property bool historyOff: !historyOnHint || (history !== null && !Hist.enabled(history))
    readonly property double historyNow: history && typeof history.now === "number" ? history.now : 0
    readonly property alias endedModel: endedStore
    property int historyAnswers: 0       // how many history polls have answered (the QML tests wait on it)
    property string historyCmd: ""       // the history poll in flight ("" = none)
    property double historyStarted: 0
    property int historyTimeoutMs: 20000     // how long a history poll may stay silent before it is dropped and started again
    property int historyIntervalMs: 15000
    // While you were away: when the popup was last closed (epoch seconds, 0 = not seen closed yet), how long it must have been
    // closed before it says what changed, the time to look back to while the answer is awaited, and the note itself.
    property double closedAt: 0
    property int awayAfterS: Hist.AWAY_AFTER_S
    property double awaySince: 0
    property string awayText: ""
    property int awayShownMs: 15000

    readonly property string stateDir: '"${CLAWD_STATE_DIR:-$HOME/.local/state/clawd-panel}"'

    // command -> callbacks waiting for its result
    property var waiting: ({})
    // the sessions poll in flight ("" = none), when it began, and how long it may stay silent before it is dropped and started again
    property string sessionsCmd: ""
    property double pollStarted: 0
    property int sessionsTimeoutMs: 10000
    // A poll that began before a quiet-switch command finished may carry the old value; it must not undo it.
    property bool quietBusy: false
    property int quietEpoch: 0
    // the services poll in flight ("" = none), when it began, and the text of the last good answer
    property string servicesCmd: ""
    property double servicesStarted: 0
    property int servicesTimeoutMs: 20000    // the same for a services poll
    property string servicesText: ""
    // the clawd-service command in flight ("" = none) and a counter that tells its callback whether the watchdog has
    // already given up on it
    property string serviceCmd: ""
    property int serviceSerial: 0
    property int servicesAnswers: 0      // how many services polls have answered (the QML tests wait on it)

    ListModel {
        id: modelStore
    }

    ListModel {
        id: serviceStore
    }

    ListModel {
        id: endedStore
    }

    // Tokens and context: `clawd-status usage` once when the popup opens and every 15 s while it is open (UsageStore.qml);
    // `usage.entryOf(sid)` is a session's numbers and `usage.segments` the footer's accounts.
    readonly property alias usage: usageStore
    UsageStore {
        id: usageStore
        backend: backend
        command: Format.shellQuote(Paths.binDir + "/clawd-status") + " usage"
    }

    Plasma5Support.DataSource {
        id: executable
        engine: "executable"
        connectedSources: []
        onNewData: (sourceName, data) => {
            if (data["exit code"] === undefined) return;   // the engine's first, empty update
            const result = {
                exitCode: Number(data["exit code"]),
                stdout: data["stdout"] === undefined ? "" : String(data["stdout"]),
                stderr: data["stderr"] === undefined ? "" : String(data["stderr"]),
            };
            const callbacks = backend.waiting[sourceName] || [];
            delete backend.waiting[sourceName];
            disconnectSource(sourceName);
            for (let i = 0; i < callbacks.length; i++) {
                try {
                    callbacks[i](result);
                } catch (e) {
                    console.warn("clawdpanel: a command callback failed: " + e);
                }
            }
        }
    }

    // Runs `cmd` with /bin/sh and calls cb({exitCode, stdout, stderr}) when it ends. The same command text
    // started while it is still running shares that one run.
    function run(cmd, cb) {
        const list = waiting[cmd];
        if (list) {
            if (cb) list.push(cb);
            return;
        }
        waiting[cmd] = cb ? [cb] : [];
        executable.connectSource(cmd);
    }

    function showError(message) {
        lastError = message;
        errorTimer.restart();
    }

    // Go to a session's terminal tab (or its host's window). clawd-go exits 3 with one reason on stderr.
    function go(sessionId) {
        run(Format.shellQuote(Paths.binDir + "/clawd-go") + " -- " + Format.shellQuote(sessionId), function (r) {
            if (r.exitCode === 0) return;
            showError(Format.firstLine(r.stderr) || ("could not go to the session (exit " + r.exitCode + ")"));
        });
    }

    // The two row actions. clawd-launch starts the program detached and in a systemd scope of its own, so Code and Dolphin
    // keep running after the command ends and are not in plasmashell's cgroup (a plasmashell restart would close them).
    // It exits 3 with one reason on stderr when the program is not installed.
    function launch(program, folder) {
        run(Format.shellQuote(Paths.binDir + "/clawd-launch") + " " + program + " " + Format.shellQuote(folder), function (r) {
            if (r.exitCode === 0) return;
            showError(Format.firstLine(r.stderr) || ("could not start " + program + " (exit " + r.exitCode + ")"));
        });
    }

    function openInCode(folder) {
        launch("code", folder);
    }

    function openFolder(folder) {
        launch("dolphin", folder);
    }

    // The quiet switch is the file clawd-status reads.
    function setQuiet(on) {
        quiet = on;
        quietBusy = true;
        const file = stateDir + "/quiet";
        run(on ? "mkdir -p " + stateDir + " && : > " + file : "rm -f " + file, function (r) {
            quietBusy = false;
            quietEpoch += 1;
            if (r.exitCode !== 0) showError("could not " + (on ? "set" : "clear") + " quiet mode");
            poll();
            pollServices();      // the GPU line comes or goes with the file
        });
    }

    // A poll that has been silent for too long is dropped: forgotten here, and the engine is told to let go of it. The engine keeps
    // the source for a moment after that, and a command asked again at once, or on the next tick, is answered by the process that
    // is still hanging (measured: 20 ms later it starts a new one). So the poll that replaces a dropped one is asked under a text of
    // its own, the plain one with a shell comment (`#<n>`) on its end, which makes the engine start it through /bin/sh. That
    // costs a shell start, which a retry can afford; every other poll keeps the plain text and the direct start (a shell in front
    // of the once-a-second sessions poll measured 0.6 to 0.8 ms more each time).
    property int retrySerial: 0

    function dropPoll(cmd) {
        delete waiting[cmd];
        executable.disconnectSource(cmd);
    }

    function retryText(cmd) {
        retrySerial += 1;
        return cmd + " #" + retrySerial;
    }

    function poll() {
        let cmd = Format.shellQuote(Paths.binDir + "/clawd-status") + " sessions";
        if (sessionsCmd !== "") {
            if (Date.now() - pollStarted < sessionsTimeoutMs) return;
            dropPoll(sessionsCmd);                     // silent for 10 s: drop it and ask again, as a new process
            cmd = retryText(cmd);
        }
        sessionsCmd = cmd;
        pollStarted = Date.now();
        const epoch = quietEpoch;
        run(cmd, function (r) {
            if (sessionsCmd === cmd) sessionsCmd = "";
            onPolled(r, epoch);
        });
    }

    function onPolled(r, epoch) {
        polled = true;
        let doc = null;
        if (r.exitCode === 0) {
            try {
                doc = JSON.parse(r.stdout);
            } catch (e) {
                doc = null;
            }
        }
        if (!doc || !Array.isArray(doc.sessions)) {
            available = false;
            failedPolls += 1;
            // After three failures in a row the last answer is too old to keep the panel demanding attention: a
            // clawd-status that stopped answering while a session waited would leave the badge on for good.
            if (failedPolls >= 3) {
                waitingCount = 0;
                mostUrgent = "";
            }
            return;
        }
        available = true;
        failedPolls = 0;
        historyOnHint = doc.history !== false;
        usageStore.hint = doc.usage !== false;
        if (!quietBusy && epoch === quietEpoch) quiet = !!doc.quiet;
        mostUrgent = doc.most_urgent || "";
        waitingCount = Number(doc.waiting) || 0;
        sessions = doc.sessions;
        syncModel(doc.sessions);
    }

    // ---- services ----

    function pollServices() {
        const plan = Svc.pollPlan(popupOpen, quiet);
        let cmd = Format.shellQuote(Paths.binDir + "/clawd-status") + " services" + (plan.gpu ? " --gpu" : "");
        if (servicesCmd !== "") {
            if (Date.now() - servicesStarted < servicesTimeoutMs) return;
            dropPoll(servicesCmd);                     // silent for 20 s: drop it and ask again, as a new process
            cmd = retryText(cmd);
        }
        servicesCmd = cmd;
        const started = Date.now();
        servicesStarted = started;
        run(cmd, function (r) {
            if (servicesCmd === cmd) servicesCmd = "";
            onServicesPolled(r, started);
        });
    }

    // `started` is when the poll began: a poll that began before the open question was asked may still carry the
    // state the question was asked about, so it cannot drop it.
    function onServicesPolled(r, started) {
        servicesAnswers += 1;
        let doc = null;
        if (r.exitCode === 0) {
            try {
                doc = JSON.parse(r.stdout);
            } catch (e) {
                doc = null;
            }
        }
        if (!doc || typeof doc !== "object" || !Array.isArray(doc.services)) {
            servicesText = "";
            services = null;
            servicesFailed = true;
            return;
        }
        servicesFailed = false;
        if (r.stdout !== servicesText) {      // an unchanged answer leaves the rows alone
            servicesText = r.stdout;
            services = doc;
            knownServices = doc;
        }
        if (confirm && started >= confirm.askedAt && !Svc.confirmStillValid(confirm, doc)) confirm = null;
    }

    // id -> name of the services of the last answer
    function serviceNames() {
        const names = {};
        for (let i = 0; i < serviceRows.length; i++) names[serviceRows[i].key] = serviceRows[i].name;
        return names;
    }

    // id -> why the service asks before it is started (its ask_before_start_reason), for the question
    function serviceReasons() {
        const reasons = {};
        const list = Svc.listOf(services || knownServices);
        for (let i = 0; i < list.length; i++) {
            if (typeof list[i].start_reason === "string") reasons[list[i].id] = list[i].start_reason;
        }
        return reasons;
    }

    // One row of serviceModel: the roles the Services section's delegates read (the buttons flattened into labels)
    function serviceRole(row) {
        let open = "";
        let toggleLabel = "";
        let toggleAction = "";
        for (let i = 0; i < row.buttons.length; i++) {
            if (row.buttons[i].action === "open") {
                open = row.buttons[i].label;
            } else {
                toggleLabel = row.buttons[i].label;
                toggleAction = row.buttons[i].action;
            }
        }
        return { sid: row.key, svcName: row.name, svcStatus: row.status, svcDot: String(row.dot), openLabel: open,
                 toggleLabel: toggleLabel, toggleAction: toggleAction };
    }

    // Keeps serviceModel equal to the rows, in their order, changing only what differs (so a delegate lives as long as its
    // service is listed, and a poll that changes a status text does not rebuild it).
    function syncServices(rows) {
        const keep = {};
        for (let i = 0; i < rows.length; i++) {
            const r = serviceRole(rows[i]);
            keep[r.sid] = true;
            let at = -1;
            for (let j = i; j < serviceStore.count; j++) {
                if (serviceStore.get(j).sid === r.sid) {
                    at = j;
                    break;
                }
            }
            if (at < 0) {
                serviceStore.insert(i, r);
            } else {
                if (at !== i) serviceStore.move(at, i, 1);
                const old = serviceStore.get(i);
                for (const k in r) {
                    if (old[k] !== r[k]) serviceStore.setProperty(i, k, r[k]);
                }
            }
        }
        for (let k = serviceStore.count - 1; k >= 0; k--) {
            if (!keep[serviceStore.get(k).sid]) serviceStore.remove(k);
        }
    }

    onServiceRowsChanged: syncServices(serviceRows)

    // A click on Open, Start or Stop. Runs `clawd-service <action> <target>`; exit 4 turns into `confirm`.
    function serviceAction(action, target) {
        if (serviceBusy !== "") return;
        if (confirm && Date.now() - confirm.askedAt < questionGraceMs) return;
        confirm = null;
        runService(action, target, false);
    }

    function runService(action, target, force) {
        let cmd;
        try {
            cmd = Svc.serviceCommand(Paths.binDir, action, target, force, serviceIds);
        } catch (e) {
            showError(String(e));
            return;
        }
        serviceBusy = target;
        serviceCmd = cmd;
        const serial = ++serviceSerial;
        serviceWatchdog.restart();
        run(cmd, function (r) {
            if (serial !== serviceSerial) return;      // the watchdog gave up on this command: a late result is ignored
            serviceWatchdog.stop();
            serviceCmd = "";
            serviceBusy = "";
            const res = Svc.interpretResult(action, target, force, r, serviceNames(), serviceReasons());
            if (res.type === "confirm") {
                if (!popupOpen) return;        // the popup closed meanwhile: the click's context is gone
                confirm = {
                    action: action, target: target, text: res.text, confirmLabel: res.confirmLabel,
                    facts: res.facts, askedAt: Date.now(),
                };
                return;
            }
            if (res.type === "error") showError(res.message);
            pollServices();                    // show the new state now, and again once it has settled
            settleTimer.restart();
        });
    }

    // The watchdog: a clawd-service command that has not answered in `serviceTimeoutMs` is abandoned. The buttons come
    // back, the entry that `run` keeps for the command text is freed (so the same click can run again) and one line
    // goes to the error strip. A result that still arrives is ignored (the serial no longer matches).
    function serviceTimedOut() {
        if (serviceBusy === "") return;
        const target = serviceBusy;
        const cmd = serviceCmd;
        serviceSerial += 1;
        if (cmd !== "") {
            delete waiting[cmd];
            executable.disconnectSource(cmd);
        }
        serviceCmd = "";
        serviceBusy = "";
        showError(Svc.timeoutMessage(serviceNames()[target] || target, serviceTimeoutMs));
        pollServices();
    }

    // The ConfirmBar's confirm button: the same command again, with --force.
    function confirmService() {
        const c = confirm;
        if (!c || serviceBusy !== "") return;
        confirm = null;
        runService(c.action, c.target, true);
    }

    function cancelConfirm() {
        confirm = null;
    }

    // ---- history ----

    // the time the away note is counted from and to (epoch seconds); `clock`, when set, replaces the system clock (the tests
    // and the picture scenes set it, the widget never does)
    property var clock: null

    function nowSeconds() {
        return clock ? clock() : Math.floor(Date.now() / 1000);
    }

    // `clawd-status history`, only while the popup is open: it reads the history files, which the sessions poll never does. It is
    // asked on every opening, also when the history is switched off: a full look is also what deletes the files that are past
    // their time, and that goes on while it is off.
    function pollHistory() {
        if (!popupOpen) return;
        let cmd = Format.shellQuote(Paths.binDir + "/clawd-status") + " history";
        if (historyCmd !== "") {
            if (Date.now() - historyStarted < historyTimeoutMs) return;
            dropPoll(historyCmd);                      // silent for 20 s: drop it and ask again, as a new process
            cmd = retryText(cmd);
        }
        historyCmd = cmd;
        historyStarted = Date.now();
        run(cmd, function (r) {
            if (historyCmd === cmd) historyCmd = "";
            onHistoryPolled(r);
        });
    }

    function onHistoryPolled(r) {
        historyAnswers += 1;
        let doc = null;
        if (r.exitCode === 0) {
            try {
                doc = JSON.parse(r.stdout);
            } catch (e) {
                doc = null;
            }
        }
        if (!doc || typeof doc !== "object" || !Array.isArray(doc.live) || !Array.isArray(doc.ended)) {
            historyFailed = true;                      // what was known stays (it is only a little old); nothing new is shown
            awaySince = 0;
            return;
        }
        historyFailed = false;
        history = doc;
        syncEnded();
        if (awaySince > 0) {
            const since = awaySince;
            awaySince = 0;
            const text = Hist.enabled(doc) ? Hist.awaySummary(doc, since) : "";
            if (text !== "" && popupOpen) {
                awayText = text;
                awayTimer.restart();
            }
        }
    }

    // the timeline of one session, or null when none was recorded
    function entryOf(sid) {
        return Hist.liveEntry(history, sid);
    }

    // Keeps endedModel equal to the Recently finished rows, newest first, changing only what differs (a poll never rebuilds a row).
    function syncEnded() {
        const rows = Hist.endedRows(history, historyNow);
        const keep = {};
        for (let i = 0; i < rows.length; i++) {
            const r = rows[i];
            keep[r.key] = true;
            let at = -1;
            for (let j = i; j < endedStore.count; j++) {
                if (endedStore.get(j).key === r.key) {
                    at = j;
                    break;
                }
            }
            if (at < 0) {
                endedStore.insert(i, r);
            } else {
                if (at !== i) endedStore.move(at, i, 1);
                const old = endedStore.get(i);
                for (const k in r) {
                    if (old[k] !== r[k]) endedStore.setProperty(i, k, r[k]);
                }
            }
        }
        for (let k = endedStore.count - 1; k >= 0; k--) {
            if (!keep[endedStore.get(k).key]) endedStore.remove(k);
        }
    }

    // ---- New session ----

    function loadProfiles() {
        run(Svc.profilesCommand(Paths.binDir), function (r) {
            if (r.exitCode !== 0) {
                profiles = [];
                showError(Format.firstLine(r.stderr) || "could not read the Konsole profiles");
                return;
            }
            profiles = Svc.parseProfiles(r.stdout);
        });
    }

    function newSession(name) {
        run(Svc.newSessionCommand(Paths.binDir, name), function (r) {
            if (r.exitCode === 0) return;
            showError(Format.firstLine(r.stderr) || ("could not open a new session (exit " + r.exitCode + ")"));
        });
    }

    // The history switched on while the popup is open (the file no-history was removed): read it now, not when the timer first fires
    onHistoryOnHintChanged: {
        if (ready && historyOnHint && popupOpen) pollHistory();
    }

    // false until the whole item, the DataSource included, has been built: a command connected to the engine before
    // that is lost, and with it the poll that was "in flight" (seen when the Backend is created with the popup open)
    property bool ready: false
    Component.onCompleted: {
        ready = true;
        if (popupOpen) pollHistory();          // created with the popup open: the opening is now
    }

    onPopupOpenChanged: {
        if (!ready) return;
        if (popupOpen) {
            pollServices();                    // do not show 30 s old state
            // the history is read once now, whatever quiet mode says, and say what changed if the popup was closed for long
            awaySince = Hist.wasAway(closedAt, nowSeconds(), awayAfterS) ? closedAt : 0;
            awayText = "";
            pollHistory();
        } else {
            confirm = null;                    // a question left open must not wait for the next opening
            closedAt = nowSeconds();
            awaySince = 0;
            awayText = "";
            awayTimer.stop();
        }
    }

    function row(s) {
        return {
            sid: s.session_id,
            project: String(s.project === undefined || s.project === null ? "" : s.project),
            cwd: String(s.cwd || ""),
            sstate: s.state,
            detail: Format.detailLine(s),
            dim: Format.stateNote(s) !== "",
            ageS: Number(s.age_s) || 0,
            host: String(s.host || ""),
            acctLabel: s.account && s.account.label ? String(s.account.label) : "Other",
            acctColor: Format.accountColor(s.account ? s.account.color : null),
        };
    }

    // Keeps the model equal to `list`, in its order, changing only what differs.
    function syncModel(list) {
        const keep = {};
        for (let i = 0; i < list.length; i++) {
            const r = row(list[i]);
            keep[r.sid] = true;
            let at = -1;
            for (let j = i; j < modelStore.count; j++) {
                if (modelStore.get(j).sid === r.sid) {
                    at = j;
                    break;
                }
            }
            if (at < 0) {
                modelStore.insert(i, r);
            } else {
                if (at !== i) modelStore.move(at, i, 1);
                modelStore.set(i, r);
            }
        }
        for (let k = modelStore.count - 1; k >= 0; k--) {
            if (!keep[modelStore.get(k).sid]) modelStore.remove(k);
        }
    }

    Timer {
        id: sessionsTimer
        objectName: "sessionsTimer"
        interval: backend.popupOpen ? 1000 : 2000
        repeat: true
        running: true
        triggeredOnStart: true
        onTriggered: backend.poll()
    }

    // Services: the interval follows the popup and quiet mode (open 5 s, closed 30 s, quiet 60 s).
    Timer {
        id: servicesTimer
        objectName: "servicesTimer"
        interval: Svc.pollPlan(backend.popupOpen, backend.quiet).intervalMs
        repeat: true
        running: true
        triggeredOnStart: true
        onTriggered: backend.pollServices()
    }

    // History: every 15 s while the popup is open and quiet mode is off (and the script has not said it is switched off); the
    // read on opening is not this timer's
    Timer {
        id: historyTimer
        objectName: "historyTimer"
        interval: backend.historyIntervalMs
        repeat: true
        running: backend.popupOpen && !backend.quiet && !backend.historyOff
        onTriggered: backend.pollHistory()
    }

    // the "while you were away" note goes after a while
    Timer {
        id: awayTimer
        objectName: "awayTimer"
        interval: backend.awayShownMs
        onTriggered: backend.awayText = ""
    }

    // gives up on a clawd-service command that never answers
    Timer {
        id: serviceWatchdog
        objectName: "serviceWatchdog"
        interval: backend.serviceTimeoutMs
        onTriggered: backend.serviceTimedOut()
    }

    // one more look at the services a few seconds after a Start or a Stop
    Timer {
        id: settleTimer
        interval: 3000
        onTriggered: backend.pollServices()
    }

    Timer {
        id: errorTimer
        interval: 5000
        onTriggered: backend.lastError = ""
    }
}
