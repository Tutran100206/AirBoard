# Phase 4 Qt whiteboard

Open the default desktop window from the workspace:

```powershell
.\.venv\Scripts\python.exe -m airboard --workspace E:\AirBoard
```

The whiteboard opens immediately with the camera off. Left-click for a dot and
left-drag to draw. The toolbar selects pen, eraser, one of four ink colors, and
pen width or eraser diameter. Erasing removes whole intersecting strokes. Release,
leaving the page, or losing focus commits the accepted part of the interaction.
The next stroke starts with a new pointer press. Escape cancels a draft.

| Shortcut | Action |
| --- | --- |
| P / E | Select pen or eraser |
| Ctrl+Z | Undo the last edit |
| Ctrl+Y / Ctrl+Shift+Z | Redo the last undone edit |
| Ctrl+Shift+Delete | Open the clear confirmation |
| Esc | Cancel an active stroke or stop the camera if no stroke is active |
| Tab / Shift+Tab | Move focus between controls and the canvas |
| Arrow keys | Move within the pen/eraser or color button groups |

Clear is undoable. Closing a changed in-memory board asks before discarding it.
Settings stores the selected light or dark appearance through the existing local
settings file. Changing the theme keeps page background and ink colors intact.
Project save/open is scheduled for Phase 6.

## Optional camera preview

Open **Camera preview**, choose a device index and mirror mode, then press **Start
camera**. Follow the [model setup instructions](VISION.md) if the model is missing.
Hiding the preview or the camera panel keeps tracking active. **Stop**, window
focus loss, and opening a modal dialog stop the current camera session. The panel
and status bar report camera state and recoverable errors. Mouse drawing and
keyboard commands continue to work if the camera or model is unavailable.

Phase 4 displays camera frames and gesture status. Phase 5 will route gesture
intents to the drawing engine. `--vision` opens standalone diagnostics, and
`--foundation` opens the earlier preferences shell for troubleshooting.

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
