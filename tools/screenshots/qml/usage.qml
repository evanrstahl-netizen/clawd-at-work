// The popup for usage.png: the session list with the context meters and the totals under it, as it is (grab 1), and with the first row
// opened, so its timeline and the line that splits its tokens show (grab 2; Cfg.selected names the row). The script crops each grab
// from the top of the session list to the bottom of the totals line.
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
        }
    }

    Capture {
        id: cap
        steps: [
            { ms: 5000, run: function (done) {
                const office = cap.find(popup, function (it) { return it.skyNow !== undefined; });
                office.skyNow = OfficeLogic.sky(new Date(2026, 11, 19, 12, 30));
                if (!be.polled || be.history === null || be.usage.doc === null) console.warn("capture: the backend has not answered yet");
                done();
            } },
            { ms: 800, run: function (done) {
                const list = cap.find(popup, function (it) { return it.objectName === "sessionList"; });
                const footer = cap.find(popup, function (it) { return it.objectName === "usageFooter"; });
                cap.report("list", list, popup);
                cap.report("footer", footer, popup);
                if (!footer.visible) console.warn("capture: the totals line is not there");
                cap.saveMatted(backdrop, "usage-closed-raw", done);
            } },
            { ms: 100, run: function (done) {
                popup.selectedId = Cfg.selected;
                done();
            } },
            { ms: 800, run: function (done) {
                const list = cap.find(popup, function (it) { return it.objectName === "sessionList"; });
                const footer = cap.find(popup, function (it) { return it.objectName === "usageFooter"; });
                cap.report("list2", list, popup);
                cap.report("footer2", footer, popup);
                cap.saveMatted(backdrop, "usage-open-raw", done);
            } }
        ]
        Component.onCompleted: start()
    }
}
