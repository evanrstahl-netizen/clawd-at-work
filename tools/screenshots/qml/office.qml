// The office on its own, animated: sessions change state at set times and their Clawds walk to the new station.
// The sessions come from scenario.js (made by tools/make_screenshots.py); Office.qml does the placing and the walking.
import QtQuick
import QtQuick.Window
import "../pkg/contents/code/office.mjs" as OfficeLogic
import "../pkg/contents/ui"
import "config.js" as Cfg
import "scenario.js" as Scn

Window {
    id: win
    visible: true
    width: office.width
    height: office.height
    color: "#202326"

    Office {
        id: office
        styleId: Cfg.style
        sessions: Scn.frames[0]
        popupOpen: true
        quiet: false
    }

    property int nextEvent: 0

    Capture {
        id: cap
        steps: [
            { ms: 5000, run: function (done) {
                // let the poses that play once (done, sleeping) settle, and show the window at midday
                office.skyNow = OfficeLogic.sky(new Date(2026, 11, 19, 12, 30));
                done();
            } },
            { ms: 100, run: function (done) {
                cap.record(office, "office", Scn.duration * 1000, function (t) {
                    while (win.nextEvent < Scn.events.length && Scn.events[win.nextEvent].at * 1000 <= t) {
                        office.sessions = Scn.frames[Scn.events[win.nextEvent].frame];
                        win.nextEvent += 1;
                    }
                }, done);
            } }
        ]
        Component.onCompleted: start()
    }
}
