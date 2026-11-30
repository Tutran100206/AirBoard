# Changelog

## Unreleased

### Windows package — Phase 8

- Build a portable Windows x64 candidate containing `AirBoard.exe`, its native
  dependencies, the verified offline hand model, and package checksums.
- Store packaged settings and logs under per-user Windows Local AppData.
- Verify the frozen Qt startup, multi-page save/open, PNG/JPEG export, and
  spawned MediaPipe CPU worker in the packaging pipeline.
- Limit the package to required native plugins, keep LGPL libraries replaceable,
  and record the remaining redistribution requirements.

### Quality and performance — Phase 7

- Keep direct high-zoom rendering inside the canvas stage and cull offscreen
  outlines. Record regression, 60-minute stress, latency and SDK privacy evidence.
- Record the deferred physical latency, live webcam cases and desktop overlay
  in the Phase 7 closure decision.

### Advanced whiteboard — Phase 6

- Add multi-page projects, PNG/JPEG export, zoom/pan, vector objects and
  reversible shape suggestions.
- Add configurable pinch actions, two-hand viewport control and full-screen
  presentation with keyboard and on-screen exit.

### Integration and offline MVP — Phase 5

- Route local hand packets to single-pinch drawing, double-pinch erasing and one-shot Qt tool
  activation, with a guarded Clear dialog and immediate mouse priority.
- Clear focus, mouse, layout and camera boundaries and require fresh neutral
  observations. Expose paused/rearm status and capture-to-canvas paint timings.
- Record live webcam/SDK and generated Qt replay measurements. The operator
  accepted webcam drawing, erasing and offline use.

### Added — 2026-11-29, Phase 4

- Default Qt whiteboard with a vector canvas, pen/eraser, palette, size controls,
  keyboard commands, confirmed clear and a dirty-close prompt.
- Persisted light/dark appearance and an optional in-memory camera panel that
  leaves mouse and keyboard input available during camera failures.
- Pixel regression checks, Windows DPI/accessibility checks, and measured local
  raster updates for dense generated pages.

### Added — 2026-11-29, Phase 3

- Immutable vector document and page model with stable IDs, freehand strokes,
  dots, RGBA styles and document-unit widths.
- Transactional pen and swept whole-stroke eraser, cancel, and one-time clear
  confirmations. Undo/Redo restore exact paint order and revision state.
- Bounded history and sample limits, synthetic vision-to-drawing contract tests,
  and a headless benchmark with a 5,000-stroke page.

### Added — 2026-11-29, Phase 2

- Local verified MediaPipe Hand Landmarker and OpenCV DirectShow capture in a
  separate Windows process, with bounded frame, interaction and preview channels.
- Aspect-aware gesture recognition, single-hand continuity, ROI/mirror mapping,
  One Euro filtering, timed gesture entry, immediate exits and neutral rearm.
- Vision diagnostics with explicit camera controls, in-memory preview, FPS and
  latency summaries, watchdog and asynchronous restart/shutdown.
- Hardware independent regression tests, local CPU VIDEO smoke, and measured
  synthetic and blank-frame baselines. Webcam acceptance remains a later gate.

### Added — 2026-11-29, Phase 1

- Layered Python package and executable foundation window with persistent light/dark appearance.
- Strict immutable settings, bounded JSON loading, corrupt-file preservation,
  optimistic revision checks and atomic saves with fault-injection tests.
- Bounded structured logging, safe workspace paths and deterministic lifecycle cleanup.
- Hash-pinned runtime/dev/bootstrap dependencies, setup and fresh-wheel validation scripts.
- Unit, integration and Qt E2E tests, separate coverage gates, Ruff, strict Mypy,
  import-boundary enforcement and Windows push/PR CI.

This is a foundation milestone, not the camera/drawing MVP or a standalone EXE.

### Added — 2026-11-29, Phase 0

- Persistent project instructions and repository hygiene rules.
- Product requirements, traceable acceptance criteria, layered architecture,
  gesture FSM, UI/data model design, testing strategy, and phased roadmap.
- Environment/dependency compatibility evidence and a performance measurement plan.
- Private GitHub repository for AirBoard development.

No application implementation, release binary, benchmark result, or version tag
is included in Phase 0.
