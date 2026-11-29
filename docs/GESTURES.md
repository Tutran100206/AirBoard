# Gesture design and state machine

Geometry, mapping, smoothing and the temporal FSM drive the Phase 5 Qt board.
Thresholds are configurable starting values. Physical webcam calibration and
acceptance remain open.

## Geometry and conflict resolution

The Qt board uses thumb-index contact and the index fingertip position. The
middle, ring and little fingers can stay relaxed or open. Index length calibrates
the three-dimensional contact distance. The wrist anchors hand identity.
Foreshortening or curling the index leaves the board pointer active when its
tip is usable. Tucked contact is rejected as a pinch and a damaged joint cannot
qualify a pinch or its release. The standalone diagnostics keep the full pose
classifier described below.

Inference uses unmirrored camera pixels. Joint articulation uses the SDK's metric
landmarks when provided. Image-space X/depth are scaled by width and Y by height.
Pinch contact uses that image-space 3D distance from thumb tip 4 to index tip 8.
Normalize by the greater of palm span (5–17) and wrist-to-middle-knuckle length
(0–9) to handle palm foreshortening. Require a usable image-space palm size.
Finger extension uses joint angles and relative tip-to-wrist reach.
[MediaPipe Hand Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Python)

| Pose | Eligibility | Action/context |
| --- | --- | --- |
| Index pointing | Index extended; middle/ring/pinky folded; pinch open | Report open pointer in standalone diagnostics |
| Pinch | Ratio reaches the entry threshold; index reaches beyond its knuckle; either the index bends or at least one other finger is partially closed | Report held pinch in standalone diagnostics |
| Two fingers | Index + middle extended; ring/pinky folded; pinch open | Report two fingers in standalone diagnostics |
| Open palm | Four fingers open with sufficient reach, including relaxed bends; thumb separated | Report palm eraser intent in standalone diagnostics |
| Fist | Four fingers folded, including index; no valid pinch geometry | Pause interactions; visible paused status |
| Unknown/ambiguous | Contradictory, invalid, or insufficient geometry | Suppress edits. A continuously tracked hand can pass briefly through an ambiguous pose. |

Priority: invalid/stale/lost -> external pause/focus/dialog lock -> fist -> valid
pinch -> open palm -> two fingers -> index -> unknown. Fist and pinch must first
be disambiguated by index geometry; thumb/index proximity alone never decides.
An existing pinch remains active within its hysteresis band unless a safety
condition or incompatible geometry is observed. Palm cannot override an active
pinch in one frame. Tool changes require an ended interaction and neutral rearm.

One hand controls the MVP. Select the configured preferred hand (auto/right/left)
using stable handedness plus wrist proximity to the previous observation; a label
alone is not a persistent identity. Lock during interaction. Ambiguous crossing,
large discontinuity, or loss ends the interaction; never hand control to the other
hand mid-stroke. Initial selection waits when multiple eligible hands are present.
The board allows up to 1.5 times the wrist-movement limit, capped at 0.40 of the
longest image dimension for the extra allowance, only for consecutive single-hand
observations with confident, matching handedness. Preview identifies the active
hand separately from other detections.

## Initial configuration and units

| Parameter | Initial design value | Meaning |
| --- | --- | --- |
| SDK detection/presence/tracking thresholds | 0.6 each | Adapter configuration; not returned landmark confidence |
| Handedness score for preference assignment | 0.7 | Below this, retain continuity or defer selection |
| Pinch enter / leave ratio | <=0.25 / >=0.40 | Index-normalized hysteresis on the board and palm-normalized in diagnostics |
| Pinch entry | >=3 consecutive samples AND >=60 ms | Fresh valid observations, same hand |
| Pinch release | >=3 consecutive samples AND >=60 ms | Fresh open pointer pose on the same hand |
| Double pinch | Second onset within 450 ms of the first confirmed release | Both pinches need a debounced entry and release |
| Diagnostic palm entry | >=3 samples AND >=180 ms | Used for worker diagnostics |
| Fist pause entry | >=3 samples AND >=100 ms | Immediately stop ink on incompatible pose while pause settles |
| Neutral/reacquisition gate | >=3 samples AND >=120 ms | Pinch open, pointer/navigation pose |
| Brief pen recovery | <=1,000 ms from the first missing-hand observation | Includes an exclusive confident wrist match and the neutral gate |
| Tracked pose transition | <=200 ms | Candidate dwell restarts after ambiguity. No board points are applied during this transition. |
| Discrete-action cooldown | >=300 ms plus neutral rearm | Held gesture never repeats |
| Stale observation watchdog | 150 ms | First UI tick after timeout ends the operation |
| One Euro min cutoff / beta / derivative cutoff | 2.0 Hz / 60.0 / 5.0 Hz | A shared axis cutoff adapts to speed in normalized active-region coordinates |

