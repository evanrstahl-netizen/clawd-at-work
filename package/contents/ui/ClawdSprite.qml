// One Clawd, drawn from sprite.mjs's cells as filled squares on a Canvas.
//
// `px` is the size of one sprite pixel in logical pixels and stays a whole number, so the 24x16 grid is
// 24*px by 16*px. `scarf` is the account colour ("" draws no scarf, as the panel icon does).
//
// Animation:
//  - working, briefing and waiting are driven by a 160 ms timer for as long as `running` is true;
//  - every other pose animates only after it changes: t restarts at 1 and 24 ticks play, then the timer stops
//    and the settled frame (sprite.mjs's still mode) is drawn;
//  - `ready` also blinks for 2 ticks every 5 s;
//  - when `running` is false (popup closed, quiet mode) no timer runs and the settled frame is drawn. A pose
//    that changed while not running plays its 24 ticks when `running` turns true.
import QtQuick
import "../code/sprite.mjs" as SpriteLogic
import "../code/theme.mjs" as Theme

Canvas {
    id: root

    property string pose: "ready"
    property int px: 2
    property string scarf: ""
    property bool running: false

    readonly property color bodyColor: Theme.colors.clawd
    readonly property color eyeColor: "#141413"
    readonly property int settleTicks: 24
    readonly property int blinkTicks: 2

    // The tick counter frame() is called with, and whether a one-off animation is under way.
    property int t: 1
    property int ticksLeft: 0
    property bool pendingPlay: true
    readonly property bool covered: SpriteLogic.needsTimer(pose)
    readonly property bool animating: running && (covered || ticksLeft > 0)

    width: 24 * px
    height: 16 * px
    smooth: false
    antialiasing: false
    renderTarget: Canvas.Image

    function play() {
        // A pose change (or the first sight of a pose): the timed poses just run; the others get 24 ticks.
        // `covered` is not used here: inside onPoseChanged its binding may still hold the previous pose's value.
        const timed = SpriteLogic.needsTimer(pose);
        t = 1;
        ticksLeft = (running && !timed) ? settleTicks : 0;
        pendingPlay = !running && !timed;
    }

    function blink() {
        // Two ticks of shut eyes: t = 0 and 1 are shut in the reference, 2 is open again.
        t = 0;
        ticksLeft = blinkTicks;
    }

    onPoseChanged: {
        play();
        requestPaint();
    }
    onRunningChanged: {
        if (running) {
            if (pendingPlay && !SpriteLogic.needsTimer(pose)) play();
        } else {
            ticksLeft = 0;
        }
    }
    Component.onCompleted: {
        play();
        requestPaint();
    }

    Timer {
        interval: 160
        repeat: true
        running: root.animating
        onTriggered: {
            root.t += 1;
            if (root.ticksLeft > 0) root.ticksLeft -= 1;
        }
    }

    Timer {
        interval: 5000
        repeat: true
        running: root.running && root.pose === "ready"
        onTriggered: root.blink()
    }

    onTChanged: requestPaint()
    onAnimatingChanged: requestPaint()
    onPxChanged: requestPaint()
    onScarfChanged: requestPaint()

    onPaint: {
        const ctx = getContext("2d");
        ctx.clearRect(0, 0, width, height);
        const f = SpriteLogic.frame(pose, t, !animating);
        const n = px;
        function fill(cells, color) {
            ctx.fillStyle = color;
            for (let i = 0; i < cells.length; i++) ctx.fillRect(cells[i][0] * n, cells[i][1] * n, n, n);
        }
        fill(f.accent, f.accentColor);
        fill(f.body, bodyColor);
        if (scarf) fill(f.scarfRow, scarf);
        fill(f.eye, eyeColor);
    }
}
