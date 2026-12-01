# AirBoard Qt whiteboard

Open the default desktop window from the workspace:

```powershell
.\.venv\Scripts\python.exe -m airboard --workspace E:\AirBoard
```

The whiteboard opens immediately with the camera off. Left-click for a dot and
left-drag to draw. The floating dock below the page groups pen, eraser and object
selection, followed by four ink colors, width, Undo, Redo and Clear. Hover over a
tool for its name and shortcut. Erasing removes whole intersecting strokes. Release,
leaving the page, or losing focus commits the accepted part of the interaction.
The next stroke starts with a new pointer press. Escape cancels a draft.

| Shortcut | Action |
| --- | --- |
| P / E | Select pen or eraser |
| Ctrl+Z | Undo the last edit |
| Ctrl+Y / Ctrl+Shift+Z | Redo the last undone edit |
| Ctrl+Shift+Delete | Open the clear confirmation |
| Space on canvas | Pause or resume hand input |
| Esc | Cancel an active stroke or stop the camera if no stroke is active |
| Tab / Shift+Tab | Move focus between controls and the canvas |
| Arrow keys | Move within the pen/eraser or color button groups |

Click **Clear** or press **Ctrl+Shift+Delete**, then select **Yes** with the mouse
or keyboard to erase the whole board. **Cancel** preserves the board, and
**Ctrl+Z** restores the cleared strokes. Closing a changed in-memory board asks
before discarding it.
Settings stores the selected light or dark appearance through the existing local
settings file. Changing the theme keeps page background and ink colors intact.

The **File** menu offers **New** (Ctrl+N), **Open** (Ctrl+O), **Save** (Ctrl+S),
**Save As** (Ctrl+Shift+S) and **Export image** (Ctrl+Shift+E). Projects use the
`.airboard` extension. A new, opened or closed board prompts before discarding
unsaved work. Save As and export ask before replacing an existing file.
Export uses the active page, a 1x to 4x scale and optional page background.
PNG supports transparency. JPEG uses white beneath transparent areas.

Use the page selector in the footer to switch pages. The **Page** menu adds, renames, moves or
deletes the active page. A deletion needs confirmation, and Undo restores its
contents and page context. Use **Ctrl+wheel** to zoom around the pointer.
Middle-drag pans the page. The footer has zoom out, the current percentage and
zoom in. Click the percentage or press **Ctrl+0** to fit the page. The camera
pointer targets the visible page at the current zoom. The dotted surround is a
workspace aid, while file exports render the active page.

In **Tools**, choose **Line** (L), **Rectangle** (R), **Ellipse** (O) or
**Arrow** (A) and drag on the page. Choose **Select** (V), then drag an outline
to move it or drag its bottom-right handle to resize it. **Delete** removes the
selection. To clean up freehand ink, select a stroke and choose **Suggest shape**
(Ctrl+Shift+R). Confirm the preview to replace it, or cancel to keep the stroke.
Undo restores the original object after a replacement, transform or deletion.

Choose **View → Full screen presentation** (F11) to present the board. The
toolbar and current page remain available. Press **Esc** or click **Exit
presentation** to restore the previous normal or maximized window.

## Optional camera preview

Open **Camera preview**, choose a device index and mirror mode, then press **Start
camera**. Follow the [model setup instructions](VISION.md) if the model is missing.
Hiding the preview or the camera panel keeps tracking active. **Stop**, external
focus loss, settings and dirty-close dialogs retire the camera session. The panel
and status bar report camera state and recoverable errors. Mouse and keyboard
remain available if the camera fails.

## Hand drawing

Point the index finger and relax the thumb until **Hand ready**. The middle, ring
and little fingers can stay in a comfortable position. Keep your hand within the
canvas region for both the closed and open parts of each pinch.

- Pinch thumb to index once and release. Keep the index extended until
  **Hand drawing** appears, then move it to draw. Pinch again to stop the stroke.
- Pinch and release twice in quick succession to switch to **Hand erasing**.
  Move the open index over the ink. Repeat the double pinch to exit erasing.
  A single pinch in eraser mode leaves the eraser selected.
- Between the two pinches, open the fingers briefly so their release is visible
  to the camera. The second pinch must begin within 450 ms of the first confirmed
  release. The same window distinguishes a single pinch from a double.

Changing direction or rotating the hand keeps the mode active while the same
hand and index position are tracked. If the pointer crosses the edge, the current
stroke ends at the last valid point. Move the open index back onto the board to
start a separate stroke without another pinch. **Return to canvas** appears
while the mode waits.
Brief tracking loss ends the stroke and shows **Waiting for hand**. When the
same hand returns with a stable open index over the paper within one second,
the pen starts a new stroke automatically. The previous stroke can be undone
separately. A long loss or another hand clears the mode. Erasing needs a new
double pinch after loss. **Pause gestures** holds the gate closed until explicit
resume. Pressing the mouse ends the hand draft before the mouse starts its own.

Within the amber preview rectangle, the upper 82% maps to the canvas and the
lower 14% maps horizontally to toolbar buttons. The strip between the two regions
accepts no input. Point to highlight an enabled gesture control and pinch once to
activate it. Use the double pinch on the canvas to erase individual strokes.
Clear is a mouse or keyboard command. While its confirmation is open, hand input
is paused and the preview can continue. Point with an open index to rearm after
closing the dialog.

`Settings` can swap the one- and two-pinch canvas actions. **Reset gesture
defaults** restores one pinch for drawing, two for erasing and disables two-hand
navigation. Save applies the settings after ending the current interaction.
Open camera controls and start the preview again after changing these options.

With **Two-hand zoom and pan** enabled, hold two separated, open thumb-index
pairs until **Pinch both hands** appears. Pinch both hands and hold while moving
their midpoint to pan or changing the distance between them to zoom. Release
either hand to stop. A missed or ambiguous hand ends the transform, and both
hands must open to rearm. The gesture changes the view and preserves page ink.

`--vision` opens standalone diagnostics, and `--foundation` opens preferences.
See [MVP acceptance](MVP_ACCEPTANCE.md) for verified behavior and open manual gates.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest tests/e2e/test_whiteboard.py -q
.\.venv\Scripts\python.exe -m benchmarks.whiteboard_baseline
```

Tests cover real Qt mouse and shortcut dispatch, clear/close confirmations,
appearance persistence, focus/letterbox boundaries, rendered pixels and z-order,
camera faults and responsive worker shutdown. CI uses the offscreen Qt platform.
Local Windows checks also ran at effective device pixel ratios 1, 1.5 and 2 with
`QT_QPA_PLATFORM=windows`, `QT_ENABLE_HIGHDPI_SCALING=0` and `QT_SCALE_FACTOR`
set for each isolated run. Target dimensions, accessible names, keyboard focus
and palette contrast are checked separately from broader screen reader acceptance.

See [performance evidence](PERFORMANCE.md#phase-4-qt-rendering-baseline) for test
workloads and implementation limitations. Live webcam, multi-monitor transitions,
physical display latency and a standalone Windows EXE remain later checks.
