// The window at the four times of day the office knows (sky() in office.mjs): one grab of the whole office for each.
import QtQuick
import QtQuick.Window
import "../pkg/contents/code/office.mjs" as OfficeLogic
import "../pkg/contents/ui"
import "config.js" as Cfg

Window {
    id: win
    visible: true
    width: 820
    height: 400
    color: "#202326"

    Office {
        id: office
        styleId: "classic"      // the shipped window, at x 692: the crop of sky.png is made for it
        sessions: []
        popupOpen: false
    }

    // [file name, hour, minute]: one time inside each of the four spans (dawn 05:30, day 08:00, dusk 17:00, night 20:00)
    readonly property var times: [["dawn", 6, 30], ["day", 12, 30], ["dusk", 18, 0], ["night", 22, 0]]

    function show(i, done) {
        const t = win.times[i];
        office.skyNow = OfficeLogic.sky(new Date(2026, 11, 19, t[1], t[2]));
        console.log("PHASE " + t[0] + " " + office.skyNow.phase);
        cap.save(office, "sky-" + t[0] + "-raw.png", done);
    }

    Capture {
        id: cap
        steps: [
            { ms: 800, run: function (done) { win.show(0, done); } },
            { ms: 300, run: function (done) { win.show(1, done); } },
            { ms: 300, run: function (done) { win.show(2, done); } },
            { ms: 300, run: function (done) { win.show(3, done); } }
        ]
        Component.onCompleted: start()
    }
}
