# Observed development environment

Audit date: 2026-11-29, Asia/Saigon. This is a local machine/tool inventory, not a
hardware acceptance test or a performance benchmark.

| Check | Observed result |
| --- | --- |
| Workspace | `E:\AirBoard`, initially empty including hidden entries |
| Existing project instructions/source | No root/parent AGENTS or source files found before creation |
| Initial Git repository | None; initialized a new repository on `main` |
| OS | Windows 11 Home Single Language, version 10.0.26200, 64-bit |
| CPU | AMD Ryzen 5 7640HS with Radeon 760M Graphics, 6 cores / 12 logical processors |
| Physical memory | 16,415,322,112 bytes (about 15.29 GiB) |
| Python launcher | One listed interpreter: CPython 3.12.6 x64 |
| Interpreter path | `C:\Program Files\Python312\python.exe` |
| pip | 25.3; used only for a dependency dry-run, no installation |
| Git | 2.51.0.windows.1 |
| Git identity | Existing user.name and user.email both configured; left unchanged |
| GitHub CLI | 2.106.0, installed at `C:\Program Files\GitHub CLI\gh.exe` |
| CLI PATH | `gh` unresolved in current shell; absolute executable path works |
| GitHub authentication | Active account `Tutran100206`, HTTPS, stored in keyring |
| Repository | `Tutran100206/AirBoard`, private; created after exact-owner lookup found none |
| Origin | `https://github.com/Tutran100206/AirBoard.git` |
| Initial remote state after creation | Empty/private, correct description; branch established by first push |
| Workspace .venv | Not created; Phase 1 |
| Ruff / Mypy commands on PATH | Not found; project tooling will use .venv |
| Webcam, graphics drivers, SDK imports | Not exercised |

## Phase 1 update

The inventory above is the original Phase 0 audit. Phase 1 created `.venv` with
Python 3.12.6 and pip 25.3, installed the 45-package development lock, and validated
MediaPipe 1.2.3, OpenCV contrib 5.1.0.95, NumPy 2.5.5 and Qt/PySide6 6.12.0 imports.
`pip check` passed. A second fresh environment installed the 21-package runtime
lock and built AirBoard wheel successfully. All environments/caches stay here.

Native Windows Qt rendering found 294 font families with Segoe UI as the system
font; the foundation screenshot rendered readable text. Qt offscreen on this host
rendered missing glyphs, so offscreen tests validate behavior rather than font
appearance. Real camera/model/graphics-throughput tests remain unrun.

Git author identity and GitHub account differ in spelling; these are independent
settings. Existing identity was preserved and repository ownership was taken from
the authenticated API response. Personal email is omitted from this report;
normal commits still use the already configured author identity.

## Audit methods

Read-only checks: `Get-ChildItem -Force`, parent/local instruction lookup,
`git --version`, `git config --get user.name/user.email`, `git status`,
`git remote -v`, `py --list-paths`, `python --version`, pointer-size query,
`python -m pip --version`, CIM OS/CPU/memory inventory, executable discovery,
`gh --version`, `gh auth status`, `gh api user --jq .login`, and exact repository
lookup. Authentication token material was not displayed or copied into files.

Only project-local files/configuration were created. No system PATH, global Git
identity or global Python packages were changed. Temporary resolver files were
redirected to ignored `.tmp`/`.cache` within the workspace. No webcam was opened,
no images recorded, no model downloaded, and no paid service invoked.

For final remote/default-branch/push status, see [progress](PROGRESS.md) and
[Phase 0 acceptance](PHASE0_ACCEPTANCE.md).
