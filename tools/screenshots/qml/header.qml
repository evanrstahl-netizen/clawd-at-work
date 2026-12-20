// The popup again, for its header: Keep open and Quiet as they look switched off (Cfg.pinned false, the fake status says
// quiet false) and switched on (Cfg.pinned true, the fake status says quiet true; the widget then hides the GPU line), and with
// the note that says what changed while the popup was closed (Cfg.away: the popup is closed and opened again, 20 minutes on
// the picture's own clock, Cfg.now).
import QtQuick
import QtQuick.Window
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
            pinned: Cfg.pinned
            officeStyle: Cfg.style
        }
    }

    Capture {
        id: cap
        steps: [
            { ms: 3000, run: function (done) {
                if (be.quiet !== Cfg.pinned) console.warn("capture: quiet mode is " + be.quiet);
                if (Cfg.away) {
                    be.clock = function () { return Cfg.now; };
                    be.popupOpen = false;
                    be.closedAt = Cfg.now - 1200;
                    be.popupOpen = true;
                }
                done();
            } },
            { ms: 1500, run: function (done) {
                if (Cfg.away && be.awayText === "") console.warn("capture: the note did not come");
                cap.saveMatted(backdrop, Cfg.name, done);
            } }
        ]
        Component.onCompleted: start()
    }
}
