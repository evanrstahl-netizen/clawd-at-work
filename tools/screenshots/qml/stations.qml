// The office with one Clawd at every station, drawn settled (as the office is drawn while the popup is closed).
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
        sessions: Scn.stations
        popupOpen: false
        placeClosed: true       // drawn settled, as the popup is when it opens
        skyNow: OfficeLogic.sky(new Date(2026, 11, 19, 12, 30))
    }

    Capture {
        id: cap
        steps: [
            { ms: 1500, run: function (done) { cap.save(office, "stations-raw.png", done); } }
        ]
        Component.onCompleted: start()
    }
}
