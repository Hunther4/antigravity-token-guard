# Changelog

All notable changes to **Antigravity Token Guard** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.3.3] — 2026-12-15

Reliability and edge-case hardening release eliminating missing-binary / shell-alias wrap errors, bounding peak RAM on newline-free stdout blobs, and tightening multi-surface transcript discovery and CLI documentation.

### Fixed
- **Executable check before `run_command` auto-wrapping (`bin/token_guard.py`):** Added `_command_executable_available()` (`shutil.which` + relative-path `cwd` check) inside `_maybe_wrap_noisy_command()` so unavailable binaries (e.g. `rg` when not installed) and shell aliases/functions are left untouched instead of being rewritten into `run_bounded.py -- <cmd>` (`shell=False`, which threw `[WinError 2]`).
- **Multi-surface transcript fallthrough (`bin/token_guard.py`):** Fixed `_resolve_transcript_candidates()` so an empty `.system_generated/logs/` directory in an earlier surface (`antigravity`) falls through cleanly to populated transcripts in `antigravity-cli`, `antigravity-ide`, or `antigravity-acp`.
- **Bounded chunk streaming for newline-free stdout (`bin/run_bounded.py`):** Replaced unbounded line iteration (`for raw_bytes in proc.stdout:`) with `proc.stdout.readline(131_072)` so multi-hundred-MB single-line/minified blobs spill verbatim in 128 KB chunks without blowing up RAM.
- **Additional `serena` lookup path (`bin/atg.py`):** `atg doctor` now also checks `~/.gemini/bin` in addition to `~/.local/bin` and `PATH`.

### Changed
- **Explicit CLI scope for `idle_compact.py`:** Clarified in `idle_compact.py --help`, `README.md`, and `AGENTS.md` that `idle_compact.py` compacts Antigravity CLI threads (`antigravity-cli`) via `agy conversations compact`, while GUI App chats use `/compact` when the 0-model-token UI tip fires.
- **Test & CI hardening (`bin/test_level2_suite.py`, `.github/workflows/ci.yml`):** Expanded the self-contained verification suite from 72 to **75 checks** (adding cross-platform `PATH` executable shims, unavailable-binary bypass, empty-surface transcript fallthrough, and 260 KB newline-free blob spill tests), and added a Windows PowerShell 5.1 `Parser::ParseFile` check for `install.ps1` in CI.
- **Repo hygiene:** Added `CHANGELOG.md`, `SECURITY.md`, and `.gitattributes`.

---

## [1.3.2] — 2026-12-15

### Fixed
- **Windows `.cmd`/`.bat` shims, timeout process-tree cleanup & Python interpreter resolution (PR #3 — @Hunther4):** Resolved `cmd[0]` via `shutil.which()` in `run_bounded.py`, terminated entire process trees on `--timeout` (`taskkill /T /F` on Windows; `os.killpg` on POSIX), and used `sys.executable` safely in auto-wrapped commands.
- **No-op compaction cooldown (`bin/idle_compact.py`):** Put `exit=0` no-op runs (`skipped: nothing to reclaim`) on `--cooldown-hours` cooldown and preserved opening + final verdict lines in logs.
- **Quoted & Windows-path command wrapping (`bin/token_guard.py`):** Replaced strict regex with `_is_safe_simple_command()` supporting balanced double quotes and Windows paths while rejecting shell injection, empty `""`, and trailing `\"`.
- **Safe isolated `--uninstall` (`install.py`):** Scoped Windows Scheduled Task removal strictly to the default `~/.gemini` install path.
- **Cross-drive Windows tests (`bin/test_level2_suite.py`):** Added `ValueError` fallback for cross-drive `os.path.relpath()`.
- Escaped hyphen in shields.io reduction badges so badges render reliably.

---

## [1.3.1] — 2026-12-14

### Added & Fixed
- Hardened per-conversation state isolation and advisory locking under 8-way parallel hook stress.
- Added high-noise lockfile & minified bundle guard (`package-lock.json`, `Cargo.lock`, `*.min.js`, `*.map`) with single-deny retry allowance.
- Upgraded `run_bounded.py` to streaming capture with long-line truncation, non-overlapping HEAD/TAIL, and exit `127` on missing executable.
- Hardened `outline.py` Python AST walker (`if`/`try`/`with` blocks, `posonly`/`kwonly` args, no code regex fallback on `.txt`) and `configure_serena.py` indented YAML list handling.

---

## [1.3.0] — 2026-12-14

### Added
- Client-side prompt-cache protection: expanded Prefix-Edit Cache Guard (`GEMINI.md`, `hooks.json`, `mcp_config.json`, `.mcp.json`, skills/rules), 4m–5m warm-cache TTL pre-warnings, and cold-miss cost estimates (zero background AFK pings).
- Automatic `run_command` bounding with `run_bounded.py` and `grep_search`/`find_by_name` duplicate dedupe.
- Per-conversation cooldowns in `idle_compact.py` and Cold-Miss Impact analytics in `token_report.py`.

---

## [1.2.0] — 2026-12-14

### Added
- `statusline.py --compact` HUD mode and flat shorthand JSON keys.
- `idle_compact.py --status [--json]`, `configure_serena.py --check` drift detection, and cross-platform GitHub Actions CI matrix (Ubuntu, macOS, Windows × Python 3.10 / 3.12).

---

## [1.1.0] — 2026-12-14

### Added
- Multi-file `outline.py` with Shell/PowerShell, SQL, YAML, TOML, JSONL, diff, and log support (`--json`).
- ANSI-safe error extraction and `[xN repeated]` spam collapsing in `run_bounded.py`.
- `atg config [--json]`, `token_report.py --csv`, contiguous-union read dedupe, immediate edit-time cache invalidation, and `install.py --uninstall`.

---

## [1.0.0] — 2026-12-13

### Added
- Initial public release of **Antigravity Token Guard**: unified 5-layer zero-quality-loss token-saving pipeline for Google Antigravity (`App`, `CLI`, `IDE`, `ACP`), pure Python 3.10+ stdlib only.
