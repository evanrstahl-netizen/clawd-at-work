// The whole popup on the real Backend.qml and Popup.qml, fed by the fake scripts in ../fakebin: popup.png, then the New
// session menu open (new-session), then the confirmation bar up (confirm), then the Office style menu open (styles).
import QtQuick
import QtQuick.Window
import "../pkg/contents/code/office.mjs" as OfficeLogic
import "../pkg/contents/ui"
import "config.js" as Cfg

Window {
    id: win
    visible: true
    width: popup.implicitWidth
    height: popup.implicitHeight
    color: "#ffffff"

    Backend {
        id: be
        popupOpen: true
    }

    // what the popup is drawn on while it is grabbed (see Capture.saveMatted)
    Rectangle {
        id: backdrop
        width: popup.width
        height: popup.height
        color: "#000000"

        Popup {
            id: popup
            backend: be
            popupOpen: true
            pinned: false
            officeStyle: Cfg.style
        }
    }

    Capture {
        id: cap
        steps: [
            { ms: 5000, run: function (done) {
                // the popup is built for the time it is opened: show it at midday
                const office = cap.find(popup, function (it) { return it.skyNow !== undefined; });
                office.skyNow = OfficeLogic.sky(new Date(2026, 11, 19, 12, 30));
                popup.selectedId = Cfg.selected;
                if (!be.polled || be.servicesAnswers === 0) console.warn("capture: the backend has not answered yet");
                done();
            } },
            { ms: 600, run: function (done) {
                cap.report("popup", popup, popup);
                cap.saveMatted(backdrop, "popup-raw", done);
            } },
            { ms: 100, run: function (done) {
                popup.toggleMenu();
                done();
            } },
            { ms: 800, run: function (done) {
                const card = cap.find(popup, function (it) { return it.objectName === "newSessionCard"; });
                cap.report("menu", card, popup);
                cap.saveMatted(backdrop, "menu-raw", done);
            } },
            { ms: 100, run: function (done) {
                popup.menuOpen = false;
                done();
            } },
            { ms: 300, run: function (done) {
                be.serviceAction("stop", "render");
                done();
            } },
            { ms: 1000, run: function (done) {
                const services = cap.find(popup, function (it) { return it.objectName === "services"; });
                cap.report("services", services, popup);
                if (be.confirm === null) console.warn("capture: no question is open");
                cap.saveMatted(backdrop, "confirm-raw", done);
            } },
            { ms: 100, run: function (done) {
                be.cancelConfirm();
                popup.styleMenuOpen = true;
                done();
            } },
            { ms: 800, run: function (done) {
                const card = cap.find(popup, function (it) { return it.objectName === "styleMenuCard"; });
                cap.report("stylemenu", card, popup);
                cap.saveMatted(backdrop, "styles-raw", done);
            } }
        ]
        Component.onCompleted: start()
    }
}