Elapsed time and a minimum observation count are both required; frame count alone
changes behavior with FPS. Missing/out-of-order samples reset candidate stability.
The board pauses updates on a possible pinch and commits the draft only when
the pinch is confirmed. If a candidate fails, the same pointing stroke continues.
An open pointer stays open in the hysteresis band; a confirmed pinch has to cross
the release threshold. Safety exits take effect immediately.

## Worker state machine

```mermaid
stateDiagram-v2
    [*] --> Disabled
    Disabled --> Acquiring: camera enabled
    Acquiring --> Hover: stable neutral hand
    Hover --> Transition: tracked ambiguous pose
    PinchPending --> Transition: tracked ambiguous pose
    PalmPending --> Transition: tracked ambiguous pose
    Transition --> Hover: neutral pose returns
    Transition --> PinchPending: fresh pinch candidate
    Transition --> PalmPending: fresh palm candidate
    Transition --> Rearming: timeout or target exit
    Hover --> PinchPending: valid pinch candidate
    PinchPending --> Drawing: entry gate / canvas pen
    PinchPending --> Erasing: entry gate / canvas eraser
    PinchPending --> UiLatched: entry gate / enabled control
    PinchPending --> Rearming: released or incompatible
    Hover --> PalmPending: open palm candidate
    PalmPending --> Erasing: entry gate / canvas target
    PalmPending --> Rearming: candidate changed
    Drawing --> Releasing: tracked pinch opens
    Drawing --> Rearming: incompatible pose or target exit
    Releasing --> Hover: stable open fingers
    Releasing --> Rearming: timeout or incompatible pose
    Releasing --> Lost: hand absent / stale / camera error
    Hover --> Outside: tracked index leaves camera ROI
    Outside --> Hover: same hand returns with open index
    Outside --> Recovering: trusted hand briefly absent
    Erasing --> Rearming: activating pose released / target exit
    UiLatched --> Rearming: release
    Rearming --> Hover: stable neutral and cooldown elapsed
    Hover --> Paused: stable fist or explicit pause
    Paused --> Rearming: neutral hand / explicit resume
    Drawing --> Lost: hand absent / stale / camera error
    Erasing --> Lost: hand absent / stale / camera error
    Hover --> Recovering: trusted hand briefly absent
    Recovering --> Hover: matched hand with a fresh stable open index
    Recovering --> Lost: expiry, untrusted hand or invalid observation
    Hover --> Lost: untrusted hand / stale / camera error
    Lost --> Acquiring: fresh observations
    Acquiring --> Disabled: camera stopped
```

Global guards apply from every state even where diagram arrows are omitted:
camera stop -> Disabled; invalid/lost/overflow -> Lost; external pause/dialog/focus
lock -> Paused. They end any active transaction exactly once, reset the filter,
invalidate its interaction ID, and clear candidates. Escape cancels drafts.

Returning with fingers already pinched never starts a stroke. After startup,
camera/mirror/ROI changes, dialog closure, hand switches and mouse/gesture
source changes, the board requires stable neutral and a fresh pinch.

Record the pause reason. A fist-induced pause can leave after stable neutral;
an explicit keyboard/button pause requires explicit resume. Focus/dialog locks
must be removed by the UI before neutral can rearm. The diagram's resume edge
does not allow a hand pose to override an explicit or external pause.

## UI target routing and destructive actions

Phase 5 adds a GUI-owner consumer of validated worker packets. It splits the
normalized ROI into canvas (upper 82%), a noninteractive gap, and toolbar (lower
14%). The toolbar region uses the visible/enabled Qt tool button bounds and a
stable target over the pinch entry interval. The standalone diagnostics window
continues to show worker intents such as `drawing` for a held pinch and `erasing`
for a palm. The Qt board follows the open index regardless of the other fingers.
Pan and zoom remain in Phase 6.

