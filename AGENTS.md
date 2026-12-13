# AGENTS.md — AI Agent Guide for Antigravity Token Guard

This repository provides a **unified, zero-quality-loss 5-layer token-saving and prompt-cache pipeline** for Google Antigravity (`App`, `CLI`, `IDE`, and `ACP`).

## Core Invariants (Must Never Be Violated)

1. **Zero Quality Loss:**
   - Never summarize, downsample, or truncate Vision/media inputs (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.bmp`, `.ico`, `.svg`, `.avif`, `.heic`, `.heif`, `.pdf`, audio/video, binaries, or `ByteOffset`/`ContentOffset` reads). All media/binary inputs must bypass `token_guard.py` completely untouched (`{"decision": "allow"}`).
   - Never lossily paraphrase source code. Use symbol-first discovery (`Serena LSP REPL` or `outline.py`) to obtain exact `[Lstart-Lend]` ranges, then read exact verbatim lines.
2. **Fail-Open Hooks:**
   - `bin/token_guard.py` must **always** exit `0` and return `{"decision": "allow"}` (for `PreToolUse`) or `{}` (for `PreInvocation`) on malformed JSON, empty stdin, missing transcripts, or lock contention.
3. **Zero Third-Party Dependencies:**
   - All scripts in `bin/` and `install.py` must remain pure Python 3.10+ standard library.
4. **Cross-Platform & Zero Hardcoded Personal Paths:**
   - Always resolve paths via `GEMINI_HOME` / `os.path.expanduser("~")`. Never hardcode OS-specific usernames or drive letters.

## Unified CLI (`bin/atg.py`)

Prefer routing operations through the unified CLI:
- `python bin/atg.py doctor` — Verify installation health (15 core checks).
- `python bin/atg.py test` — Run the full 38-check regression, 8-way concurrency stress, live Serena LSP probe, and real transcript replay suite.
- `python bin/atg.py report [days] [--by-tool] [--surface App|CLI|IDE|ACP] [--json]` — Audit daily token usage, cache hit rate, cold misses, and top tool payloads.
- `python bin/atg.py outline <file> [--filter <regex>] [--depth <N>] [--json]` — Emit compact `[Lstart-Lend]` maps for Python, Rust, TS/JS, Go, C/C++, C#, Java, Kotlin, JSON, JSONL, YAML, TOML, Markdown, unified diffs, and logs.
- `python bin/atg.py run [--head N] [--tail N] [--timeout S] -- <cmd...>` — Execute noisy build/test commands with spam collapsing, middle-error preservation, spill logs, and exact exit-code propagation.
- `python bin/atg.py compact [--dry-run] [--timeout 300] [--prune-backups-days 7]` — Silent background compaction via `agy conversations compact`.
- `python bin/atg.py serena [--trust "<glob>"] [--dry-run]` — Configure `~/.serena/serena_config.yml` for REPL-only mode.

## Component Map

| File | Role |
| :--- | :--- |
| `bin/token_guard.py` | `PreInvocation` + `PreToolUse` hook with advisory file locking (`msvcrt`/`fcntl`), 200/250L & 16 KB caps, sub-slice duplicate dedupe, prefix-edit cache guard, chunked transcript fallback, and 0-token UI tips. |
| `bin/outline.py` | Multi-language AST/regex/schema/diff/log outliner. |
| `bin/run_bounded.py` | Bounded command runner with lossless `[xN repeated]` spam collapsing and 7-day spill cleanup. |
| `bin/token_report.py` | Multi-surface JSONL transcript auditor (`antigravity`, `antigravity-cli`, `antigravity-ide`, `antigravity-acp`, plus rotated `chunks/transcript_full/*.jsonl`). |
| `bin/idle_compact.py` | Silent background compactor + stale `conversations_precompact` backup pruner. |
| `bin/statusline.py` | Live CLI statusline formatter (`ctx`, `cache%`, `/compact` nudges, `quota%`). |
| `bin/configure_serena.py` | Portable Serena MCP configurator (`repl_only_mode: true`, headless dashboard off). |
| `bin/test_level2_suite.py` | Self-contained synthetic + live verification suite. |
| `config/hooks.json` | Portable hook registration for `PreInvocation` and `PreToolUse`. |
| `GEMINI.md` | Global Antigravity system ruleset. |
| `install.py` / `install.ps1` / `install.sh` | Non-destructive cross-platform installer with automatic `.bak` backups and `hooks.json` merge. |

## Verification Workflow for Agents Modifying This Repo

1. Edit scripts under `bin/`, `config/`, or `GEMINI.md`.
2. Test an isolated install: `python install.py --target /tmp/atg-verify`.
3. Run the full suite: `python /tmp/atg-verify/bin/atg.py doctor && python /tmp/atg-verify/bin/atg.py test`.
4. Confirm **0 failures** and **0 personal path residue** before committing.
