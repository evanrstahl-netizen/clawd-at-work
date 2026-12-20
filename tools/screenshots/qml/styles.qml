// The office on its own in one style (Cfg.style) with the normal scene (4 sessions, 9 subagents) or the stress scene (6 sessions,
// 24 subagents; Cfg.kind): office-<style>.png and office-<style>-stress.png. Drawn settled, as the office is drawn while the popup is
// closed, at midday.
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
        sessions: Cfg.kind === "stress" ? Scn.stress : Scn.normal
        popupOpen: false
        placeClosed: true       // drawn settled, as the popup is when it opens
        skyNow: OfficeLogic.sky(new Date(2026, 11, 19, 12, 30))
    }

    Capture {
        id: cap
        steps: [
            { ms: 1500, run: function (done) {
                cap.report("office", office, office);
                cap.save(office, Cfg.name + ".png", done);
            } }
        ]
        Component.onCompleted: start()
    }
}
