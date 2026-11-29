# Phase 3 drawing engine

The drawing engine runs without Qt, a camera, or the tracking SDK. The default
[Qt whiteboard](WHITEBOARD.md) calls it for mouse and keyboard workflows. Phase 5
supplies hand input on the feature branch via the same drawing session.

## Use cases

```python
from airboard.application.drawing import DrawingSession
from airboard.domain.canvas import CanvasDocument, InkStyle
from airboard.domain.commands import CommandManager
from airboard.domain.geometry import Point

drawing = DrawingSession(CommandManager(CanvasDocument.blank(800, 600)))
blue = InkStyle((48, 105, 215, 255), width=6)
epoch = drawing.begin_pen(Point(30, 40), blue)
drawing.update(epoch, Point(75, 85))
drawing.finish(epoch)
snapshot = drawing.document  # immutable page with one ordered stroke
drawing.undo()
drawing.redo()
assert drawing.document == snapshot
```

Each document and page has a UUID. A stroke has a stable UUID, immutable RGBA/width
style, and an ordered tuple of document points. `DrawingSession.preview` exposes
only the uncommitted pen samples or the IDs hidden during an eraser drag. A single
sample is a dot. Repeated consecutive samples are coalesced. A style is captured at
the start of a stroke and stays with that stroke across Undo/Redo and theme changes.

Begin returns an epoch for subsequent `update`, `finish` and `cancel` calls. Call
`finish` on release or observed input loss to commit the last accepted samples.
Call `cancel` to discard the current draft. A point outside the page ends the
interaction at the last accepted sample. Updates to a retired epoch have no effect.
An active draft must end before starting another tool or issuing Undo/Redo/Clear.

`begin_eraser(point, radius)` tests the initial disc. Each move tests the entire
segment between samples, including stroke width, endpoint caps and tangent contact.
Hits accumulate in the preview and are removed together at `finish`. Undo puts the
same immutable objects back at their exact paint indices. A miss creates no history.

`request_clear` returns a one-time confirmation for the current revision and stroke
count. Apply that request with `confirm_clear` only after confirmation, or call
`cancel_clear` on dismissal. An intervening interaction or history action retires the
request. Clear removes the current page's ink and remains undoable. The UI dialog
will be supplied by the presentation layer.

## Bounds and history

- One page with dimensions in [1, 32,768] document units. The model supports up to
  50,000 strokes, 350,000 total samples and 20,000 samples per stroke. Ink width
  and eraser radius are positive and limited to 512 document units.
- At the sample limit, the current accepted stroke commits and the caller gets a
  `DrawingLimitError`. A full page rejects a new pen action before creating a draft.
- Both history directions share a default budget of 200 edits or 64 MiB of estimated
  payload. New edits invalidate redo and the oldest complete transactions are evicted.
  The default page limits keep a full clear within the default history budget.
  An edit too large for a custom budget is rejected without changing the document.
- `history` reports the revision, dirty state, counts, estimated payload and whether
  eviction occurred. Undo/Redo use their original revision tokens and a new edit
  receives a fresh token. `mark_saved` records a current revision. File writes and
  asynchronous save coordination will arrive with persistence.
- Eraser hit testing precomputes the sweep bounds, prunes strokes by their cached
  bounds, then checks precise distances. It still scans the page's stroke list per
  sample. See [performance evidence](PERFORMANCE.md) for the measured workload.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_drawing.py tests/integration/test_vision_drawing_contract.py -q
.\.venv\Scripts\python.exe -m benchmarks.drawing_baseline
```

The synthetic integration test drives Phase 2 observations into the drawing API
through a test adapter. It verifies distinct strokes on loss/reacquisition, including
stale epoch rejection. See [progress](PROGRESS.md) for actual regression and delivery
evidence. The [whiteboard guide](WHITEBOARD.md) covers Phase 4 painting checks.
Live gesture input, webcam acceptance and project serialization have later gates.
