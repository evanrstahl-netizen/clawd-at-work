// The popup for history.png: the first row opened, so its timeline shows, and the Recently finished list opened (Cfg.selected
// names the row). The script crops the grab from the top of the session list to the bottom of the list.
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
                const office = cap.find(popup, function (it) { return it.skyNow !== undefined; });
                office.skyNow = OfficeLogic.sky(new Date(2026, 11, 19, 12, 30));
                popup.selectedId = Cfg.selected;
                popup.recentOpen = true;
                if (!be.polled || be.history === null) console.warn("capture: the backend has not answered yet");
                done();
            } },
            { ms: 800, run: function (done) {
                const list = cap.find(popup, function (it) { return it.objectName === "recentList"; });
                const recent = cap.find(popup, function (it) { return it.objectName === "recent"; });
                const sessions = cap.find(popup, function (it) { return it.objectName === "sessionList"; });
                cap.report("list", sessions, popup);
                cap.report("recent", recent, popup);
                if (!list.visible) console.warn("capture: the Recently finished list is not open");
                cap.saveMatted(backdrop, "history-raw", done);
            } }
        ]
        Component.onCompleted: start()
    }
}
