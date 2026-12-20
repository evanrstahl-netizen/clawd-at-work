// A small script runner for the picture scenes: it runs `steps` one after another, and saves what an item draws.
//
// Each step is {ms, run}. `run(done)` is called `ms` milliseconds after the step before it ended, and must call `done()`
// when it is through (at once, or from the callback of a grab). After the last step the program quits.
import QtQuick
import "config.js" as Cfg

Item {
    id: cap

    property var steps: []
    property int index: 0
    property var current: null

    function start() {
        advance();
    }

    function advance() {
        if (index >= steps.length) {
            Qt.quit();
            return;
        }
        current = steps[index];
        index += 1;
        timer.interval = Math.max(1, current.ms);
        timer.restart();
    }

    // Saves what `item` draws, at its own size, as `name` in the output folder, then calls done().
    function save(item, name, done) {
        item.grabToImage(function (result) {
            if (!result.saveToFile(Cfg.out + "/" + name)) console.warn("capture: could not save " + name);
            if (done) done();
        });
    }

    // Qt hands back an opaque image when the scene holds the office's room drawing, so the popup's rounded corners come out
    // black. To keep them transparent, `item` (a backdrop that holds the popup) is grabbed twice, once on black and once on
    // white, and the script works the transparency out from the two: <name>-black.png and <name>-white.png.
    function saveMatted(item, name, done) {
        item.color = "#000000";
        item.grabToImage(function (onBlack) {
            if (!onBlack.saveToFile(Cfg.out + "/" + name + "-black.png")) console.warn("capture: could not save " + name);
            item.color = "#ffffff";
            item.grabToImage(function (onWhite) {
                if (!onWhite.saveToFile(Cfg.out + "/" + name + "-white.png")) console.warn("capture: could not save " + name);
                if (done) done();
            });
        });
    }

    // The first item at or under `item` for which test(item) is true, or null.
    function find(item, test) {
        if (test(item)) return item;
        const kids = item.children;
        for (let i = 0; i < kids.length; i++) {
            const found = find(kids[i], test);
            if (found) return found;
        }
        return null;
    }

    // Writes "GEOM <name> x y w h" for `item`'s box in `base`'s coordinates; the script reads it from the log.
    function report(name, item, base) {
        const p = item.mapToItem(base, 0, 0);
        console.log("GEOM " + name + " " + Math.round(p.x) + " " + Math.round(p.y) + " " + Math.round(item.width) + " " + Math.round(item.height));
    }

    // --- recording ---
    // record() grabs `item` over and over for `durationMs` and then saves the frames as <prefix>-0000.png, ... in the
    // output folder. Each frame's time (ms since the start) is logged as "FRAME <prefix> <number> <ms>", because the
    // grabs do not come at an even rate: the script picks frames from that log. `onTick(ms)` runs before each attempt,
    // so a scene can change the data at set times. Calls done() when the frames are saved.
    property var shots: []
    property bool grabbing: false
    property double recStart: 0
    property double recDuration: 0
    property string recPrefix: ""
    property var recItem: null
    property var recTick: null
    property var recDone: null

    function record(item, prefix, durationMs, onTick, done) {
        shots = [];
        grabbing = false;
        recItem = item;
        recPrefix = prefix;
        recDuration = durationMs;
        recTick = onTick;
        recDone = done;
        recStart = Date.now();
        recTimer.start();
    }

    function flush() {
        for (let i = 0; i < shots.length; i++) {
            const n = ("0000" + i).slice(-4);
            if (!shots[i].res.saveToFile(Cfg.out + "/" + recPrefix + "-" + n + ".png")) console.warn("capture: could not save frame " + n);
            console.log("FRAME " + recPrefix + " " + n + " " + shots[i].t);
        }
        shots = [];
        recDone();
    }

    Timer {
        id: recTimer
        interval: 20
        repeat: true
        onTriggered: {
            const t = Date.now() - cap.recStart;
            if (cap.recTick) cap.recTick(t);
            if (t >= cap.recDuration) {
                recTimer.stop();
                flushTimer.start();
                return;
            }
            if (cap.grabbing) return;
            cap.grabbing = true;
            cap.recItem.grabToImage(function (result) {
                cap.shots.push({ t: t, res: result });
                cap.grabbing = false;
            });
        }
    }

    Timer {
        id: flushTimer
        interval: 300      // lets the last grab come in
        onTriggered: cap.flush()
    }

    Timer {
        id: timer
        repeat: false
        onTriggered: cap.current.run(function () { cap.advance(); })
    }
}
