// The whole popup of a narrow room: the screen leaves Cfg.availableWidth x Cfg.availableHeight, so the popup goes compact (a short
// list, the Services section folded, the office drawn smaller when it must be). The popup's style is Cfg.style; the row Cfg.selected is open.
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
            availableWidth: Cfg.availableWidth
            availableHeight: Cfg.availableHeight
        }
    }

    Capture {
        id: cap
        steps: [
            { ms: 5000, run: function (done) {
                const office = cap.find(popup, function (it) { return it.skyNow !== undefined; });
                office.skyNow = OfficeLogic.sky(new Date(2026, 11, 19, 12, 30));
                popup.selectedId = Cfg.selected;
                if (!be.polled || be.servicesAnswers === 0) console.warn("capture: the backend has not answered yet");
                done();
            } },
            { ms: 800, run: function (done) {
                console.log("COMPACT level " + popup.level.index + " zoom " + popup.zoom + " rows " + popup.maxRows + " size " + popup.implicitWidth + "x" + popup.implicitHeight);
                cap.report("popup", popup, popup);
                cap.saveMatted(backdrop, "compact-raw", done);
            } }
        ]
        Component.onCompleted: start()
    }
}
