// QtTest for the Services section, the GPU line, the confirmation bar and the New session menu, on the real Backend.qml
// and Popup.qml. tests/test_widget_qml.py stages a copy of package/contents next to this file (../pkg), points its
// paths.js at tests/fakebin_widget (fake clawd-status, clawd-service and clawd-new-session) and gives the fakes a folder
// (../fake) for their canned answers and their call log. Nothing here starts a real service or Konsole.
import QtQuick
import QtTest 1.2
import "../pkg/contents/ui"

Item {
    id: root
    width: 900
    height: 1500

    // Backend's own default for the watchdog bound, copied once (not bound) before any test lowers it
    property int defaultTimeoutMs: 0
    Component.onCompleted: defaultTimeoutMs = be.serviceTimeoutMs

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

    // What `clawd-status services` says: a render server with a job queue (3 jobs, so "Running · 3 jobs"), a stopped model
    // server, and a docs preview that has a status line and no unit (so Open only). `extra` replaces fields of a service by
    // its id ({render: {busy: 0}}) or the GPU reading ({gpu: ...}).
    function running(extra) {
        const doc = {
            services: [
                { id: "render", name: "Render server", running: true, unit: "render-1.service", busy: 3, busy_known: true, has_busy: true,
                  status: "", can_start: true, can_stop: true, url: "http://127.0.0.1:8000" },
                { id: "model", name: "Model server", running: false, unit: null, busy: null, busy_known: false, has_busy: false,
                  status: "", can_start: true, can_stop: true, url: null },
                { id: "docs", name: "Docs preview", running: true, unit: null, busy: null, busy_known: false, has_busy: false,
                  status: "2 pages changed", can_start: false, can_stop: false, url: "http://127.0.0.1:8001" },
            ],
            gpu: { power_w: 412, mem_gb: 18.2, temp_c: 64.4 },
        };
        const over = extra || {};
        for (let i = 0; i < doc.services.length; i++) {
            if (over[doc.services[i].id]) Object.assign(doc.services[i], over[doc.services[i].id]);
        }
        if (over.gpu !== undefined) doc.gpu = over.gpu;
        if (over.services !== undefined) doc.services = over.services;
        return doc;
    }

    TestCase {
        id: tc
        name: "Services"
        when: windowShown

        // runs a shell command through the Backend's own engine and waits for it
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
            const r = sh("cat '" + root.fakeDir + "/calls.log' 2>/dev/null");
            return r.stdout.split("\n").filter(function (l) { return l.length > 0; });
        }

        function callCount(prefix) {
            return calls().filter(function (l) { return l.indexOf(prefix) === 0; }).length;
        }

        function setServices(doc) {
            put("services.json", JSON.stringify(doc));
            pollNow();
        }

        // one poll of the services, waited for
        function pollNow() {
            tryVerify(function () { return be.servicesCmd === ""; }, 10000);
            const before = be.servicesAnswers;
            be.pollServices();
            tryVerify(function () { return be.servicesAnswers > before && be.servicesCmd === ""; }, 10000);
            wait(50);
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

        // the first poll, started while the Backend was being created with the popup open, must not be lost
        function initTestCase() {
            // longer than clawd-service's slowest path (a stop: 21 s to read the state + 105 s for systemctl)
            verify(root.defaultTimeoutMs > 126000, "default watchdog bound " + root.defaultTimeoutMs);
            tryVerify(function () { return be.servicesAnswers >= 1; }, 10000);
            compare(be.servicesFailed, false);
        }

        function init() {
            sh("rm -rf '" + root.fakeDir + "/service' '" + root.fakeDir + "/calls.log' '" + root.fakeDir + "/open.rc' '"
                + root.fakeDir + "/launch.rc' '" + root.fakeDir + "/launch.err'; mkdir -p '" + root.fakeDir + "/service'");
            be.serviceTimeoutMs = root.defaultTimeoutMs;
            be.sessionsTimeoutMs = 10000;
            be.servicesTimeoutMs = 20000;
            sh("rm -f '" + root.fakeDir + "/sessions.hang' '" + root.fakeDir + "/services.hang'");
            be.serviceBusy = "";
            be.popupOpen = true;
            be.quiet = false;
            be.lastError = "";
            be.cancelConfirm();
            be.questionGraceMs = 500;
            popup.menuOpen = false;
            sh("rm -f '" + root.fakeDir + "/sessions.json' '" + root.fakeDir + "/sessions.agents'");
            findChild(be, "sessionsTimer").start();
            setServices(root.running());
        }

        // ---- keep open ----

        // The button only asks; main.qml owns the stored setting and feeds `pinned` back.
        function test_the_keep_open_button_asks_for_a_toggle_and_shows_the_state() {
            const button = child("pinButton");
            let asked = 0;
            const count = function () { asked += 1; };
            popup.pinToggled.connect(count);
            compare(button.checked, false);
            mouseClick(button);
            compare(asked, 1);
            compare(button.checked, false, "the button does not flip by itself");
            popup.pinned = true;
            compare(button.checked, true);
            popup.pinned = false;
            popup.pinToggled.disconnect(count);
        }

        // ---- rows ----

        function test_rows_follow_the_status() {
            compare(be.serviceRows.length, 3);
            compare(be.serviceRows[0].status, "Running · 3 jobs");
            compare(be.serviceRows[1].status, "Stopped");
            compare(be.serviceRows[2].status, "Running · 2 pages changed");
            compare(child("open-render").visible, true);
            compare(child("open-render").text, "Open");
            compare(child("toggle-render").text, "Stop");
            compare(child("open-model").visible, false);
            compare(child("toggle-model").text, "Start");
            compare(child("open-docs").visible, true);
            compare(child("toggle-docs").visible, false);
        }

        function test_a_stopped_service_offers_start_only_and_an_unreadable_queue_is_not_empty() {
            setServices(root.running({ render: { running: true, unit: "render-1.service", busy: null, busy_known: false } }));
            compare(be.serviceRows[0].status, "Running · queue unknown");
            setServices(root.running({ render: { running: false, unit: null, busy: null, busy_known: false } }));
            compare(be.serviceRows[0].status, "Stopped");
            compare(child("open-render").visible, false);
            compare(child("toggle-render").text, "Start");
        }

        function test_no_answer_means_no_buttons() {
            sh("rm -f '" + root.fakeDir + "/services.json'");
            pollNow();
            compare(be.servicesFailed, true);
            compare(be.serviceRows[0].status, "Can't read the service state");
            compare(child("toggle-render").visible, false);
            compare(child("open-render").visible, false);
            // and the answer coming back clears it
            setServices(root.running());
            compare(be.servicesFailed, false);
            compare(child("toggle-render").visible, true);
        }

        function test_buttons_run_clawd_service() {
            mouseClick(child("open-render"));
            tryVerify(function () { return callCount("clawd-service open render") === 1; }, 5000);
            mouseClick(child("open-docs"));
            tryVerify(function () { return callCount("clawd-service open docs") === 1; }, 5000);
            compare(be.confirm, null);
        }

        // ---- the services are whatever the document lists ----

        function test_a_poll_that_changes_a_text_keeps_the_rows_and_the_keyboard_focus() {
            const button = child("toggle-render");
            button.forceActiveFocus();
            verify(button.activeFocus);
            const rowBefore = child("open-render");
            setServices(root.running({ render: { busy: 1 }, docs: { status: "5 pages changed" } }));
            compare(be.serviceRows[0].status, "Running · 1 job");
            compare(child("toggle-render"), button);            // the same item, not a rebuilt one
            compare(child("open-render"), rowBefore);
            verify(button.activeFocus, "the keyboard focus was taken from the button by a poll");
        }

        function test_the_rows_follow_the_list_in_its_order_and_a_new_service_appears() {
            setServices(root.running({ services: [root.running().services[2], root.running().services[0]] }));
            compare(be.serviceRows.map(function (r) { return r.key; }).join(), "docs,render");
            compare(be.serviceModel.count, 2);
            compare(be.serviceModel.get(0).sid, "docs");
            compare(child("services").visible, true);
            const three = root.running();
            three.services.push({ id: "extra-1", name: "Extra", running: false, unit: null, busy: null, busy_known: false, has_busy: false,
                                  status: "", can_start: true, can_stop: false, url: null });
            setServices(three);
            compare(be.serviceModel.count, 4);
            compare(child("toggle-extra-1").text, "Start");
            compare(child("open-extra-1").visible, false);
        }

        function test_no_services_means_no_section() {
            setServices(root.running({ services: [] }));
            compare(be.serviceRows.length, 0);
            compare(child("services").visible, false);
            compare(child("confirmBar").visible, false);
            setServices(root.running());
            compare(child("services").visible, true);
        }

        function test_a_service_that_is_not_in_the_list_is_refused_before_anything_runs() {
            be.serviceAction("stop", "nothing-here");
            compare(be.serviceBusy, "");
            tryVerify(function () { return be.lastError.length > 0; }, 5000);
            wait(100);
            compare(callCount("clawd-service"), 0);
            be.lastError = "";
            be.serviceAction("stop", "../x");
            verify(be.lastError.length > 0);
            compare(callCount("clawd-service"), 0);
        }

        function test_names_and_status_lines_are_shown_as_plain_text() {
            setServices(root.running({ render: { status: "<b>bold</b> & <img src=x>" }, model: {} }));
            const status = tc.collectNamed(popup, "serviceStatus")[0];
            compare(status.textFormat, Text.PlainText);
            compare(status.text, "Running · 3 jobs · <b>bold</b> & <img src=x>");
            const names = tc.collectNamed(popup, "serviceName");
            for (let i = 0; i < names.length; i++) compare(names[i].textFormat, Text.PlainText);
        }

        function test_custom_labels_replace_the_words_running_and_stopped() {
            setServices(root.running({ render: { label_running: "Dashboard up", label_stopped: "Dashboard down" },
                                       model: { label_stopped: "Dashboard down" } }));
            compare(be.serviceRows[0].status, "Dashboard up · 3 jobs");
            compare(be.serviceRows[1].status, "Dashboard down");
            compare(be.serviceModel.get(0).svcStatus, "Dashboard up · 3 jobs");
            setServices(root.running({ render: { running: false, unit: null, busy: null, busy_known: false, label_stopped: "Dashboard down" } }));
            compare(be.serviceRows[0].status, "Dashboard down");
        }

        function test_the_status_line_can_replace_the_count() {
            setServices(root.running({ render: { status: "rendering 1, 2 queued", status_replaces_busy: true } }));
            compare(be.serviceRows[0].status, "Running · rendering 1, 2 queued");
            setServices(root.running({ render: { status: "rendering 1, 2 queued" } }));
            compare(be.serviceRows[0].status, "Running · 3 jobs · rendering 1, 2 queued");
        }

        function test_open_is_offered_for_a_service_whose_address_comes_from_a_command() {
            setServices(root.running({ render: { url: null, can_open: true } }));
            compare(child("open-render").visible, true);
            setServices(root.running({ render: { url: null, can_open: false } }));
            compare(child("open-render").visible, false);
        }

        function test_the_start_question_gives_the_reason_of_the_service_being_started() {
            setServices(root.running({ model: { start_reason: "both want the same GPU" } }));
            ask("start", "model", "running render\n");
            mouseClick(child("toggle-model"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(be.confirm.text, "Render server is running and both want the same GPU. Start Model server anyway?");
            compare(child("confirmBar").text, be.confirm.text);
            mouseClick(child("cancelButton"));
            // without a reason the question is the plain one
            setServices(root.running());
            mouseClick(child("toggle-model"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(be.confirm.text, "Render server is running. Start Model server anyway?");
        }

        // ---- the GPU line ----

        function test_gpu_line_whole_numbers_and_quiet() {
            const line = child("gpuLine");
            compare(line.text, "412 W · 18.2 GB · 64 °C");
            compare(line.visible, true);
            be.quiet = true;
            compare(be.gpuText, "");
            compare(line.visible, false);
            be.quiet = false;
            compare(line.visible, true);
        }

        function test_the_gpu_line_is_asked_for_only_while_the_popup_is_open_and_not_quiet() {
            // open, not quiet: with --gpu
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            pollNow();
            verify(calls().indexOf("clawd-status services --gpu") >= 0, calls().join(" | "));
            // closed: without it
            be.popupOpen = false;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            pollNow();
            verify(calls().indexOf("clawd-status services") >= 0, calls().join(" | "));
            verify(calls().indexOf("clawd-status services --gpu") < 0);
            // quiet and open: without it
            be.quiet = true;
            be.popupOpen = true;
            tryVerify(function () { return be.servicesCmd === ""; }, 10000);    // the poll that opening starts
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            pollNow();
            verify(calls().indexOf("clawd-status services") >= 0);
            verify(calls().indexOf("clawd-status services --gpu") < 0, calls().join(" | "));
        }

        function test_the_poll_interval_follows_the_popup_and_quiet_mode() {
            const timer = findChild(be, "servicesTimer");
            verify(timer !== null);
            be.popupOpen = true;
            be.quiet = false;
            compare(timer.interval, 5000);
            be.popupOpen = false;
            compare(timer.interval, 30000);
            be.quiet = true;
            compare(timer.interval, 60000);
            be.popupOpen = true;
            compare(timer.interval, 60000);
        }

        function test_opening_the_popup_polls_at_once() {
            be.popupOpen = false;
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            tryVerify(function () { return be.servicesCmd === ""; }, 5000);
            be.popupOpen = true;
            tryVerify(function () { return callCount("clawd-status services --gpu") >= 1; }, 5000);
        }

        // ---- the confirmation bar ----

        function ask(action, target, out) {
            put("service/" + action + "-" + target + ".out", out);
            put("service/" + action + "-" + target + ".rc", "4");
        }

        function test_stop_with_a_queue_asks_and_cancel_does_nothing() {
            ask("stop", "render", "busy 3\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(be.confirm.text, "Render server has 3 jobs queued. Stop it anyway?");
            const bar = child("confirmBar");
            compare(bar.visible, true);
            compare(bar.text, "Render server has 3 jobs queued. Stop it anyway?");
            compare(child("confirmButton").text, "Stop");
            compare(child("cancelButton").text, "Cancel");
            // Cancel is where the keyboard focus lands
            tryCompare(child("cancelButton"), "activeFocus", true);
            mouseClick(child("cancelButton"));
            compare(be.confirm, null);
            compare(bar.visible, false);
            compare(callCount("clawd-service stop render --force"), 0);
            compare(callCount("clawd-service stop render"), 1);
        }

        function test_confirming_reruns_with_force() {
            ask("stop", "render", "busy 3\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            mouseClick(child("confirmButton"));
            tryVerify(function () { return callCount("clawd-service stop render --force") === 1; }, 5000);
            tryVerify(function () { return be.confirm === null && be.serviceBusy === ""; }, 5000);
            compare(be.lastError, "");
            compare(callCount("clawd-service stop render"), 2);    // the plain call and the forced one
        }

        function test_an_unreadable_queue_asks_too() {
            setServices(root.running({ render: { running: true, unit: "render-1.service", busy: null, busy_known: false } }));
            ask("stop", "render", "busy unknown\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(be.confirm.text, "Render server's queue can't be read. Stop it anyway?");
        }

        function test_starting_a_service_beside_one_that_is_running_asks() {
            ask("start", "model", "running render\n");
            mouseClick(child("toggle-model"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(be.confirm.text, "Render server is running. Start Model server anyway?");
            compare(be.confirm.confirmLabel, "Start");
            compare(child("confirmButton").text, "Start");
            mouseClick(child("confirmButton"));
            tryVerify(function () { return callCount("clawd-service start model --force") === 1; }, 5000);
        }

        function test_escape_declines() {
            setServices(root.running({ render: { running: true, unit: "render-1.service", busy: 1, busy_known: true } }));
            ask("stop", "render", "busy 1\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(be.confirm.text, "Render server has 1 job queued. Stop it anyway?");
            tryCompare(child("cancelButton"), "activeFocus", true);
            keyClick(Qt.Key_Escape);
            tryVerify(function () { return be.confirm === null; }, 5000);
            compare(callCount("clawd-service stop render --force"), 0);
        }

        function test_closing_the_popup_drops_the_question() {
            ask("stop", "render", "busy 3\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            be.popupOpen = false;
            compare(be.confirm, null);
            be.popupOpen = true;
            compare(child("confirmBar").visible, false);
        }

        function test_a_question_that_no_longer_fits_is_dropped_by_the_next_poll() {
            ask("stop", "render", "busy 3\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            setServices(root.running({ render: { running: false, unit: null, busy: null, busy_known: false } }));
            compare(be.confirm, null);
        }

        function test_a_start_question_is_dropped_when_the_other_service_stops() {
            ask("start", "model", "running render\n");
            mouseClick(child("toggle-model"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(be.confirm.facts.running, "render");
            setServices(root.running());                 // still running: stays
            verify(be.confirm !== null);
            setServices(root.running({ render: { running: false, unit: null, busy: null, busy_known: false } }));
            compare(be.confirm, null);
        }

        // a question is about facts (n jobs queued, the queue can't be read); a poll that shows other facts drops it

        function queueDoc(running, pending, known) {
            return root.running({ render: { running: true, unit: "render-1.service", busy: running + pending, busy_known: known } });
        }

        function askAboutThree() {
            ask("stop", "render", "busy 3\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(be.confirm.facts.busy, 3);
        }

        function test_a_question_is_dropped_when_the_queue_it_quotes_changes() {
            askAboutThree();
            setServices(queueDoc(0, 2, true));       // 3 jobs became 2
            compare(be.confirm, null);
            compare(child("confirmBar").visible, false);
            compare(callCount("clawd-service stop render --force"), 0);
        }

        function test_a_question_is_dropped_when_the_queue_becomes_empty_or_unreadable() {
            askAboutThree();
            setServices(queueDoc(0, 0, true));
            compare(be.confirm, null);
            askAboutThree();
            setServices(queueDoc(1, 2, false));
            compare(be.confirm, null);
        }

        function test_a_question_stays_while_its_facts_hold() {
            askAboutThree();
            // a pending job started rendering: still 3, and other fields (the GPU) moved
            setServices(root.running({
                render: { running: true, unit: "render-1.service", busy: 3, busy_known: true },
                gpu: { power_w: 500, mem_gb: 20.1, temp_c: 70 },
            }));
            verify(be.confirm !== null);
            compare(child("confirmBar").visible, true);
            compare(be.confirm.text, "Render server has 3 jobs queued. Stop it anyway?");
        }

        function test_an_unreadable_queue_question_is_dropped_once_the_queue_can_be_read() {
            setServices(queueDoc(0, 0, false));
            ask("stop", "render", "busy unknown\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(be.confirm.facts.busy, "unknown");
            setServices(queueDoc(0, 0, false));      // still unreadable: stays
            verify(be.confirm !== null);
            setServices(queueDoc(0, 1, true));       // readable now: gone
            compare(be.confirm, null);
        }

        function test_a_poll_that_began_before_the_question_cannot_drop_it() {
            askAboutThree();
            const changed = { exitCode: 0, stdout: JSON.stringify(queueDoc(0, 1, true)), stderr: "" };
            be.onServicesPolled(changed, be.confirm.askedAt - 1);    // began before the question was asked
            verify(be.confirm !== null);
            be.onServicesPolled(changed, be.confirm.askedAt);        // began with it or after
            compare(be.confirm, null);
        }

        // ---- the watchdog on service commands ----

        function test_a_command_that_never_answers_is_given_up_on_and_can_be_run_again() {
            be.serviceTimeoutMs = 400;
            put("service/stop-render.hang", "1");
            be.serviceAction("stop", "render");
            compare(be.serviceBusy, "render");
            compare(child("toggle-render").enabled, false);
            compare(child("open-render").enabled, false);
            tryVerify(function () { return be.serviceBusy === ""; }, 5000);
            compare(be.lastError, "Render server: no answer after 0.4 s");
            compare(child("toggle-render").enabled, true);
            compare(child("open-render").enabled, true);
            compare(be.confirm, null);
            compare(be.serviceCmd, "");
            // the entry that run() keeps for the command text is gone
            compare(Object.keys(be.waiting).filter(function (k) { return k.indexOf("clawd-service") >= 0; }).length, 0);
            // and the same click runs again, now answered
            sh("rm -f '" + root.fakeDir + "/service/stop-render.hang'");
            be.lastError = "";
            be.serviceAction("stop", "render");
            tryVerify(function () { return be.serviceBusy === ""; }, 5000);
            compare(callCount("clawd-service stop render"), 2);
            compare(be.lastError, "");
        }

        function test_a_late_result_after_the_watchdog_is_ignored() {
            be.serviceTimeoutMs = 300;
            put("service/stop-render.hang", "1");
            be.serviceAction("stop", "render");
            const late = be.waiting[be.serviceCmd].slice();      // the callback the engine would still call
            tryVerify(function () { return be.serviceBusy === ""; }, 5000);
            compare(be.lastError, "Render server: no answer after 0.3 s");
            // it answers now, asking a question: nothing happens
            late[0]({ exitCode: 4, stdout: "busy 3\n", stderr: "" });
            compare(be.confirm, null);
            compare(be.serviceBusy, "");
            compare(be.lastError, "Render server: no answer after 0.3 s");
            // a newer command is running; the old one's late "done" must not release it
            be.serviceAction("stop", "render");
            compare(be.serviceBusy, "render");
            late[0]({ exitCode: 0, stdout: "", stderr: "" });
            compare(be.serviceBusy, "render");
            compare(child("toggle-render").enabled, false);
            // the newer one has its own watchdog
            tryVerify(function () { return be.serviceBusy === ""; }, 5000);
            compare(be.lastError, "Render server: no answer after 0.3 s");
        }

        function test_an_answer_in_time_stops_the_watchdog() {
            be.serviceTimeoutMs = 600;
            be.serviceAction("open", "render");
            tryVerify(function () { return callCount("clawd-service open render") === 1 && be.serviceBusy === ""; }, 5000);
            wait(900);                                           // past the bound
            compare(be.lastError, "");
        }

        function test_other_failures_go_to_the_error_strip() {
            put("service/start-render.rc", "3");
            put("service/start-render.err", "already running\n");
            be.serviceAction("start", "render");
            tryVerify(function () { return be.lastError.length > 0; }, 5000);
            compare(be.lastError, "Render server: already running");
            compare(be.confirm, null);
        }

        function test_buttons_are_disabled_while_a_command_runs() {
            // the fake answers at once, so look at the state around the call itself
            be.serviceBusy = "render";
            compare(child("toggle-render").enabled, false);
            compare(child("open-render").enabled, false);
            be.serviceAction("stop", "render");    // ignored while busy
            wait(100);
            compare(callCount("clawd-service stop render"), 0);
            be.serviceBusy = "";
            compare(child("toggle-render").enabled, true);
        }

        // ---- New session ----

        function test_the_new_session_menu_lists_the_profiles_and_opens_one() {
            put("profiles.txt", "Claude · Home\nClaude · docs-site\nClaude · docs-site · Work\n");
            mouseClick(child("newSessionButton"));
            compare(popup.menuOpen, true);
            tryVerify(function () { return be.profiles.length === 3; }, 5000);
            compare(be.profiles[0].label, "Home");
            const menu = child("newSessionMenu");
            compare(menu.visible, true);
            // the first entry takes the keyboard focus, and Down moves along the list
            tryCompare(child("profile-Home"), "activeFocus", true);
            keyClick(Qt.Key_Down);
            tryCompare(child("profile-docs-site"), "activeFocus", true);
            const entry = child("profile-docs-site · Work");
            verify(entry.visible);
            mouseClick(entry);
            tryVerify(function () { return callCount("clawd-new-session open Claude · docs-site · Work") === 1; }, 5000);
            compare(popup.menuOpen, false);
            compare(menu.visible, false);
        }

        function test_the_menu_closes_on_escape_and_on_a_click_outside_and_with_the_popup() {
            put("profiles.txt", "Claude · Home\n");
            mouseClick(child("newSessionButton"));
            tryVerify(function () { return be.profiles.length === 1; }, 5000);
            keyClick(Qt.Key_Escape);
            compare(popup.menuOpen, false);
            mouseClick(child("newSessionButton"));
            compare(popup.menuOpen, true);
            mouseClick(popup, 20, 700);     // inside the popup, outside the card
            compare(popup.menuOpen, false);
            popup.menuOpen = true;
            be.popupOpen = false;
            compare(popup.menuOpen, false);
            compare(callCount("clawd-new-session open"), 0);
        }

        function test_an_empty_profile_list_says_so() {
            put("profiles.txt", "");
            mouseClick(child("newSessionButton"));
            tryVerify(function () { return callCount("clawd-new-session list") >= 1; }, 5000);
            wait(100);
            compare(be.profiles.length, 0);
            compare(child("newSessionMenu").visible, true);
            // with nothing to pick, Escape still closes it
            tryCompare(child("newSessionMenu"), "activeFocus", true);
            keyClick(Qt.Key_Escape);
            compare(popup.menuOpen, false);
        }

        function test_a_failed_open_goes_to_the_error_strip() {
            put("open.rc", "3");
            be.newSession("Claude · Home");
            tryVerify(function () { return be.lastError.length > 0; }, 5000);
            compare(be.lastError, "could not open a new session (exit 3)");
        }

        // ---- Open in Code and Open folder go through clawd-launch (their own scope, outside plasmashell's cgroup) ----

        function test_open_in_code_and_open_folder_run_clawd_launch_with_the_folder_as_one_argument() {
            be.openInCode("/tmp/a b");
            be.openFolder("/tmp/it's \"here\"");
            tryVerify(function () { return callCount("clawd-launch") === 2; }, 5000);
            const launches = calls().filter(function (l) { return l.indexOf("clawd-launch") === 0; }).sort();   // the two run at once
            compare(launches[0], "clawd-launch [code] [/tmp/a b]");
            compare(launches[1], "clawd-launch [dolphin] [/tmp/it's \"here\"]");
            compare(be.lastError, "");
            // nothing starts a program any other way
            compare(callCount("code"), 0);
            compare(callCount("dolphin"), 0);
        }

        function test_a_program_that_is_not_installed_goes_to_the_error_strip() {
            put("launch.rc", "3");
            put("launch.err", "code not found\n");
            be.openInCode("/tmp/x");
            tryVerify(function () { return be.lastError.length > 0; }, 5000);
            compare(be.lastError, "code not found");
            be.lastError = "";
            sh("rm -f '" + root.fakeDir + "/launch.err'");
            be.openFolder("/tmp/x");
            tryVerify(function () { return be.lastError.length > 0; }, 5000);
            compare(be.lastError, "could not start dolphin (exit 3)");
        }

        // ---- text from a hook payload is shown as text, not as rich text (the permission question must be what is asked) ----

        function session(id, over) {
            return Object.assign({
                session_id: id, project: "proj-" + id, cwd: "/tmp/" + id, state: "working", station: "bash", activity: "bash",
                detail: "Bash · ls", age_s: 5, subagents: 0, host: "konsole",
                account: { label: "Personal", color: "#ffe08a" },
            }, over || {});
        }

        function sessionPollsPending() {
            return Object.keys(be.waiting).filter(function (k) { return k.indexOf("clawd-status") >= 0 && k.indexOf("sessions") >= 0; }).length;
        }

        // one poll of the sessions, waited for, with the Backend's own timer out of the way meanwhile
        function pollSessionsNow() {
            const timer = findChild(be, "sessionsTimer");
            timer.stop();
            tryVerify(function () { return sessionPollsPending() === 0; }, 10000);
            be.poll();
            tryVerify(function () { return sessionPollsPending() === 0; }, 10000);
            wait(50);
            timer.start();
        }

        // one canned answer for the sessions poll, taken
        function setSessions(list, extra) {
            put("sessions.json", JSON.stringify(Object.assign({
                sessions: list, quiet: false, most_urgent: list.length ? list[0].state : "",
                waiting: list.filter(function (x) { return x.state === "waiting"; }).length,
            }, extra || {})));
            pollSessionsNow();
        }

        function tooltipOf(item) {
            for (let i = 0; i < item.data.length; i++) if (item.data[i].objectName === "clawdTip") return item.data[i];
            return null;
        }

        // every visual item under `item` that has a textFormat (a Text or a Label)
        function textItems(item, found) {
            if (item.textFormat !== undefined) found.push(item);
            for (let i = 0; i < item.children.length; i++) textItems(item.children[i], found);
            return found;
        }

        readonly property string markup: "<b>Run</b> <img src=\"a\"> &lt;x&gt;<br>"

        function test_hook_text_is_shown_as_plain_text_in_the_row_the_tag_and_the_tooltip() {
            setSessions([session("a", { project: "<i>proj</i>", detail: markup, account: { label: "<u>Work</u>", color: "#5aa9e6" } })]);
            tryVerify(function () { return be.sessionModel.count === 1; }, 5000);
            const detail = child("rowDetail");
            compare(detail.textFormat, Text.PlainText);
            compare(detail.text, markup);
            // painted as the literal characters: as wide as the same string in a text that is plain by construction
            const ref = Qt.createQmlObject('import QtQuick; Text { textFormat: Text.PlainText }', root);
            ref.font = detail.font;
            ref.text = markup;
            compare(detail.contentWidth, ref.contentWidth);
            ref.destroy();
            compare(child("rowProject").textFormat, Text.PlainText);
            compare(child("rowProject").text, "<i>proj</i>");
            compare(child("rowAccount").textFormat, Text.PlainText);
            compare(child("rowAccount").text, "<u>Work</u>");
            // the name tag under the Clawd, and its tooltip
            tryVerify(function () { return findChild(popup, "tagText") !== null; }, 5000);
            compare(child("tagText").textFormat, Text.PlainText);
            compare(child("tagText").text, "<i>proj</i>");
            // the tooltip is not an item of the scene (a popup), so it is found through its MouseArea's declared children
            const tip = tooltipOf(child("clawdHit"));
            verify(tip !== null, "no tooltip on the Clawd");
            compare(tip.text, markup);
            compare(tip.contentItem.textFormat, Text.PlainText);
            compare(tip.contentItem.text, markup);
            // hovering shows it, as plain text
            const at = child("clawdHit").mapToItem(popup, 20, 20);
            mouseMove(popup, at.x, at.y);
            tryVerify(function () { return tip.visible; }, 5000);
            compare(tip.contentItem.textFormat, Text.PlainText);
            mouseMove(popup, 5, 5);
            tryVerify(function () { return !tip.visible; }, 5000);
        }

        // ---- a state clawd-status corrected, or marked as quiet, says so (docs/INTERNALS.md, "what the process tree adds") ----

        function test_a_corrected_or_quiet_session_says_so_in_its_row_and_its_tooltip() {
            setSessions([
                session("a", { state: "working", station: "bash", rank: 3, detail: "Running Bash: git push", state_source: "inferred",
                               hook_state: "waiting", inferred: "approved" }),
                session("b", { state: "idle", station: "idle", rank: 0, activity: "none", detail: "Bash · sleep 40",
                               state_source: "inferred", hook_state: "working", inferred: "interrupted" }),
                session("c", { detail: "Thinking", stale: true, stale_s: 900 }),
                session("d", { detail: "Read · a.py" }),
            ]);
            tryVerify(function () { return be.sessionModel.count === 4; }, 5000);
            const rows = collectNamed(popup, "rowDetail");
            compare(rows.length, 4);
            compare(rows[0].text, "inferred: approved · Running Bash: git push");
            compare(rows[1].text, "inferred: interrupted · Bash · sleep 40");
            compare(rows[2].text, "no activity for 15 m · Thinking");
            compare(rows[3].text, "Read · a.py");
            // a note dims the line (the shared muted colour); the others keep the secondary one
            const muted = Qt.color("#a1a9b1"), secondary = Qt.color("#c8ced4");
            for (let i = 0; i < 3; i++) compare(rows[i].color, muted, "row " + i);
            compare(rows[3].color, secondary);
            for (let i = 0; i < 4; i++) compare(rows[i].textFormat, Text.PlainText);
            // the model keeps the note out of the state itself: the row's state is the corrected one
            compare(be.sessionModel.get(0).sstate, "working");
            compare(be.sessionModel.get(1).sstate, "idle");
            compare(be.sessionModel.get(2).sstate, "working");
            // and the Clawd's tooltip has the same words
            const tips = collectNamed(popup, "clawdHit").map(tooltipOf);
            const texts = tips.map(function (x) { return x ? x.text : ""; });
            verify(texts.indexOf("inferred: approved · Running Bash: git push") >= 0, "tooltips: " + JSON.stringify(texts));
            verify(texts.indexOf("no activity for 15 m · Thinking") >= 0, "tooltips: " + JSON.stringify(texts));
            verify(texts.indexOf("Read · a.py") >= 0, "tooltips: " + JSON.stringify(texts));
        }

        // ---- the agents of a session (`agents` in `clawd-status sessions`) are Clawds of their own in the office; the row keeps the lead's
        // own detail. The lead is in the meeting room only while one of them is being briefed ----

        function test_the_agents_of_a_session_are_clawds_and_the_lead_follows_the_briefing() {
            const agents = [
                { id: "a", type: "general-purpose", activity: "brief", detail: markup, waiting: false, since: 10 },
                { id: "b\nb", type: "", activity: "bash", detail: "Bash · npm test", waiting: true, since: 20 },
                { id: "<c>", type: "Explore", activity: "read", detail: "Read · x", waiting: false, since: 30 },
            ];
            setSessions([
                session("a", { state: "working", station: "meeting", activity: "think", subagents: 3, detail: "Edit · index.md", agents: agents }),
                session("b", { agents: [] }),
                session("c"),
            ]);
            tryVerify(function () { return be.sessionModel.count === 3; }, 5000);
            const rows = collectNamed(popup, "rowDetail");
            compare(rows.length, 3);
            compare(rows[0].text, "Edit · index.md");           // the lead's own detail: nothing of the agents in it
            compare(be.sessions[0].agents.length, 3);
            const poses = function () {
                const out = {};
                collectNamed(popup, "clawd").forEach(function (c) { out[c.key] = c.pose; });
                return out;
            };
            tryVerify(function () { return collectNamed(popup, "clawd").length === 6; }, 5000);
            let at = poses();
            compare(at["L:a"], "briefing");
            compare(at["S:a:a"], "ready");                       // being briefed: at the table
            compare(at["S:a:b%0Ab"] || at["S:a:b\nb"], "waiting");   // it asks: at the door
            compare(at["S:a:<c>"], "working");
            // the briefing is over: nobody is being briefed, the lead is at its own station and the agents work
            setSessions([
                session("a", { state: "working", station: "write", activity: "write", subagents: 3, detail: "Edit · index.md",
                               agents: agents.map(function (x) { return Object.assign({}, x, { activity: "write", waiting: false }); }) }),
                session("b", { agents: [] }),
                session("c"),
            ]);
            tryVerify(function () { return poses()["L:a"] === "working"; }, 5000);
            at = poses();
            compare(at["S:a:a"], "working");
            compare(collectNamed(popup, "clawd").length, 6);
            compare(collectNamed(popup, "rowDetail")[0].text, "Edit · index.md");
            // agents of every shape (a list with a null, a number, text; ten thousand entries): the office goes on
            setSessions([
                session("a", { agents: "text" }), session("b", { agents: null }), session("c", { agents: [null, 7, "x", {}, { id: 5 }] }),
                session("d", { agents: [{ id: "x", activity: "dance", detail: 5, type: ["y"], waiting: "yes", since: "never" }] }),
            ]);
            tryVerify(function () { return be.sessionModel.count === 4; }, 5000);
            compare(be.sessionModel.get(0).sid, "a");
            tryVerify(function () { return collectNamed(popup, "clawd").length >= 4; }, 5000);
        }

        function test_the_fakes_canned_sessions_with_agents_are_read_and_drawn() {
            // no sessions.json, but the flag file: tests/fakebin_widget/clawd-status prints its canned document of two sessions
            put("sessions.agents", "");
            pollSessionsNow();
            tryVerify(function () { return be.sessionModel.count === 2; }, 5000);
            const lead = be.sessions[1];
            compare(lead.station, "meeting");
            compare(lead.agents.length, 3);
            compare(lead.agents[2].activity, "brief");
            compare(be.sessions[0].agents.length, 0);
            // two leads and the three subagents of the second
            tryVerify(function () { return collectNamed(popup, "clawd").length === 5; }, 5000);
            const by = {};
            collectNamed(popup, "clawd").forEach(function (c) { by[c.key] = c; });
            compare(by["L:fake-api-server"].pose, "briefing");
            compare(by["S:fake-api-server:agent-3"].pose, "ready");
            compare(by["S:fake-api-server:agent-1"].pose, "working");
            compare(by["S:fake-api-server:agent-2"].pose, "working");
            compare(by["L:fake-docs-site"].pose, "working");
            // the row of the second session says `3 agents`, beside the lead's own detail
            const counts = collectNamed(popup, "rowAgentCount").filter(function (x) { return x.visible; });
            compare(counts.length, 1);
            compare(counts[0].text, "3 agents");
            sh("rm -f '" + root.fakeDir + "/sessions.agents'");
        }

        function test_a_note_and_the_count_of_agents_are_both_in_the_row() {
            const agents = [{ id: "x", type: "Explore", activity: "read", detail: "Read · a.py", waiting: false, since: 10 },
                            { id: "y", type: "general-purpose", activity: "bash", detail: "Bash · npm test", waiting: false, since: 11 }];
            setSessions([
                session("a", { state: "working", station: "bash", activity: "bash", rank: 3, detail: "Running Bash: git push", state_source: "inferred",
                               hook_state: "waiting", inferred: "approved", subagents: 2, agents: agents }),
                session("b", { detail: "Thinking", stale: true, stale_s: 900, subagents: 2, agents: agents }),
            ]);
            tryVerify(function () { return be.sessionModel.count === 2; }, 5000);
            const rows = collectNamed(popup, "rowDetail");
            compare(rows[0].text, "inferred: approved · Running Bash: git push");
            compare(rows[1].text, "no activity for 15 m · Thinking");
            const muted = Qt.color("#a1a9b1");
            compare(rows[0].color, muted);
            compare(rows[1].color, muted);
            const counts = collectNamed(popup, "rowAgentCount").filter(function (c) { return c.visible; });
            compare(counts.length, 2);
            for (const c of counts) compare(c.text, "2 agents");
            // the count is beside the detail, in its own column, and the note is not cut by it: the detail is the line that gives way
            for (let i = 0; i < 2; i++) {
                const d = rows[i].mapToItem(popup, 0, 0);
                const c = counts[i].mapToItem(popup, 0, 0);
                verify(d.x + rows[i].width <= c.x, "the detail ends where the count begins");
                verify(rows[i].width >= 200, "the detail has " + rows[i].width + " px");
            }
            // the Clawd's tooltip keeps the note as well
            const texts = collectNamed(popup, "clawdHit").map(tooltipOf).map(function (x) { return x ? x.text : ""; });
            verify(texts.indexOf("inferred: approved · Running Bash: git push") >= 0, JSON.stringify(texts));
        }

        function test_a_note_goes_away_with_the_next_poll() {
            setSessions([session("a", { detail: "Thinking", stale: true, stale_s: 900 })]);
            tryVerify(function () { return be.sessionModel.count === 1; }, 5000);
            compare(child("rowDetail").text, "no activity for 15 m · Thinking");
            setSessions([session("a", { detail: "Bash · ls" })]);
            tryVerify(function () { return child("rowDetail").text === "Bash · ls"; }, 5000);
            compare(child("rowDetail").color, Qt.color("#c8ced4"));
        }

        function test_every_text_in_the_popup_is_plain_text() {
            setSessions([session("a", { detail: markup }), session("b", { state: "waiting", station: "waiting", detail: "Wants to run Bash: <b>x</b>" })]);
            tryVerify(function () { return be.sessionModel.count === 2; }, 5000);
            be.lastError = "<b>boom</b>";
            popup.menuOpen = true;
            put("profiles.txt", "Claude · <b>Home</b>\n");
            be.loadProfiles();
            tryVerify(function () { return be.profiles.length === 1; }, 5000);
            const found = textItems(popup, []);
            verify(found.length > 30, "found only " + found.length + " texts");
            for (let i = 0; i < found.length; i++)
                compare(found[i].textFormat, Text.PlainText, "text #" + i + " '" + found[i].text + "'");
            popup.menuOpen = false;
            be.lastError = "";
        }

        // ---- the confirmation bar does not move the rows, and a click aimed before it appeared does nothing ----

        function test_the_confirm_bar_does_not_move_the_rows() {
            const slot = child("confirmBarSlot");
            const rowAt = function (name) { return child(name).mapToItem(popup, 0, 0).y; };
            const before = { model: rowAt("toggle-model"), render: rowAt("toggle-render"), docs: rowAt("open-docs"), slot: slot.mapToItem(popup, 0, 0).y };
            const heightBefore = popup.implicitHeight;
            // as tall as the bar: a 32 px button with 8 px above and below it
            verify(slot.height >= 48 && slot.height === child("confirmBar").implicitHeight,
                   "the bar's place is " + slot.height + " px tall with no bar shown");
            compare(child("confirmBar").visible, false);
            ask("stop", "render", "busy 3\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            compare(child("confirmBar").visible, true);
            compare(popup.implicitHeight, heightBefore);
            compare(rowAt("toggle-model"), before.model);
            compare(rowAt("toggle-render"), before.render);
            compare(rowAt("open-docs"), before.docs);
            compare(slot.mapToItem(popup, 0, 0).y, before.slot);
            // the bar sits in its place
            compare(child("confirmBar").mapToItem(popup, 0, 0).y, before.slot);
            // and going away moves nothing either
            be.cancelConfirm();
            compare(child("confirmBar").visible, false);
            compare(popup.implicitHeight, heightBefore);
            compare(rowAt("toggle-model"), before.model);
        }

        function test_a_click_on_a_service_row_just_after_the_question_appears_does_nothing() {
            be.questionGraceMs = 60000;       // the whole test is inside the window
            ask("stop", "render", "busy 3\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            const asked = be.confirm.askedAt;
            // the second click of a double-click, and clicks on the other rows
            mouseClick(child("toggle-render"));
            mouseClick(child("toggle-model"));
            mouseClick(child("open-render"));
            mouseClick(child("open-docs"));
            wait(150);
            compare(callCount("clawd-service stop render"), 1);
            compare(callCount("clawd-service start model"), 0);
            compare(callCount("clawd-service open"), 0);
            verify(be.confirm !== null);
            compare(be.confirm.askedAt, asked);          // the same question, not asked again
            compare(be.serviceBusy, "");
            // the bar's own buttons work at once: Cancel declines
            mouseClick(child("cancelButton"));
            compare(be.confirm, null);
        }

        function test_a_click_on_a_service_row_after_the_window_works_again() {
            be.questionGraceMs = 300;
            ask("stop", "render", "busy 3\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            wait(400);
            mouseClick(child("toggle-model"));
            tryVerify(function () { return callCount("clawd-service start model") === 1; }, 5000);
            compare(be.confirm, null);       // a new action replaces the open question, as before
        }

        function test_the_confirm_button_is_not_held_back_by_the_window() {
            be.questionGraceMs = 60000;
            ask("stop", "render", "busy 3\n");
            mouseClick(child("toggle-render"));
            tryVerify(function () { return be.confirm !== null; }, 5000);
            mouseClick(child("confirmButton"));
            tryVerify(function () { return callCount("clawd-service stop render --force") === 1; }, 5000);
        }

        // ---- failed polls: the attention state does not stick ----

        function test_three_failed_session_polls_in_a_row_clear_the_attention_state() {
            setSessions([session("a", { state: "waiting", station: "waiting" })]);
            tryVerify(function () { return be.waitingCount === 1; }, 5000);
            compare(be.mostUrgent, "waiting");
            const sessionsTimer = findChild(be, "sessionsTimer");
            sessionsTimer.stop();
            tryVerify(function () { return sessionPollsPending() === 0; }, 10000);
            const failed = { exitCode: 1, stdout: "", stderr: "boom" };
            be.onPolled(failed, be.quietEpoch);
            be.onPolled(failed, be.quietEpoch);
            compare(be.available, false);
            compare(be.waitingCount, 1);                  // two failures: the last answer still stands
            compare(be.mostUrgent, "waiting");
            be.onPolled(failed, be.quietEpoch);
            compare(be.waitingCount, 0);
            compare(be.mostUrgent, "");
            compare(be.failedPolls, 3);
            be.onPolled({ exitCode: 0, stdout: "not json", stderr: "" }, be.quietEpoch);    // damaged output is a failure too
            compare(be.waitingCount, 0);
            // an answer brings it all back, and the count starts again
            be.onPolled({ exitCode: 0, stdout: JSON.stringify({ sessions: [session("a", { state: "waiting", station: "waiting" })], quiet: false,
                                                                  most_urgent: "waiting", waiting: 1 }), stderr: "" }, be.quietEpoch);
            compare(be.available, true);
            compare(be.failedPolls, 0);
            compare(be.waitingCount, 1);
            compare(be.mostUrgent, "waiting");
            be.onPolled(failed, be.quietEpoch);
            be.onPolled(failed, be.quietEpoch);
            compare(be.waitingCount, 1);
            sessionsTimer.start();
        }

        // ---- an account colour that is not #rrggbb ----

        function test_a_bad_account_colour_falls_back_to_the_other_grey() {
            const bad = ["notacolour", "#12", "#gggggg", "rgb(1,2,3)", "", 7, null];
            const list = [];
            for (let i = 0; i < bad.length; i++) list.push(session("c" + i, { account: { label: "L" + i, color: bad[i] } }));
            list.push(session("ok", { account: { label: "Fine", color: "#5aa9e6" } }));
            setSessions(list);
            tryVerify(function () { return be.sessionModel.count === bad.length + 1; }, 5000);
            for (let i = 0; i < bad.length; i++) compare(be.sessionModel.get(i).acctColor, "#c8ced4", String(bad[i]));
            compare(be.sessionModel.get(bad.length).acctColor, "#5aa9e6");
            // and the rows drew with it (no "Unable to assign" in the run's output: test_widget_qml checks that)
            const accounts = [];
            const all = textItems(popup, []);
            for (let i = 0; i < all.length; i++) if (all[i].objectName === "rowAccount") accounts.push(all[i]);
            verify(accounts.length >= 1);
            for (let i = 0; i < accounts.length; i++) {
                const wanted = accounts[i].text === "Fine" ? "#5aa9e6" : "#c8ced4";
                compare(String(accounts[i].color), wanted, accounts[i].text);
            }
        }

        // ---- the sessions poll is still there ----

        // ---- a poll that never answers is dropped, and the next one is a new process ----

        // The poll in flight is given `timeout` ms; asked again too soon it is left alone, asked again past it the poll is dropped
        // and started anew, and that must be a new process (the engine would answer a repeated command with the one that is still
        // hanging), which answers at once: the fake's hung one sleeps for 8 s.
        function test_a_sessions_poll_that_never_answers_is_dropped_and_a_new_process_answers() {
            findChild(be, "sessionsTimer").stop();
            tryVerify(function () { return sessionPollsPending() === 0; }, 10000);
            put("sessions.json", JSON.stringify({ sessions: [session("a")], quiet: false, most_urgent: "working", waiting: 0 }));
            put("sessions.hang", "");
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            be.sessionsTimeoutMs = 300;
            be.poll();
            verify(be.sessionsCmd !== "" && be.sessionsCmd.indexOf("#") < 0, "the poll is asked as it always is, started directly: " + be.sessionsCmd);
            tryVerify(function () { return callCount("clawd-status sessions") === 1; }, 5000);
            sh("rm -f '" + root.fakeDir + "/sessions.hang'");
            be.poll();                              // too soon, if it is still within its 300 ms: left alone
            wait(400);
            be.poll();                              // past it: dropped, asked again
            verify(be.sessionsCmd.indexOf(" #") > 0, "the retry has a text of its own: " + be.sessionsCmd);
            tryVerify(function () { return be.sessionModel.count === 1; }, 5000);
            verify(callCount("clawd-status sessions") >= 2, "a new process was not started: " + calls().join(" | "));
            compare(be.available, true);
            tryVerify(function () { return be.sessionsCmd === ""; }, 5000);
            be.poll();                              // and the next poll is the plain one again
            verify(be.sessionsCmd.indexOf("#") < 0, be.sessionsCmd);
            tryVerify(function () { return be.sessionsCmd === ""; }, 5000);
            findChild(be, "sessionsTimer").start();
        }

        function test_a_services_poll_that_never_answers_is_dropped_and_a_new_process_answers() {
            tryVerify(function () { return be.servicesCmd === ""; }, 10000);
            put("services.hang", "");
            sh("rm -f '" + root.fakeDir + "/calls.log'");
            be.servicesTimeoutMs = 300;
            const before = be.servicesAnswers;
            be.pollServices();
            verify(be.servicesCmd.indexOf("#") < 0, be.servicesCmd);
            tryVerify(function () { return callCount("clawd-status services") === 1; }, 5000);
            sh("rm -f '" + root.fakeDir + "/services.hang'");
            wait(400);
            be.pollServices();                      // past its time: dropped, asked again
            verify(be.servicesCmd.indexOf(" #") > 0, be.servicesCmd);
            tryVerify(function () { return be.servicesAnswers > before; }, 5000);
            verify(callCount("clawd-status services") >= 2, "a new process was not started: " + calls().join(" | "));
            compare(be.servicesFailed, false);
            compare(be.serviceRows.length, 3);
            tryVerify(function () { return be.servicesCmd === ""; }, 5000);
            be.pollServices();
            verify(be.servicesCmd.indexOf("#") < 0, be.servicesCmd);
            tryVerify(function () { return be.servicesCmd === ""; }, 5000);
        }

        function test_the_sessions_poll_still_runs() {
            tryVerify(function () { return callCount("clawd-status sessions") >= 1; }, 5000);
        }
    }
}