On the canvas, single and double pinches are interpreted by a separate mode FSM.
The first completed pinch opens the 450 ms window. If the next valid pinch starts
in that window, the mode waits for its release and toggles erasing. Otherwise,
the next fresh open sample at or after the deadline toggles drawing. A single
pinch while the eraser is selected leaves that mode in place. Nothing is applied
while either sequence is pending. Only the open index follows the selected mode.
Focus changes, camera faults and lost tracking outside the recovery window
retire the mode and any pending pinch.
Leaving the paper or calibrated region with the same tracked hand commits the
current draft and preserves the already selected mode. A fresh open index starts
a separate draft on return. Toolbar targets cannot activate while the
mode is suspended outside the paper. Completing a double pinch in erase mode
returns to hover.

Commit the accepted draft and clear the pointer and filter on the first
missing-hand frame. Do the same if the sole, confidently matched wrist jumps
beyond the fast-motion limit. A rejected jump contributes no ink. If the pen mode
was already selected, `recovering` can preserve it for one second while fresh
camera frames continue. The worker checks a single confident hand with matching
handedness and a wrist position within the ordinary continuity limit. Recovery
requires a fresh stable open index. The board then starts a new undoable stroke
if that index is over the paper. Eraser mode, pending gesture commands, expired
recovery, focus loss and input changes require normal activation.

Hand pen strokes round the previous join as each new accepted sample arrives.
The newest point stays at the tip. Straight runs and reversals keep their sampled
geometry. Smoothing operates within one draft, preserving the separation at
page exit and tracking loss.

- Hit-test visible enabled controls before canvas. On target boundary crossing,
  finish current drawing/erasing and require release before another action.
- Pinch on a control emits one activation ID; UiLatched suppresses repeats until
  release/rearm. Disabled/hidden controls cannot be targeted.
- Clear opens and confirms via mouse or keyboard. Opening it ends the active
  hand edit and blocks hand input to the board and dialog. Clear is undoable.
  Closing the dialog, even by cancel, requires fresh neutral rearm.
- MVP uses explicit toolbar Undo/Redo and keyboard shortcuts; it does not invent
  extra hand poses for these commands. Configurable mappings arrive in Phase 6;
  conflicting or destructive direct mappings must be rejected or confirmation-gated.

## Mapping, smoothing and recovery

Mirror only once in the logical camera-to-preview/canvas map. Calibrate a validated
rectangle in normalized camera space; minimum width/height 0.1. Map inside it to
the aspect-fitted canvas viewport, then invert pan/zoom for document coordinates.
Letterbox regions and out-of-ROI points cannot mutate content; leaving ends ink.

Filter position after calibration in normalized units and before view transforms.
One Euro adapts its cutoff to the 2D speed estimated over two sample intervals.
The speed floor of 0.025 ROI units/s limits the influence of stationary noise.
For a measured step of at least 0.035 ROI units, a fraction of the instantaneous
speed raises the cutoff even when the signed velocity cancels at a sharp turn.
The board filters open pointer observations; pending pinch positions are excluded
from the stroke and the drawing cursor. Use actual monotonic `dt`,
reject nonpositive `dt`, and reset after long gaps, hand switches, calibration/
mirror changes, or tracking loss. Never smooth/interpolate across an interaction
boundary or fabricate points for skipped frames. Keep raw and filtered diagnostic
timings distinct; no raw image logging.

## Required evidence before acceptance

Timestamped synthetic sequences cover 15/30/60 FPS, boundary jitter, oblique fists,
foreshortened index motion, sharp reversals, rapid open/close, held controls, one missing
frame, stalled worker, event overflow, identity crossing, reacquisition while
pinched, and resolution/mirror changes. Assertions check command count, state,
interaction IDs and exact stroke separation. Manual tests additionally cover
left/right hands, varying skin tones, backgrounds, lighting, reach and fatigue.

Sources: [Hand Landmarker API](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Python)
for SDK modes/thresholds/output, and [One Euro authors](https://gery.casiez.net/1euro/)
for adaptive smoothing. All AirBoard gesture thresholds and state choices above
are project design decisions rather than values guaranteed by these sources.
