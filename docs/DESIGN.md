# UI and data design

Status: target whiteboard specification from Phase 0. The Foundation shell saves
light/dark preferences. [Phase 2 diagnostics](VISION.md) exposes camera controls,
preview, configured calibration and gesture states in a separate window. Canvas,
drawing controls, interactive calibration and project persistence are planned for
later phases. The [Phase 3 engine](DRAWING.md) implements vector ink and commands.

## Main window

```text
+-----------------------------------------------------------------------+
| AirBoard  | Document name / unsaved indicator | Settings | Light / Dark |
|-----------------------------------------------------------------------|
| Tracking: paused / ready / drawing       Camera and performance status |
|                                                                       |
|                  Large aspect-fitted canvas                            |
|                                                     +---------------+ |
|                                                     | Camera preview| |
|                                                     | Hide / Stop   | |
|                                                     +---------------+ |
|       [Pen] [Eraser] [Colors] [Width] [Undo] [Redo] [Clear]              |
|-----------------------------------------------------------------------|
| Keyboard hints and errors                   Page controls (Phase 6)   |
+-----------------------------------------------------------------------+
```

Use Qt Widgets with custom QPainter canvas, style tokens and standard accessible
controls. Floating toolbar has a solid readable background and must not obscure
active hit regions without input interception. No QtWebEngine or embedded web UI.
Minimum primary target 48 x 48 device-independent pixels, explicit focus order,
text/tooltips/accessibility names, visible keyboard focus, and icons plus labels.
Test Windows scaling at 100%, 150%, and 200%. Target normal text contrast >=4.5:1;
validate palette rather than claiming contrast before a rendered UI exists.

Light theme: neutral light canvas/surface with dark text; dark theme reverses
surfaces while preserving chosen ink colors. Theme must not silently recolor saved
objects. Page background is document data; UI theme is a preference. Avoid animated
effects that compete with the pointer or add repaint cost.

Cursor feedback combines shape and label: ring = hover, filled tip = drawing,
radius ring = erasing, pause badge = paused, amber outline/text = acquiring/lost.
Never rely only on red/green. Temporary open-palm erasing restores selected tool
only after neutral rearm. Gesture feedback shows the accepted state and pending
activation progress, not every noisy raw classification.

## Onboarding and settings

Camera starts only on explicit Start Camera. A compact guide explains point,
pinch/release, two-finger navigation, palm erase, and fist pause. Camera-off drawing
is available immediately. Preview can hide without stopping inference; Stop Camera
is a separate clearly labeled action. Show selected device, current resolution,
capture/inference FPS, status and recoverable errors; never show invented FPS.

Settings include device selector, mirror, hand preference, capture size/FPS,
calibrated active rectangle, preview visibility, smoothing sensitivity, gesture
thresholds, theme and performance panel. Validate dependent thresholds (pinch
enter < leave), numeric ranges, and ROI bounds. Applying tracking changes retires
the active generation and resets the pipeline. Persistence is versioned settings
JSON; malformed values produce a clear fallback notice and preserve the bad file
for explicit user inspection, never silent destructive replacement.

During development, settings live in ignored `local-data/settings.json`, model
assets under `assets/models/`, and rotating logs under ignored `logs/`, all within
`E:\AirBoard`. Do not use a user's home directory for project-generated data.

Calibration uses a mouse-adjustable preview rectangle with a visible mapped
cursor and Reset action. It does not claim camera intrinsics or 3D reconstruction.
During calibration the drawing canvas is paused. Store calibration by device,
resolution and mirror configuration; invalidate mismatches.

## Keyboard and mouse parity

