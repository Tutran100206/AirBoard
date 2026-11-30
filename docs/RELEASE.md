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

For personal testing, the private `release/phase-8-windows` workflow uploads
`AirBoard-Windows-x64-test` after its package checks pass. Download it from the
run's **Artifacts** section. It contains the portable ZIP and its SHA-256 file
and is available for seven days. The packaged version is `0.1.0.dev0`.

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

## Recorded candidate results

The local `0.1.0.dev0` ZIP contains 1,156 files listed and hashed in its
manifest. Startup, shutdown, per-user logging, the local file workflow and
the spawned CPU worker passed on the Windows 11 build host. GitHub Actions
passed the frozen check on its Windows build runner. The executable is
unsigned. The ZIP is available in the workspace output.

On 2026-11-30 the operator reported the following results using the packaged
`0.1.0.dev0` executable on their existing Windows machine with Wi-Fi disabled.

| Manual check | Operator result |
| --- | --- |
| Start the packaged executable | Passed |
| Draw and erase with a real webcam | Passed |
| Resume after losing and reacquiring the hand | Automatically started a new stroke |
| Save and reopen a board, then export PNG | Passed |
| Restart the camera | Passed |

The separate clean-client run is **not run**. A new VMware guest with its
network adapter disconnected booted the official Windows 11 Enterprise LTSC
evaluation installer. The installer halted at the hardware requirements
screen. The guest had Secure Boot enabled and no virtual TPM. The operator
deferred the clean-client trial. Resume after supported vTPM configuration.
[Microsoft evaluation media](https://www.microsoft.com/en-us/evalcenter/download-windows-11-enterprise)
· [VMware Windows 11 guest requirements](https://knowledge.broadcom.com/external/article?legacyId=86207)

The redistribution audit mapped the original package to upstream source and
trimmed unused native components from the next build. The publisher QtBase
and PySide/Shiboken archives are staged for distribution with the eventual
ZIP. The Microsoft runtime distribution terms and matching OpenBLAS GCC
runtime source remain open. [Redistribution review](WINDOWS-REDISTRIBUTION.md)
· [Original candidate evidence](evidence/phase8-windows-candidate.json)

## Release gate

- Verify the exact candidate on a clean, disconnected Windows 11 x64 client.
- Record manual packaged webcam observations for the release candidate. The
  `0.1.0.dev0` operator trial is recorded above. The outstanding Phase 7 hardware
  trials remain deferred. Preserve separate software and physical latency status.
- Review the [component notices](../packaging/THIRD-PARTY.md) and connect
  the exact corresponding source bundles and other redistribution obligations
  to the release artifact.
- Verify the changelog, version, ZIP checksum and workflow for the release commit
  before tagging or publishing `v1.0.0`.

The transparent desktop overlay is deferred under
[ADR-020](DECISIONS.md#adr-020--full-screen-presentation-and-deferred-desktop-overlay).
