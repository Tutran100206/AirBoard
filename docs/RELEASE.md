# Windows package and release checks

## Build a candidate

Use Windows x64 and the hash-pinned AirBoard development environment.
From the workspace, run:

```powershell
.\scripts\bootstrap.ps1
.\.venv\Scripts\python.exe scripts/prepare_model.py
.\.venv\Scripts\python.exe scripts/build_windows.py
```

The model step uses the network only when staging an absent build input. It
verifies the pinned digest. The bundle opens its own local model at runtime.
The default output is `dist/windows`. Pass `--output dist/windows-check2` for
another candidate. The builder requires a fresh output path and publishes it
after staging the EXE, package inventory, ZIP and checksum.

Launch `dist/windows/AirBoard/AirBoard.exe` or extract the entire packaged ZIP
first. Keep `_internal` next to the executable. The per-user data root is
`%LOCALAPPDATA%\AirBoard`. `--workspace` accepts an existing alternate data
directory, while the packaged model stays in the bundle. The copy of
[Quick Start](../packaging/QUICK-START.md) travels with the EXE.

## Verify an extracted candidate

```powershell
.\scripts\verify_windows_bundle.ps1 -Bundle dist/windows/AirBoard -ReportDirectory .tmp/windows-report
```

The script starts and closes the packaged window from a different working
directory, verifies per-user logging, and runs a real frozen CPU model worker
with generated input. It also checks drawing history, a multi-page project
round trip, and PNG/JPEG output. The checks exercise local content and retain
aggregate results. The generated worker input requires no camera.

Use a fresh Windows 11 x64 VM or machine with its network adapters disconnected,
and transfer the ZIP and verifier through local removable or read-only media.
Extract the ZIP there and add `-RequireCleanOffline` to the verifier command.
The stricter path checks for an external Python installation, enabled network
links, and default routes before it runs the EXE. Capture the resulting
`validation.json`, artifact SHA-256, and any distinct manual webcam evidence.
The build-host smoke in Actions is independent of the clean client OS check.

## Release gate

- Verify the exact candidate on a clean, disconnected Windows 11 x64 client.
- Record manual packaged webcam observations and the results still deferred
  from Phase 7. Preserve separate software and physical latency status.
- Review the [component notices](../packaging/THIRD-PARTY.md) and connect
  the exact corresponding source bundles and other redistribution obligations
  to the release artifact.
- Verify the changelog, version, ZIP checksum and workflow for the release commit
  before tagging or publishing `v1.0.0`.

The transparent desktop overlay is deferred under
[ADR-020](DECISIONS.md#adr-020--full-screen-presentation-and-deferred-desktop-overlay).