| Action | Input | Availability |
| --- | --- | --- |
| Draw / select a control | Left drag / click | MVP |
| Pen / eraser | P / E (outside text fields) | MVP |
| Undo / redo | Ctrl+Z / Ctrl+Y or Ctrl+Shift+Z | MVP |
| Clear | Ctrl+Shift+Delete -> confirm | MVP |
| Pause/resume gesture input | Space (outside editable fields) | MVP |
| Cancel draft / dismiss dialog | Escape | MVP |
| Exit application | Alt+F4, dirty prompt as applicable | MVP |
| Save / open | Ctrl+S / Ctrl+O | Phase 6 |
| Zoom / pan | Ctrl+wheel / middle drag | Phase 6 |
| Exit overlay | Escape when focused; Ctrl+Alt+Shift+Q globally; visible Exit | Phase 6 |

Mouse-down pauses gesture mutation and ends an existing gesture transaction.
Keyboard shortcuts are scoped to the focused context. Resuming gestures requires
fresh neutral. No simultaneous competing pen streams. Global shortcuts are only
registered for overlay and unregistered on exit; if registration fails, do not
enable overlay. Click-through overlay mode must retain the emergency shortcut.

## Canvas model and commands

Document -> ordered pages -> ordered drawable objects. Each object has stable
ID, kind, style, and document-space geometry. Strokes hold point samples; shapes
hold endpoints/bounds and a transform. Use finite floats, RGBA color values, width
in document units, and positive dimensions. No QWidget/QColor/NumPy objects in
the domain. Rendering scales points through a view transform without modifying
their geometry.

Draft strokes live outside committed history. Begin/update/end creates a single
AddObject command; a dot is a legitimate mark. Eraser hit-tests segment distance
including stroke width, removes complete intersecting objects, and groups one
drag into a single undo transaction. Store removed objects with their original
page/index for exact restoration. Clear stores only the affected page contents.

CommandManager supports Add/Remove/Clear on one page. Transform/Page commands
follow in Phase 6.
Commands carry before/after data only where necessary, avoid copying the entire
document per point, clear redo after new edits, and track a saved-revision token
independently from stack length. Initial configurable history limits: 200
transactions or 64 MiB estimated payload, whichever occurs first. It evicts complete
oldest transactions and exposes limited-history status for the UI. See the
[headless benchmark](PERFORMANCE.md#phase-3-drawing-baseline) for observed costs.

Selection uses reverse paint order and zoom-adjusted hit tolerance. Move/resize
previews do not create commands until release; cancel restores the original.
Cursor-anchored zoom clamps to 0.1x-8x initially. Page switch ends active input;
undo navigates to the affected page if necessary. Deleting the last page is rejected.

## Persistence and export (Phase 6)

`.airboard` is UTF-8 JSON, never pickle. Top-level fields: `schema_version`,
`document_id`, `active_page_id`, `pages`. Each page stores ID, name, dimensions,
background and ordered objects. Store recognized shape kind and geometry, not
executable commands or arbitrary Python classes. Keep transient camera status,
history and raw hand traces out of the file. Unknown future versions are rejected
with a helpful message; version migrations are explicit and tested.

Validate file size before reading and enforce counts/depth/finite coordinates
before constructing a candidate document. Replace current state only after full
validation. Write same-directory temporary file, flush/fsync, then atomic replace;
cleanup only the owned temporary file. Report permission/disk failures and preserve
the existing target. Save completion clears dirty state only if the saved revision
still matches the current model (edits can continue while save runs).

Export a selected page snapshot with configured scale/background, excluding UI,
preview and cursor. PNG preserves chosen alpha; JPEG composites an explicit opaque
background. Reject excessive dimensions/memory budgets before allocating buffers.
Confirm target overwrite. Export does not mark an unsaved project as saved.

## Overlay and advanced feature boundaries

Overlay annotates a transparent window over PowerPoint/PDF/browser/desktop; it
does not modify those applications' files. Do not hook or synthesize ordinary
global input. Provide draw/click-through modes, emergency exit, visible control,
multi-monitor/DPI handling, and restoration of normal window state. Loss of hand
pauses ink but must not trap system input. Hardware/manual acceptance is mandatory
before enabling this feature by default. Shape recognition/correction is reversible;
handwriting OCR remains a feasibility decision.
